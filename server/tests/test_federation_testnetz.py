"""Testnetz-Schalter FED_TESTNETZ (Phase A, 06.12.2026).

Ein Testnetz-Knoten nimmt die drei oeffentlichen Wurzelschluessel aus FED_WURZELN statt aus dem Code (WURZELN) — auch
nach dem Livegang. Ohne FED_TESTNETZ wird FED_WURZELN nach dem Livegang ignoriert. Vor dem Livegang bleibt alles wie
bisher (alte Einzelsignatur gegen FED_WURZEL). Nur Testschluessel, nie echte Wurzelschluessel."""
import base64
import importlib.util
import json
import pathlib
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _pub_b64

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _liste(v):
    from app.federation import kanon
    return kanon.jcs({"v": v, "ausgestellt": "2026-12-06T10:00:00Z", "kanon": "jcs1", "server": [], "gesperrt": []})


def _sigs(inhalt, *keys):
    return [{"key": _pub_b64(k), "sig": base64.b64encode(k.sign(inhalt.encode())).decode()} for k in keys]


def _sig(inhalt, k):
    return base64.b64encode(k.sign(inhalt.encode())).decode()


@pytest.fixture
def netz(monkeypatch, tmp_path):
    """Drei Test-Wurzeln in FED_WURZELN, drei ANDERE „echte" Wurzeln im Code, eigene Listen-Datei, kein FED_TESTNETZ."""
    from app.config import get_settings
    from app.federation import serverliste
    test = [Ed25519PrivateKey.generate() for _ in range(3)]
    echt = [Ed25519PrivateKey.generate() for _ in range(3)]
    monkeypatch.setattr(serverliste, "WURZELN", tuple(_pub_b64(k) for k in echt))
    monkeypatch.setenv("FED_WURZELN", ",".join(_pub_b64(k) for k in test))
    monkeypatch.delenv("FED_WURZEL", raising=False)
    monkeypatch.delenv("FED_TESTNETZ", raising=False)
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste.cache_leeren()
    yield test, echt
    serverliste.cache_leeren()


@pytest.mark.parametrize("vor_livegang", [True, False])
def test_testnetz_zwei_von_drei_aus_fed_wurzeln(netz, monkeypatch, vor_livegang):
    from app.federation import serverliste
    test, echt = netz
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", vor_livegang)
    monkeypatch.setenv("FED_TESTNETZ", "1")
    assert serverliste.testnetz() and serverliste.lockerungen()
    assert set(serverliste.wurzeln()) == {_pub_b64(k) for k in test}
    assert serverliste.modus() == "2-von-3" and serverliste.konfiguriert()
    i1 = _liste(1)
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, test[0])})            # 1 von 3: nein
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, echt[0], echt[1])})   # Wurzeln aus dem Code: nein
    assert serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, test[0], test[2])})       # 2 von 3: ja
    assert serverliste.aktuell()["v"] == 1


def test_ohne_testnetz_nach_livegang_fed_wurzeln_ignoriert(netz, monkeypatch):
    from app.federation import serverliste
    test, echt = netz
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert not serverliste.testnetz() and not serverliste.lockerungen()
    assert set(serverliste.wurzeln()) == {_pub_b64(k) for k in echt}
    i1 = _liste(1)
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, test[0], test[1])})   # Test-Wurzeln: nein
    assert serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, echt[0], echt[1])})       # Code-Wurzeln: ja
    # ohne Wurzeln im Code bleibt nach dem Livegang nichts (FED_WURZELN zaehlt nicht)
    monkeypatch.setattr(serverliste, "WURZELN", ())
    assert serverliste.wurzeln() == () and not serverliste.konfiguriert()


def test_phase_a_einzelsignatur_gilt_vor_livegang(netz, monkeypatch):
    """Phase A: Knoten ohne FED_TESTNETZ (nur FED_WURZEL) nehmen die kombinierte Liste (sigs + alte sig) weiter an; mit
    FED_TESTNETZ gilt die alte Einzelsignatur bis zum Livegang ebenfalls, danach nicht mehr."""
    from app.federation import serverliste
    test, _echt = netz
    alt = Ed25519PrivateKey.generate()
    monkeypatch.setattr(serverliste, "WURZELN", ())
    monkeypatch.delenv("FED_WURZELN")
    monkeypatch.setenv("FED_WURZEL", _pub_b64(alt))
    i1 = _liste(1)
    kombi = {"inhalt": i1, "sigs": _sigs(i1, test[0], test[1]), "sig": _sig(i1, alt)}
    assert serverliste.modus() == "uebergang"
    assert serverliste.pruefen({"inhalt": i1, "sig": _sig(i1, alt)}) is not None              # nur Einzelsignatur
    assert serverliste.pruefen(kombi) is not None                                            # kombiniert
    # Testnetz-Knoten in Phase A: beide Wege
    monkeypatch.setenv("FED_TESTNETZ", "1")
    monkeypatch.setenv("FED_WURZELN", ",".join(_pub_b64(k) for k in test))
    assert serverliste.modus() == "uebergang"
    assert serverliste.pruefen(kombi) is not None
    assert serverliste.pruefen({"inhalt": i1, "sig": _sig(i1, alt)}) is not None
    # Phase B (VOR_LIVEGANG=False): die Einzelsignatur zaehlt auch im Testnetz nicht mehr, 2-von-3 weiter
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert serverliste.modus() == "2-von-3"
    assert serverliste.pruefen({"inhalt": i1, "sig": _sig(i1, alt)}) is None
    assert serverliste.pruefen(kombi) is not None


def test_fassung_vorlauf_nur_im_echten_netz(monkeypatch):
    from app.federation import netzprofil, serverliste
    monkeypatch.delenv("FED_TESTNETZ", raising=False)
    an = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    f = {"fassung": "x", "fingerabdruck": "0" * 16, "angekuendigt": an.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "gilt_ab": an.strftime("%Y-%m-%dT%H:%M:%SZ")}
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", True)
    assert netzprofil.umschalt_ab(f) == an
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert netzprofil.umschalt_ab(f) == an + timedelta(days=netzprofil.VORLAUF_TAGE)
    monkeypatch.setenv("FED_TESTNETZ", "1")
    assert netzprofil.umschalt_ab(f) == an                                    # Testnetz: ohne Vorlauf, auch nach Livegang


def _modul():
    spec = importlib.util.spec_from_file_location("sl_testnetz", ROOT / "scripts/federation/serverliste.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pem(tmp_path, name, k):
    f = tmp_path / name
    f.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return str(f)


def test_werkzeug_neu_ausstellen_kombiniert_und_lockerung(netz, monkeypatch, tmp_path):
    """Werkzeug: neu-ausstellen mit zwei Test-Wurzeln + alter Einzelsignatur (Phase A); _locker() mit FED_TESTNETZ."""
    from app.federation import kanon, serverliste
    test, _echt = netz
    sl = _modul()
    alt_k = Ed25519PrivateKey.generate()
    i1 = kanon.jcs({"v": 7, "ausgestellt": "2026-12-01T00:00:00Z", "kanon": "jcs1", "server": [{"id": "a.example"}],
                    "gesperrt": [], "arbeit": [{"key": _pub_b64(alt_k), "zweck": ["pakete"], "name": "t"}]})
    vorher = tmp_path / "alt.json"
    vorher.write_text(json.dumps({"inhalt": i1, "sig": _sig(i1, alt_k)}))
    aus = tmp_path / "neu.json"
    sl.neu_ausstellen(str(vorher), str(aus), [_pem(tmp_path, "w1.pem", test[0]), _pem(tmp_path, "w2.pem", test[1])],
                      _pem(tmp_path, "t.pem", alt_k))
    p = json.loads(aus.read_text())
    d = json.loads(p["inhalt"])
    assert d["v"] == 8 and d["server"] == [{"id": "a.example"}] and d["arbeit"][0]["name"] == "t"
    assert len(p["sigs"]) == 2 and isinstance(p["sig"], str)
    monkeypatch.setenv("FED_WURZEL", _pub_b64(alt_k))
    monkeypatch.setattr(serverliste, "WURZELN", ())
    assert serverliste.pruefen(p) is not None                                  # Knoten ohne Schalter (Phase A)
    monkeypatch.setenv("FED_TESTNETZ", "1")
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert serverliste.pruefen(p) is not None                                  # Testnetz-Knoten nach Phase B
    # Lockerungen des Werkzeugs
    monkeypatch.setattr(sl, "VOR_LIVEGANG", False)
    assert sl._locker()
    monkeypatch.delenv("FED_TESTNETZ")
    assert not sl._locker()
    monkeypatch.setattr(sl, "VOR_LIVEGANG", True)
    assert sl._locker()


def test_admin_zeigt_testnetz(netz, monkeypatch):
    from app.federation import api, serverliste
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert api.admin_serverliste(admin=None)["testnetz"] is False
    monkeypatch.setenv("FED_TESTNETZ", "1")
    r = api.admin_serverliste(admin=None)
    assert r["testnetz"] is True and r["wurzeln"] == 3 and r["modus"] == "2-von-3"
