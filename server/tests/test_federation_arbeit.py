"""Arbeitsschluessel (Delegation, Jan 02.12.2026).

Die drei Wurzelschluessel liegen offline; die Wurzel-signierte Serverliste nennt Arbeitsschluessel mit Zweck, die
Paketliste und Fassungen als eigene Dokumente signieren. Nur Testschluessel (tmp_path), nie echte Schluessel."""
import base64
import importlib.util
import json
import pathlib
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _pub_b64, fed  # noqa: F401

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


def _sigs(inhalt, *keys):
    return [{"key": _pub_b64(k), "sig": base64.b64encode(k.sign(inhalt.encode())).decode()} for k in keys]


def _liste(v, *wurzeln, arbeit=(), **mehr):
    """Wurzel-signierte Serverliste; arbeit = [(key, zweck, gueltig_bis|None)]."""
    from app.federation import kanon
    d = {"v": v, "ausgestellt": "2026-12-02T10:00:00Z", "kanon": "jcs1", "server": [], "gesperrt": [], **mehr}
    if arbeit:
        d["arbeit"] = [{"key": _pub_b64(k), "zweck": list(z), **({"gueltig_bis": b} if b else {})} for k, z, b in arbeit]
    i = kanon.jcs(d)
    return {"inhalt": i, "sigs": _sigs(i, *wurzeln)}


def _dok(art, v, *keys, **mehr):
    from app.federation import kanon
    if art == "pakete":
        mehr.setdefault("pakete", [{"datei": "k.zip", "sha256": "0" * 64, "groesse": 1, "commit": "x", "datum": "d", "url": "u"}])
    else:
        mehr.setdefault("auswertung", [{"fassung": f"f{v}", "fingerabdruck": "a" * 16, "angekuendigt": "2026-12-01T00:00:00Z",
                                        "gilt_ab": "2026-12-01T00:00:00Z"}])
    i = kanon.jcs({"art": art, "v": v, "ausgestellt": "2026-12-02T10:00:00Z", "kanon": "jcs1", **mehr})
    return {"inhalt": i, "sigs": _sigs(i, *keys)}


@pytest.fixture
def drei(monkeypatch, tmp_path):
    """Drei Test-Wurzelschluessel fest „im Code" (WURZELN), keine Einzel-Wurzel, eigene Dateien, nach dem Livegang."""
    from app.config import get_settings
    from app.federation import serverliste
    ks = [Ed25519PrivateKey.generate() for _ in range(3)]
    monkeypatch.setattr(serverliste, "WURZELN", tuple(_pub_b64(k) for k in ks))
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    monkeypatch.delenv("FED_WURZEL", raising=False)
    monkeypatch.delenv("FED_WURZELN", raising=False)
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._DOK_CACHE.clear()
    yield ks
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._DOK_CACHE.clear()


def test_arbeitsschluessel_aus_wurzel_liste_dokumente_gueltig(client, fed, drei):
    from app.federation import netzprofil, serverliste
    k1, k2, _k3 = drei
    a = Ed25519PrivateKey.generate()
    assert serverliste.uebernehmen(_liste(1, k1, k2, arbeit=[(a, ["pakete", "fassungen"], None)]))
    assert [e["key"] for e in serverliste.arbeitsschluessel("pakete")] == [_pub_b64(a)]
    assert serverliste.einspielen(_dok("pakete", 1, a)) == "pakete"
    assert serverliste.einspielen(_dok("fassungen", 1, a)) == "fassungen"
    assert serverliste.pakete()["sigs"][0]["key"] == _pub_b64(a)
    assert serverliste.signiert_von(serverliste.pakete(), "pakete") == "arbeit"
    assert [f["fassung"] for f in netzprofil.fassungen()] == ["f1"]
    j = client.get("/fed/v1/pakete").json()
    assert json.loads(j["pakete"]["inhalt"])["art"] == "pakete"
    assert json.loads(client.get("/fed/v1/fassungen").json()["fassungen"]["inhalt"])["v"] == 1
    # Notfall: Wurzel 2-von-3 darf ein Dokument auch selbst signieren, eine Wurzel allein nicht
    assert serverliste.dok_pruefen(_dok("pakete", 5, k1, _k3), "pakete") is not None
    assert serverliste.dok_pruefen(_dok("pakete", 5, k1), "pakete") is None


def test_nicht_eingesetzt_falscher_zweck_abgelaufen_ungueltig(drei):
    from app.federation import serverliste
    k1, k2, _k3 = drei
    nur_pakete, fremd, alt = (Ed25519PrivateKey.generate() for _ in range(3))
    assert serverliste.uebernehmen(_liste(1, k1, k2, arbeit=[(nur_pakete, ["pakete"], None),
                                                             (alt, ["pakete", "fassungen"], "2026-01-01T00:00:00Z")]))
    assert not serverliste.einspielen(_dok("pakete", 1, fremd))                  # nicht eingesetzt
    assert not serverliste.einspielen(_dok("fassungen", 1, nur_pakete))          # falscher Zweck
    assert not serverliste.einspielen(_dok("pakete", 1, alt))                    # abgelaufen
    assert serverliste.einspielen(_dok("pakete", 1, nur_pakete))
    # Dokument mit falscher Art im Inhalt / veraendert / nicht kanonisch
    d = _dok("pakete", 2, nur_pakete)
    assert not serverliste.einspielen({**d, "inhalt": d["inhalt"].replace('"v":2', '"v":3')})
    assert serverliste.dok_pruefen(d, "fassungen") is None
    # kaputtes gueltig_bis: Schluessel gilt nicht (im Zweifel keiner)
    assert serverliste.arbeitsschluessel(liste={"arbeit": [{"key": _pub_b64(fremd), "zweck": ["pakete"],
                                                            "gueltig_bis": "bald"}]}) == []


def test_zurueckdrehen_abgelehnt(drei):
    from app.federation import serverliste
    k1, k2, _k3 = drei
    a = Ed25519PrivateKey.generate()
    assert serverliste.uebernehmen(_liste(1, k1, k2, arbeit=[(a, ["pakete", "fassungen"], None)]))
    assert serverliste.einspielen(_dok("pakete", 7, a))
    assert not serverliste.einspielen(_dok("pakete", 7, a))                      # gleiche v
    assert not serverliste.einspielen(_dok("pakete", 6, a))                      # aeltere v
    assert serverliste.einspielen(_dok("pakete", 8, a))
    assert serverliste.dokument("pakete")["v"] == 8
    assert serverliste.einspielen(_dok("fassungen", 1, a))                       # je Art eigene Version


def test_nur_wurzel_setzt_arbeitsschluessel_entzug_wirkt(drei):
    from app.federation import netzprofil, serverliste
    k1, k2, k3 = drei
    a, b = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    assert serverliste.uebernehmen(_liste(1, k1, k2, arbeit=[(a, ["pakete", "fassungen"], None)]))
    # Arbeitsschluessel signiert eine Liste, die einen weiteren Schluessel einsetzt: gilt nirgends
    assert not serverliste.uebernehmen(_liste(2, a, arbeit=[(a, ["pakete"], None), (b, ["pakete"], None)]))
    assert not serverliste.uebernehmen(_liste(2, a, k1, arbeit=[(b, ["pakete"], None)]))   # 1 Wurzel + Arbeit
    assert not serverliste.einspielen(_dok("pakete", 1, b))
    assert serverliste.einspielen(_dok("pakete", 3, a)) and serverliste.einspielen(_dok("fassungen", 3, a))
    assert netzprofil.fassungen()
    # Wurzel entzieht a (tauscht gegen b): seine Dokumente gelten sofort nicht mehr — auch die schon angenommenen
    assert serverliste.uebernehmen(_liste(2, k2, k3, arbeit=[(b, ["pakete", "fassungen"], None)]))
    assert serverliste.pakete() is None and serverliste.dokument("fassungen") is None
    assert netzprofil.fassungen() == [] and netzprofil.gueltige() is None       # nichts ausgeschlossen
    # der neue Schluessel darf weitermachen, auch mit kleinerer v (das alte Dokument gilt nicht mehr)
    assert serverliste.einspielen(_dok("pakete", 1, b))
    assert serverliste.dokument("pakete")["v"] == 1


def test_eingebettete_felder_gelten_nie_mehr(drei, monkeypatch):
    """Bis 06.12.2026 galten vor dem Livegang die in die Serverliste eingebetteten `pakete`/`auswertung` (Uebergang fuer
    Knoten ohne eigene Dokumente) — entfallen: auch mit VOR_LIVEGANG werden sie ignoriert."""
    from app.federation import netzprofil, serverliste
    k1, k2, _k3 = drei
    from app.federation import kanon
    inner = kanon.jcs({"art": "pakete", "v": 4, "ausgestellt": "x", "kanon": "jcs1", "pakete": []})
    eingebettet = {"inhalt": inner, "sigs": _sigs(inner, k1, k2)}
    f = [{"fassung": "alt", "fingerabdruck": "b" * 16, "angekuendigt": "2026-11-01T00:00:00Z", "gilt_ab": "2026-11-01T00:00:00Z"}]
    assert serverliste.uebernehmen(_liste(1, k1, k2, pakete=eingebettet, auswertung=f))
    assert serverliste.pakete() is None and netzprofil.fassungen() == []        # nach dem Livegang: alter Weg aus
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", True)
    assert serverliste.pakete() is None and netzprofil.fassungen() == []        # vor dem Livegang ebenso


def test_werkzeug_arbeit_neu_einsetzen_paket_fassung(drei, tmp_path, monkeypatch):
    from app.federation import netzprofil, serverliste
    k1, k2, k3 = drei
    sl = _modul("sl_arbeit", "serverliste.py")
    with pytest.raises(SystemExit):
        sl.arbeit_neu(str(ROOT / "server" / "tmp-arbeit-test"))                   # im Repo: Abbruch
    assert not (ROOT / "server" / "tmp-arbeit-test").exists()
    pub = sl.arbeit_neu(str(tmp_path / "ab"))
    apem = tmp_path / "ab" / "arbeit.pem"
    assert oct(apem.stat().st_mode)[-3:] == "600"
    with pytest.raises(SystemExit):
        sl.arbeit_neu(str(tmp_path / "ab"))                                       # nie ueberschreiben
    w = [_pem(tmp_path, f"w{i}.pem", k) for i, k in enumerate(drei, 1)]
    alt = tmp_path / "liste-1.json"
    alt.write_text(json.dumps(_liste(10, k1, k2)))
    # einsetzen braucht die Wurzel: mit zwei Wurzeln gueltig
    sl.arbeit_einsetzen(str(alt), str(tmp_path / "liste-2.json"), [w[0], w[2]], oeffentlich=pub, zweck="pakete,fassungen")
    l2 = json.loads((tmp_path / "liste-2.json").read_text())
    assert serverliste.uebernehmen(l2)
    assert [e["key"] for e in serverliste.arbeitsschluessel("fassungen")] == [pub]
    with pytest.raises(SystemExit):
        sl.arbeit_einsetzen(str(alt), str(tmp_path / "x.json"), [w[0]], oeffentlich=pub, zweck="alles")
    # mit nur EINER Wurzel signiert: gilt nach dem Livegang nicht
    sl.arbeit_einsetzen(str(tmp_path / "liste-2.json"), str(tmp_path / "liste-x.json"), [w[0]],
                        oeffentlich=_pub_b64(Ed25519PrivateKey.generate()))
    assert not serverliste.uebernehmen(json.loads((tmp_path / "liste-x.json").read_text()))
    # paket: Eingabe leer -> v1, signiert mit dem Arbeitsschluessel; Fassung ebenso
    zipf = tmp_path / "k.zip"
    zipf.write_bytes(b"PK\x03\x04 arbeit")
    leer = tmp_path / "leer.json"
    leer.write_text(json.dumps({"instanz": "x", "pakete": None}))
    sl.paket_freigeben(str(leer), str(zipf), "abc", "https://e.test/k.zip",
                       str(tmp_path / "p1.json"), str(apem))
    p1 = json.loads((tmp_path / "p1.json").read_text())
    assert json.loads(p1["inhalt"])["v"] == 1 and serverliste.einspielen(p1) == "pakete"
    sl.paket_freigeben(str(tmp_path / "p1.json"), str(zipf), "abc", "https://e.test/k.zip", str(tmp_path / "p2.json"),
                       str(apem))
    assert json.loads(json.loads((tmp_path / "p2.json").read_text())["inhalt"])["v"] == 2
    monkeypatch.setattr(sl, "VOR_LIVEGANG", False)
    f0 = tmp_path / "f0.json"
    f0.write_text("{}")                                                             # noch kein Fassungen-Dokument
    with pytest.raises(SystemExit):                                                 # nach dem Livegang 7 Tage Vorlauf
        sl.fassung(str(f0), "f-a", "2026-12-03T00:00:00Z", "c" * 16, None, None, False,
                   str(tmp_path / "f1.json"), str(apem))
    sl.fassung(str(f0), "f-a", "2026-12-03T00:00:00Z", "c" * 16, None, None, True,
               str(tmp_path / "f1.json"), str(apem))
    assert serverliste.einspielen(json.loads((tmp_path / "f1.json").read_text())) == "fassungen"
    assert [f["fassung"] for f in netzprofil.fassungen()] == ["f-a"]
    # Tausch: neuen Schluessel einsetzen, umsignieren, alten entziehen
    pub2 = sl.arbeit_neu(None, str(tmp_path / "neu.pem"))
    sl.arbeit_einsetzen(str(tmp_path / "liste-2.json"), str(tmp_path / "liste-3.json"), [w[1], w[2]], oeffentlich=pub2)
    assert serverliste.uebernehmen(json.loads((tmp_path / "liste-3.json").read_text()))
    sl.umsignieren(str(tmp_path / "f1.json"), str(tmp_path / "f2.json"), str(tmp_path / "neu.pem"))
    assert serverliste.einspielen(json.loads((tmp_path / "f2.json").read_text())) == "fassungen"
    sl.arbeit_einsetzen(str(tmp_path / "liste-3.json"), str(tmp_path / "liste-4.json"), [w[0], w[1]], entziehen=[pub])
    assert serverliste.uebernehmen(json.loads((tmp_path / "liste-4.json").read_text()))
    assert [e["key"] for e in serverliste.arbeitsschluessel()] == [pub2]
    assert [f["fassung"] for f in netzprofil.fassungen()] == ["f-a"]               # ohne Luecke
    assert serverliste.pakete() is None                                             # Paketliste war nur vom alten
    with pytest.raises(SystemExit):
        sl.arbeit_einsetzen(str(tmp_path / "liste-4.json"), str(tmp_path / "y.json"), [w[0], w[1]], entziehen=[pub])


def test_paket_pruefen_kette(client, fed, drei, tmp_path, monkeypatch):
    from app.federation import serverliste
    k1, k2, k3 = drei
    a = Ed25519PrivateKey.generate()
    assert serverliste.uebernehmen(_liste(30, k1, k2, arbeit=[(a, ["pakete"], None)]))
    sl = _modul("sl_arbeit3", "serverliste.py")
    zipf = tmp_path / "k.zip"
    zipf.write_bytes(b"PK\x03\x04 kette")
    leer = tmp_path / "leer.json"
    leer.write_text("{}")
    sl.paket_freigeben(str(leer), str(zipf), "abc1234", "https://e.test/k.zip", str(tmp_path / "p.json"),
                       _pem(tmp_path, "a.pem", a))
    assert serverliste.einspielen(json.loads((tmp_path / "p.json").read_text())) == "pakete"
    pp = _modul("pp_arbeit", "paket-pruefen.py")
    import urllib.request

    class _R:
        def __init__(self, b): self.b = b
        def read(self): return self.b
        def __enter__(self): return self
        def __exit__(self, *x): return False

    def antworten():
        j, s = client.get("/fed/v1/pakete").json(), client.get("/fed/v1/serverliste").json()
        monkeypatch.setattr(urllib.request, "urlopen",
                            lambda url, timeout=0: _R(json.dumps(s if url.endswith("/serverliste") else j).encode()))
    antworten()
    drei_pub = [x for k in drei for x in ("--wurzel", _pub_b64(k))]
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", *drei_pub])
    assert pp.main() == 0
    andere = [x for _ in range(3) for x in ("--wurzel", _pub_b64(Ed25519PrivateKey.generate()))]
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", *andere])
    assert pp.main() == 1                                                       # Serverliste nicht von DEINER Wurzel
    # Paketliste von einem nicht eingesetzten Schluessel (Knoten liefert sie trotzdem aus): abgelehnt
    fremd = Ed25519PrivateKey.generate()
    sl.paket_freigeben(str(tmp_path / "p.json"), str(zipf), "abc1234", "u", str(tmp_path / "f.json"),
                       _pem(tmp_path, "f.pem", fremd))
    s = client.get("/fed/v1/serverliste").json()
    falsch = {"instanz": "x", "pakete": json.loads((tmp_path / "f.json").read_text())}
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda url, timeout=0: _R(json.dumps(s if url.endswith("/serverliste") else falsch).encode()))
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", *drei_pub])
    assert pp.main() == 1
    # Arbeitsschluessel nur mit Zweck „fassungen": abgelehnt
    assert serverliste.uebernehmen(_liste(31, k1, k3, arbeit=[(a, ["fassungen"], None)]))
    s = client.get("/fed/v1/serverliste").json()
    j = {"instanz": "x", "pakete": json.loads((tmp_path / "p.json").read_text())}
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda url, timeout=0: _R(json.dumps(s if url.endswith("/serverliste") else j).encode()))
    assert pp.main() == 1
