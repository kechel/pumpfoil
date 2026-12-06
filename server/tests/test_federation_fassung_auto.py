"""Fassungen automatisch: ankuendigen beim Ausrollen, Knoten rechnen selbst nach, Zwischenspeicher sofort (02.12.2026).

Jan, 02.12.2026: „aber warum merken die nodes das nicht selber? kann ja nicht sein das wir das manuell anstossen muessen".
Nur Testschluessel (tmp_path). Nachrechnen: run_analysis ist ersetzt (`nachrechnen._rechnen`), nur eigene Test-Sessions
(`nur_ids`) — die Test-DB ist geteilt."""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _konto, _sichtbare_session, fed  # noqa: F401  (Fixture)
from test_federation_arbeit import _dok, _liste, _modul, _pem, drei  # noqa: F401  (Fixture drei)

A, B, C = "a" * 16, "b" * 16, "c" * 16


def _f(name, fp, ab="2026-11-01T00:00:00Z"):
    return {"fassung": name, "fingerabdruck": fp, "angekuendigt": ab, "gilt_ab": ab}


@pytest.fixture
def werkzeug(drei, tmp_path):
    """Serverliste (Wurzel 2-von-3) mit Arbeitsschluessel; Fassungen-Dokument v1 mit Fassung „alt" = A (eingespielt).
    `leer` = dieses Dokument, wie GET /fed/v1/fassungen es liefert (Name aus der Zeit, als die Fassung noch in der
    Serverliste eingebettet war — der Uebergang ist seit 06.12.2026 entfallen)."""
    from app.federation import serverliste
    k1, k2, _k3 = drei
    a = Ed25519PrivateKey.generate()
    liste = tmp_path / "liste.json"
    liste.write_text(json.dumps(_liste(5, k1, k2, arbeit=[(a, ["pakete", "fassungen"], None)])))
    assert serverliste.uebernehmen(json.loads(liste.read_text()))
    dok = _dok("fassungen", 1, a, auswertung=[_f("alt", A)])
    assert serverliste.einspielen(dok) == "fassungen"
    leer = tmp_path / "fassungen-alt.json"
    leer.write_text(json.dumps({"instanz": "node1.test", "fassungen": dok}))
    return {"sl": _modul("sl_auto", "serverliste.py"), "liste": liste, "leer": leer, "arbeit": _pem(tmp_path, "a.pem", a)}


def test_fassung_auto_kuendigt_nur_bei_neuem_fingerabdruck_an(werkzeug, tmp_path, monkeypatch):
    from app.federation import netzprofil, serverliste
    sl, aus = werkzeug["sl"], tmp_path / "f-neu.json"
    monkeypatch.setattr(sl, "VOR_LIVEGANG", True)
    # gleicher Fingerabdruck wie die zuletzt angekuendigte Fassung: nichts, keine Datei
    assert sl.fassung_auto(str(werkzeug["leer"]), None, "abc", str(aus), werkzeug["arbeit"],
                           fingerabdruck=A) is None
    assert not aus.exists()
    # ohne gilt_ab: jetzt + 7 Tage (auch vor dem Livegang, seit 02.12.2026)
    v = tmp_path / "f-vorlauf.json"
    sl.fassung_auto(str(werkzeug["leer"]), None, "abc", str(v), werkzeug["arbeit"], fingerabdruck=B)
    ab = json.loads(json.loads(v.read_text())["inhalt"])["auswertung"][-1]["gilt_ab"]
    assert datetime.fromisoformat(ab.replace("Z", "+00:00")) >= datetime.now(timezone.utc) + timedelta(days=7)
    # neuer Fingerabdruck mit gilt_ab=jetzt: Fassung JJJJ-MM-TT-a, sofort gueltig, Commit dabei, alte bleibt im Dokument
    heute = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    assert sl.fassung_auto(str(werkzeug["leer"]), None, "abc", str(aus), werkzeug["arbeit"],
                           fingerabdruck=B, gilt_ab="jetzt") == f"{heute}-a"
    assert serverliste.einspielen(json.loads(aus.read_text())) == "fassungen"
    fs = netzprofil.fassungen()
    assert [f["fassung"] for f in fs] == ["alt", f"{heute}-a"] and fs[-1]["commit"] == "abc"
    assert datetime.fromisoformat(fs[-1]["gilt_ab"].replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    assert B in netzprofil.gueltige()
    # danach Eingabe = das Dokument (wie curl /fed/v1/fassungen): gleich -> nichts; wieder neu -> „-b", v steigt
    doc = tmp_path / "doc.json"
    doc.write_text(json.dumps({"instanz": "node1.test", "fassungen": serverliste.dokument_paket("fassungen")}))
    aus2 = tmp_path / "f-neu2.json"
    assert sl.fassung_auto(str(doc), None, "def", str(aus2), werkzeug["arbeit"], fingerabdruck=B) is None
    assert not aus2.exists()
    assert sl.fassung_auto(str(doc), None, "def", str(aus2), werkzeug["arbeit"],
                           fingerabdruck=C) == f"{heute}-b"
    assert serverliste.einspielen(json.loads(aus2.read_text())) == "fassungen"
    assert serverliste.dokument("fassungen")["v"] == 3


def test_fassung_auto_nach_livegang_sieben_tage_vorlauf(werkzeug, tmp_path, monkeypatch):
    from app.federation import netzprofil, serverliste
    sl, aus = werkzeug["sl"], tmp_path / "f.json"
    monkeypatch.setattr(sl, "VOR_LIVEGANG", False)
    assert sl.fassung_auto(str(werkzeug["leer"]), None, "abc", str(aus), werkzeug["arbeit"],
                           fingerabdruck=B)
    assert serverliste.einspielen(json.loads(aus.read_text())) == "fassungen"
    neu = netzprofil.fassungen()[-1]
    ab = datetime.fromisoformat(neu["gilt_ab"].replace("Z", "+00:00"))
    assert ab >= datetime.now(timezone.utc) + timedelta(days=7)


def test_code_teile_lokal_wie_netzprofil_und_stand_holen_wartet(werkzeug, monkeypatch):
    """Die Code-Teile des Arbeitsbaums == netzprofil._teile_code; _stand_holen nimmt nur einen Knoten mit diesem Code."""
    import io
    import urllib.request
    from app.federation import netzprofil
    sl = werkzeug["sl"]
    lokal = sl._code_teile_lokal()
    teile = netzprofil._teile_code()
    assert lokal == {k: teile[k] for k in lokal}
    antwort = {"auswertung": {"fingerabdruck": B, "teile": {**teile, "quellen": "alt000000000"}}}
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(antwort).encode()))
    with pytest.raises(SystemExit) as e:                                    # alter Code auf dem Knoten: Abbruch, nie ankuendigen
        sl._stand_holen("http://node1.test", warten=0)
    assert e.value.code == 3
    antwort["auswertung"]["teile"] = dict(teile)
    assert sl._stand_holen("http://node1.test", warten=0)["fingerabdruck"] == B


def test_cache_neuer_stand_sofort_auch_aus_anderem_prozess(client, fed, werkzeug, drei, tmp_path, monkeypatch):
    """Nach Einspielen gilt der neue Stand sofort in /fed/v1/info — auch wenn ein ANDERER Prozess die Datei geschrieben hat
    (fed.py serverliste-einspielen, Abgleich-Takt; mehrere uvicorn-Worker)."""
    from app.federation import netzprofil, serverliste
    sl = werkzeug["sl"]
    monkeypatch.setattr(sl, "VOR_LIVEGANG", True)
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", True)
    fp = netzprofil.code_fingerabdruck()
    j = client.get("/fed/v1/info").json()["auswertung"]
    assert j["fassung"]["aktuell"] == "alt" and j["fassung"]["gueltig"] is False     # Dokument v1, Cache warm
    aus = tmp_path / "f.json"
    name = sl.fassung_auto(str(werkzeug["leer"]), None, "abc", str(aus), werkzeug["arbeit"],
                           fingerabdruck=fp, gilt_ab="jetzt")
    # „anderer Prozess": Datei direkt tauschen, ohne den Cache dieses Prozesses anzufassen
    ziel = serverliste._dok_pfad("fassungen")
    tmp = ziel.with_suffix(".x")
    tmp.write_text(aus.read_text())
    os.replace(tmp, ziel)
    j = client.get("/fed/v1/info").json()["auswertung"]
    assert j["fassung"]["aktuell"] == name and j["fassung"]["gueltig"] is True
    # Serverliste ebenso: neue Liste (hoehere v, ohne Arbeitsschluessel) von aussen -> Dokument gilt sofort nicht mehr
    k1, k2, _k3 = drei
    neu = serverliste._pfad().with_suffix(".x")
    neu.write_text(json.dumps(_liste(9, k1, k2)))
    os.replace(neu, serverliste._pfad())
    assert serverliste.aktuell()["v"] == 9 and serverliste.dokument("fassungen") is None


# ------------------------------------------------------------------ Knoten rechnen selbst nach
@pytest.fixture
def offen(client, fed, tmp_path, monkeypatch):
    """Vier eigene Sessions mit altem Stand; drei mit GPS-Rohdaten (die NEUESTE ohne). run_analysis ersetzt: merkt den
    aktuellen Fingerabdruck wie der Flush-Haken — ausser fuer `nie` (festgehaltene Auswertung)."""
    from sqlalchemy import text
    from app.config import get_settings
    from app.federation import nachrechnen, netzprofil
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    monkeypatch.setattr(os, "nice", lambda n: 0)
    monkeypatch.setattr(nachrechnen, "_last_zu_hoch", lambda: False)
    monkeypatch.setattr(nachrechnen, "_event_fenster", lambda db, fp=None: [])
    akt = netzprofil.code_fingerabdruck()          # Fassung fuer den aktuellen Stand, gilt schon (ohne: keine_fassung)
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [{"fassung": "jetzt", "fingerabdruck": akt,
                                                           "angekuendigt": "2026-01-01T00:00:00Z", "gilt_ab": "2026-01-01T00:00:00Z"}])
    db = fed["db"]
    import secrets
    z = secrets.token_hex(4)                       # geteilte Test-DB: Konto und Sessions je Lauf neu
    uid, _ = _konto(client, f"nachrechnen-{z}@example.org", f"Nachrechnen {z}")
    ss = [_sichtbare_session(db, uid, f"nachrechnen-{z}-{i}") for i in range(4)]
    ids = [s.id for s in ss]
    for s in ss[:3]:
        d = tmp_path / s.session_uuid / "gps"
        d.mkdir(parents=True)
        (d / "0.bin").write_bytes(b"x")
    db.execute(text(f"INSERT INTO {netzprofil.TABELLE} (session_id, fingerabdruck, at) VALUES (:s, 'alt0000000000000', now()) "
                    "ON CONFLICT (session_id) DO UPDATE SET fingerabdruck = EXCLUDED.fingerabdruck"), [{"s": i} for i in ids])
    db.commit()
    gerechnet, nie = [], set()

    def rechnen(db_, s):
        gerechnet.append(s.id)
        if s.id not in nie:
            db_.execute(text(f"UPDATE {netzprofil.TABELLE} SET fingerabdruck = :f WHERE session_id = :s"),
                        {"f": netzprofil.fp_fuer(s.sport_class), "s": s.id})
            db_.commit()
    monkeypatch.setattr(nachrechnen, "_rechnen", rechnen)
    orig = nachrechnen.offene
    monkeypatch.setattr(nachrechnen, "offene", lambda db_, fp=None, limit=None, nur_ids=None, ohne_event=False, **kw: orig(db_, fp, limit, ids if nur_ids is None else [i for i in nur_ids if i in ids], ohne_event, **kw))
    return {"db": db, "ids": ids, "gerechnet": gerechnet, "nie": nie}


def test_nachrechnen_portionsweise_ohne_rohdaten_markiert(offen, monkeypatch):
    from app.federation import nachrechnen, netzprofil
    db, ids = offen["db"], offen["ids"]
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "1")
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "2")
    r = nachrechnen.schritt(db)
    assert r["gerechnet"] == 2 and r["ohne_rohdaten"] == 1 and r["offen"] == 1      # neueste zuerst; die ohne Rohdaten markiert
    assert offen["gerechnet"] == [ids[2], ids[1]]
    assert netzprofil.je_session(db, [ids[3]])[ids[3]] == netzprofil.OHNE_ROHDATEN
    r = nachrechnen.schritt(db)
    assert r["gerechnet"] == 1 and r["offen"] == 0
    assert nachrechnen.schritt(db) == 0                                              # nichts mehr offen
    assert set(netzprofil.je_session(db, ids[:3]).values()) == {netzprofil.fp_fuer("pumpfoil")}   # je Rechenweg


def test_nachrechnen_auslassen_nicht_gespeicherter_session(offen, monkeypatch):
    """Speichert run_analysis nichts mit dem neuen Stand (festgehalten, Fehler), wird die Session fuer diesen Stand nicht
    wieder versucht — der Schritt haengt nie an ihr fest."""
    from app.federation import nachrechnen
    db, ids = offen["db"], offen["ids"]
    offen["nie"].add(ids[2])
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "1")
    r = nachrechnen.portion(db, anzahl=1, nur_ids=ids)
    assert r["ausgelassen"] == 1 and r["gerechnet"] == 0
    r = nachrechnen.portion(db, anzahl=5, nur_ids=ids)
    assert r["gerechnet"] == 2 and r["offen"] == 0 and offen["gerechnet"].count(ids[2]) == 1
    assert nachrechnen.status(db)["ausgelassen"] == 1


def test_nachrechnen_abschalter_kein_knoten_event(offen, monkeypatch):
    from app.federation import nachrechnen
    db = offen["db"]
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "0")
    assert nachrechnen.schritt(db) == "aus" and offen["gerechnet"] == []
    assert nachrechnen.status(db)["an"] is False
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "1")
    monkeypatch.setattr(nachrechnen, "_event_fenster", lambda db_, fp=None: None)      # Events nicht pruefbar -> im Zweifel nicht
    assert nachrechnen.schritt(db) == "event" and offen["gerechnet"] == []
    monkeypatch.setattr(nachrechnen, "_event_fenster", lambda db_, fp=None: [])
    monkeypatch.setattr(nachrechnen, "_last_zu_hoch", lambda: True)
    assert nachrechnen.schritt(db) == "last" and offen["gerechnet"] == []
    monkeypatch.delenv("FED_INSTANZ")
    assert nachrechnen.schritt(db) == "kein_knoten"


def test_nachrechnen_nach_livegang_erst_ab_gilt_ab(offen, monkeypatch):
    """Nach dem Livegang: vor gilt_ab der Fassung mit diesem Stand KEIN Nachrechnen (alle Knoten stellen gemeinsam um),
    ab gilt_ab ja; ohne Fassung fuer diesen Stand nie. Vor dem Livegang sofort (die anderen Tests)."""
    from app.federation import nachrechnen, netzprofil, serverliste
    db = offen["db"]
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "1")
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    fp = netzprofil.code_fingerabdruck()
    jetzt = datetime.now(timezone.utc)
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [])
    assert nachrechnen.schritt(db) == "keine_fassung"
    spaeter = [_f("alt", A, iso(jetzt - timedelta(days=30))),
               {"fassung": "neu", "fingerabdruck": fp, "angekuendigt": iso(jetzt), "gilt_ab": iso(jetzt + timedelta(days=7))}]
    monkeypatch.setattr(netzprofil, "fassungen", lambda: spaeter)
    from app.analysis import schatten                     # seit 02.12.2026: vor gilt_ab VORrechnen (Schattenkopie)
    monkeypatch.setattr(schatten, "rechnen", lambda sid: None)   # hier: Vorrechnen scheitert -> am Stichtag frisch
    r = nachrechnen.schritt(db)
    assert r["ab"] == spaeter[1]["gilt_ab"] and "schatten" in r and offen["gerechnet"] == []
    assert nachrechnen.status(db)["ab"] == spaeter[1]["gilt_ab"]
    ok, grund, _ = nachrechnen.freigabe(db, fp, jetzt + timedelta(days=7, minutes=1))
    assert ok and grund == "frei"
    spaeter[1].update(angekuendigt=iso(jetzt - timedelta(days=8)), gilt_ab=iso(jetzt - timedelta(days=1)))
    assert nachrechnen.schritt(db)["gerechnet"] >= 1


def test_nachrechnen_event_pruefung_und_sync_schritt(fed):
    """Die echte Event-Pruefung laeuft ohne Fehler; sync.lauf hat den Schritt zuletzt (nice), der Web-Aufruf nicht."""
    from app.federation import nachrechnen, sync
    assert isinstance(nachrechnen._event_fenster(fed["db"]), list)
    import inspect
    quelle = inspect.getsource(sync.lauf)
    assert "nachrechnen" in quelle and quelle.index("hotswap_ersatz") < quelle.index('"nachrechnen"')


def test_nachrechnen_stellt_nur_event_sessions_zurueck(offen, monkeypatch):
    """Jan 02.12.2026: ein vierwoechiges Event haelt nicht das ganze Nachrechnen an — nur Sessions im Event-Zeitraum
    warten, alle anderen werden gerechnet."""
    from app.federation import nachrechnen
    db, ids = offen["db"], offen["ids"]
    from app import models
    jetzt = datetime.now(timezone.utc)
    alt = db.get(models.Session, ids[2])            # eine Session mit Rohdaten weit vor dem Event
    alt.started_at = jetzt - timedelta(days=60)
    db.commit()
    monkeypatch.setattr(nachrechnen, "_event_fenster", lambda db_, fp=None: [(jetzt - timedelta(days=3), jetzt + timedelta(days=20))])
    r = nachrechnen.portion(db, anzahl=10, nur_ids=ids)
    assert offen["gerechnet"] == [ids[2]]           # nur die alte; die im Event-Zeitraum bleiben
    assert nachrechnen.status(db)["im_event"] >= 2
    monkeypatch.setattr(nachrechnen, "_event_fenster", lambda db_, fp=None: [])
    nachrechnen.portion(db, anzahl=10, nur_ids=ids)
    assert ids[0] in offen["gerechnet"] and ids[1] in offen["gerechnet"]
