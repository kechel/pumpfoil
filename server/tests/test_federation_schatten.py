"""Wechsel der gemeinsamen Auswertung (02.12.2026): Stichtage/wirkt_ab, Schattenkopie + Umschalten,
Notfall-Fassung nur mit Wurzel, Event-Ausnahmen, Gueltigkeit aelterer Sessions.

Jan, 02.12.2026: „… in einer kopie ab 7 tage im voraus schon berechnet und dann nur noch umgeschaltet" · „neue analyse mit
gueltigkeit erst ab datum x.y." · „bei events … ueberschreiben … aber nicht default" · „eine 'emergency' funktion zum
sofortigen neuberechnen auf allen nodes". Nur Testschluessel (tmp_path); Nachrechnen nur mit eigenen Test-Sessions."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _konto, _pub_b64, fed  # noqa: F401  (Fixture)
from test_federation_arbeit import _pem, drei  # noqa: F401  (Fixture drei)
from test_federation_fassung_auto import A, B, C, offen, werkzeug  # noqa: F401  (Fixtures)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


JETZT = datetime.now(timezone.utc).replace(microsecond=0)


# ------------------------------------------------------------------ Werkzeug: wirkt_ab, Erklaerung, Notfall
def test_fassung_auto_wirkt_ab_aus_neuen_stichtagen(werkzeug, tmp_path, monkeypatch):
    from app.federation import netzprofil, serverliste
    sl = werkzeug["sl"]
    monkeypatch.setattr(sl, "VOR_LIVEGANG", True)
    basis = [{"id": "sprint_v7", "ab": "2026-11-18T07:00:00Z", "text": "alt", "text_en": "old"}]
    monkeypatch.setattr(sl, "_stichtage_lokal", lambda: list(basis))
    aus = tmp_path / "f1.json"
    sl.fassung_auto(str(werkzeug["leer"]), None, "c1", str(aus), werkzeug["arbeit"], fingerabdruck=B)
    assert serverliste.einspielen(json.loads(aus.read_text())) == "fassungen"
    f1 = netzprofil.fassungen()[-1]
    assert f1["wirkt_ab"] is None and "rueckwirkend" in f1["erklaerung"]["de"]       # vorige ohne Liste: rueckwirkend
    assert f1["stichtage"] == [{"id": "sprint_v7", "ab": "2026-11-18T07:00:00Z"}]
    neu = {"id": "probe_x", "ab": "2026-12-20T08:00:00Z", "text": "Neue Probe.", "text_en": "New probe."}
    monkeypatch.setattr(sl, "_stichtage_lokal", lambda: basis + [neu])
    doc = tmp_path / "doc.json"
    doc.write_text(json.dumps({"instanz": "node1.test", "fassungen": serverliste.dokument_paket("fassungen")}))
    aus2 = tmp_path / "f2.json"
    sl.fassung_auto(str(doc), None, "c2", str(aus2), werkzeug["arbeit"], fingerabdruck=C)
    assert serverliste.einspielen(json.loads(aus2.read_text())) == "fassungen"
    f2 = netzprofil.fassungen()[-1]
    assert f2["wirkt_ab"] == "2026-12-20T08:00:00Z" and f2["erklaerung"] == {"de": "Neue Probe.", "en": "New probe."}
    assert f2["auch_laufende_events"] is False and not f2.get("notfall")


def test_notfall_nur_mit_wurzel_und_vertrag_sieben_tage(werkzeug, drei, tmp_path, monkeypatch):
    from app.federation import netzprofil, serverliste
    sl = werkzeug["sl"]
    k1, k2, _k3 = drei
    monkeypatch.setattr(sl, "VOR_LIVEGANG", False)
    aus = tmp_path / "n.json"
    sl.fassung(str(werkzeug["leer"]), "notfall-1", None, B, None, "c", False, str(aus), werkzeug["arbeit"],
               wurzel=[_pem(tmp_path, "w1.pem", k1), _pem(tmp_path, "w2.pem", k2)],
               erklaerung={"de": "Grober Fehler.", "en": "Severe bug."}, wirkt_ab="alle", notfall=True,
               auch_laufende_events=True)
    assert serverliste.einspielen(json.loads(aus.read_text())) == "fassungen"
    f = netzprofil.fassungen()[-1]
    assert f["notfall"] and netzprofil.notfall_gueltig(f)
    assert netzprofil.umschalt_ab(f) <= datetime.now(timezone.utc)              # sofort, trotz Livegang
    # derselbe Eintrag mit einem Beleg, den NICHT die Wurzel signiert hat: kein Notfall, Vertrag 7 Tage greift
    falsch = dict(f)
    fremd = Ed25519PrivateKey.generate()
    inhalt = f["notfall_beleg"]["inhalt"]
    import base64
    falsch["notfall_beleg"] = {"inhalt": inhalt, "sigs": [{"key": _pub_b64(fremd),
                                                           "sig": base64.b64encode(fremd.sign(inhalt.encode())).decode()}]}
    assert not netzprofil.notfall_gueltig(falsch)
    assert netzprofil.umschalt_ab(falsch) >= datetime.fromisoformat(f["angekuendigt"].replace("Z", "+00:00")) + timedelta(days=7)
    # geaenderte Optionen gegenueber dem Beleg (z. B. auch_laufende_events weg) -> ungueltig
    assert not netzprofil.notfall_gueltig({**f, "auch_laufende_events": False})
    # Werkzeug: --notfall ohne Wurzel wird abgelehnt
    with pytest.raises(SystemExit):
        sl.fassung(str(werkzeug["leer"]), "notfall-2", None, C, None, "c", False, str(tmp_path / "x.json"),
                   werkzeug["arbeit"], wurzel=None, erklaerung={"de": "x", "en": "x"}, wirkt_ab="alle", notfall=True)


def test_aeltere_sessions_bleiben_mit_altem_stand_gueltig(monkeypatch):
    """wirkt_ab: Sessions davor rechnet der neue Code genauso -> alter Stand dauerhaft gueltig, auch nach Ablauf (+30 Tage)."""
    from app.federation import netzprofil
    alt = {"fassung": "a", "fingerabdruck": A, "angekuendigt": "2026-01-01T00:00:00Z", "gilt_ab": "2026-01-01T00:00:00Z"}
    neu = {"fassung": "b", "fingerabdruck": B, "angekuendigt": "2026-02-01T00:00:00Z", "gilt_ab": "2026-02-01T00:00:00Z",
           "wirkt_ab": "2026-02-01T00:00:00Z"}
    spaet = datetime(2026, 6, 1, tzinfo=timezone.utc)                              # alte Fassung laengst abgelaufen
    assert netzprofil.zaehlt({"auswertung": A, "start": "2026-01-15T10:00:00Z"}, spaet, [alt, neu])
    assert not netzprofil.zaehlt({"auswertung": A, "start": "2026-02-02T10:00:00Z"}, spaet, [alt, neu])
    assert not netzprofil.zaehlt({"auswertung": A, "start": "2026-01-15T10:00:00Z"}, spaet, [alt, {**neu, "wirkt_ab": None}])
    assert netzprofil.zaehlt({"auswertung": B, "start": "2026-02-02T10:00:00Z"}, spaet, [alt, neu])
    # bewusst umgestelltes Event: zusaetzlicher Stand gilt dort
    assert netzprofil.zaehlt({"auswertung": C, "start": "2026-02-02T10:00:00Z"}, spaet, [alt, neu], extra={C})


# ------------------------------------------------------------------ Knoten: Schatten vorrechnen, umschalten
@pytest.fixture
def schatten_test(offen, monkeypatch):
    """Fassung fuer den aktuellen Stand nach dem Livegang; Schnappschuss/Anwenden ersetzt (die Test-Sessions haben keine
    echten Rohdaten — der echte Weg steckt in test_schatten.py im oeffentlichen Teil)."""
    from app.analysis import schatten
    from app.federation import netzprofil, serverliste
    monkeypatch.setenv("FED_AUTO_NACHRECHNEN", "1")
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    fp = netzprofil.code_fingerabdruck()
    stand = {"f": {"fassung": "neu", "fingerabdruck": fp, "angekuendigt": _iso(JETZT), "gilt_ab": _iso(JETZT + timedelta(days=7)),
                   "wirkt_ab": None}}
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [stand["f"]])
    gerechnet, angewendet = [], []
    monkeypatch.setattr(schatten, "rechnen", lambda sid: gerechnet.append(sid) or {"v": 1, "marke": None, "ergebnis": {},
                                                                                  "session": {}})
    monkeypatch.setattr(schatten, "aktuell", lambda s, snap: True)
    monkeypatch.setattr(schatten, "anwenden", lambda db, s, snap, commit=True: angewendet.append(s.id))
    return {**offen, "stand": stand, "fp": fp, "vorgerechnet": gerechnet, "angewendet": angewendet}


def test_schatten_vor_stichtag_dann_umschalten(schatten_test, monkeypatch):
    from app.federation import nachrechnen, netzprofil
    from app.federation.wechsel import FedSchatten
    t = schatten_test
    db, ids, fp = t["db"], t["ids"], t["fp"]
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "5")
    r = nachrechnen.schritt(db)
    assert "schatten" in r and r["schatten"]["vorgerechnet"] == 3 and r["schatten"]["ohne_rohdaten"] == 1
    assert sorted(t["vorgerechnet"]) == sorted(ids[:3])
    assert {z.session_id for z in db.query(FedSchatten).filter(FedSchatten.session_id.in_(ids))} == set(ids[:3])
    assert set(netzprofil.je_session(db, ids).values()) == {"alt0000000000000"}     # angezeigt bleibt der alte Stand
    assert t["gerechnet"] == []                                                       # nichts direkt gerechnet
    st = nachrechnen.status(db)
    assert st["grund"] == "vor_gilt_ab" and st["schatten"]["vorgerechnet"] >= 3
    # Stichtag erreicht (Vertrag: angekuendigt vor 8 Tagen): Schatten werden uebernommen, nicht neu gerechnet
    t["stand"]["f"] = {**t["stand"]["f"], "angekuendigt": _iso(JETZT - timedelta(days=8)), "gilt_ab": _iso(JETZT - timedelta(days=1))}
    r = nachrechnen.schritt(db)
    assert r["umgeschaltet"]["umgeschaltet"] == 3 and sorted(t["angewendet"]) == sorted(ids[:3])
    assert set(netzprofil.je_session(db, ids[:3]).values()) == {netzprofil.fp_fuer("pumpfoil")}   # je Rechenweg
    assert db.query(FedSchatten).filter(FedSchatten.session_id.in_(ids)).count() == 0
    assert t["gerechnet"] == []                                                       # Session ohne Rohdaten: markiert


def test_wirkt_ab_rechnet_aeltere_sessions_nicht_vor(schatten_test, monkeypatch):
    from app import models
    from app.federation import nachrechnen, netzprofil
    t = schatten_test
    db, ids = t["db"], t["ids"]
    for i, sid in enumerate(ids):
        db.get(models.Session, sid).started_at = JETZT - timedelta(days=10 - i)
    db.commit()
    grenze = JETZT - timedelta(days=8, hours=12)                                     # nur ids[2], ids[3] danach
    t["stand"]["f"] = {**t["stand"]["f"], "wirkt_ab": _iso(grenze)}
    alt = {"fassung": "alt", "fingerabdruck": "alt0000000000000", "angekuendigt": "2026-01-01T00:00:00Z",
           "gilt_ab": "2026-01-01T00:00:00Z"}                                       # der alte Stand hatte eine Fassung
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [alt, t["stand"]["f"]])
    assert sorted(nachrechnen.offene(db, t["fp"])) == sorted(ids[2:])
    # ohne Fassung fuer den alten Stand (nie netzweit gueltig): auch die aelteren sind offen
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [t["stand"]["f"]])
    assert sorted(nachrechnen.offene(db, t["fp"])) == sorted(ids)


def test_vor_livegang_gilt_ab_auch_in_der_zukunft(schatten_test, monkeypatch):
    """Seit 02.12.2026 keine Sofort-Sonderregel vor dem Livegang: gilt_ab in der Zukunft -> Schatten, danach Umschalten;
    nur der 7-Tage-Mindestvorlauf entfaellt (Umschalten genau am gilt_ab)."""
    from app.federation import nachrechnen, serverliste
    t = schatten_test
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", True)
    t["stand"]["f"] = {**t["stand"]["f"], "gilt_ab": _iso(JETZT + timedelta(hours=3))}
    ok, grund, ab = nachrechnen.freigabe(t["db"])
    assert not ok and grund == "vor_gilt_ab" and ab == t["stand"]["f"]["gilt_ab"]
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "5")
    assert nachrechnen.schritt(t["db"])["schatten"]["vorgerechnet"] == 3
    t["stand"]["f"] = {**t["stand"]["f"], "gilt_ab": _iso(JETZT - timedelta(minutes=1))}
    assert nachrechnen.schritt(t["db"])["umgeschaltet"]["umgeschaltet"] == 3


def test_aeltere_ohne_fruehere_fassung_zuerst_endgueltig(schatten_test, monkeypatch):
    """Jan 02.12.2026: Sessions vor wirkt_ab, die eine fruehere RUECKWIRKENDE Fassung noch nicht haben, bleiben nicht fuer
    immer auf dem alten Stand — sie werden VOR dem Schatten direkt gerechnet (der neue Stand rechnet sie wie die vorige,
    die schon gilt). Wer die vorige schon hat, bleibt dauerhaft gueltig."""
    from app import models
    from app.federation import nachrechnen, netzprofil
    t = schatten_test
    db, ids, fp = t["db"], t["ids"], t["fp"]
    grenze = JETZT - timedelta(days=5)
    for i, sid in enumerate(ids):                                                   # ids[0], ids[1] vor wirkt_ab
        db.get(models.Session, sid).started_at = grenze + timedelta(days=-3 + i * 2)
    db.commit()
    vorige = {"fassung": "c", "fingerabdruck": C, "angekuendigt": _iso(JETZT - timedelta(days=9)),
              "gilt_ab": _iso(JETZT - timedelta(days=2)), "wirkt_ab": None}
    neu = {**t["stand"]["f"], "angekuendigt": _iso(JETZT), "gilt_ab": _iso(JETZT + timedelta(hours=3)), "wirkt_ab": _iso(grenze)}
    stand = {"fs": [vorige, neu]}
    monkeypatch.setattr(netzprofil, "fassungen", lambda: stand["fs"])
    db.execute(text(f"UPDATE {netzprofil.TABELLE} SET fingerabdruck = :c WHERE session_id = :s"), {"c": C, "s": ids[1]})
    db.commit()                                                                      # ids[1] hat die vorige schon
    assert nachrechnen.vorab(db, fp) == [ids[0]]
    assert sorted(nachrechnen.offene(db, fp)) == sorted([ids[0], ids[2], ids[3]])
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "5")
    r = nachrechnen.schritt(db)
    assert r["vorab"]["gerechnet"] == 1 and t["gerechnet"] == [ids[0]] and t["vorgerechnet"] == []
    r = nachrechnen.schritt(db)                                                      # danach erst der Schatten
    assert "schatten" in r and sorted(t["vorgerechnet"]) == [ids[2]]                 # ids[3] ohne Rohdaten
    # gilt die vorige selbst noch nicht: nichts vorab (dann Schatten wie alle)
    stand["fs"] = [{**vorige, "gilt_ab": _iso(JETZT + timedelta(hours=1))}, neu]
    assert nachrechnen.vorab(db, fp) == []


def test_notfall_sofort_groessere_portion(schatten_test, monkeypatch):
    from app.federation import nachrechnen, netzprofil
    t = schatten_test
    t["stand"]["f"] = {**t["stand"]["f"], "gilt_ab": _iso(JETZT), "notfall": True}
    monkeypatch.setattr(netzprofil, "notfall_gueltig", lambda f: True)
    monkeypatch.setenv("FED_NACHRECHNEN_PORTION", "1")
    r = nachrechnen.schritt(t["db"])
    assert "schatten" not in r and r["gerechnet"] == 3                              # sofort, Portion x4 statt 1


# ------------------------------------------------------------------ Event-Ausnahmen
def test_event_ausnahme_nur_ueber_fassung(fed, monkeypatch):
    """Laufende Events: gesperrt, ausser eine Fassung stellt sie ausdruecklich mit um. Ein Knopf je Event bzw. ein
    `neue_analyse` im Event-Paket zaehlt seit 03.12.2026 NICHT mehr (Jan: „es muss immer die erlaubte version benutzt
    werden, auch emergency muss den gleichen weg nehmen")."""
    from app.federation import fedweit, nachrechnen, netzprofil
    fp = netzprofil.code_fingerabdruck()
    a, b = JETZT - timedelta(days=1), JETZT + timedelta(days=5)
    pakete = [("fremd.test", 7, {"start": _iso(a), "ende": _iso(b)})]
    monkeypatch.setattr(fedweit, "_laufende_pakete", lambda db: pakete)
    monkeypatch.setattr(nachrechnen, "ziel_fassung", lambda fp=None: {"fingerabdruck": fp})
    db = fed["db"]
    assert any(x <= JETZT <= y for x, y in nachrechnen._event_fenster(db, fp))        # Standard: gesperrt
    pakete[0] = ("fremd.test", 7, {"start": _iso(a), "ende": _iso(b), "neue_analyse": {"fingerabdruck": fp, "am": _iso(JETZT)}})
    assert any(x == a for x, y in nachrechnen._event_fenster(db, fp))                 # Paket-Feld wirkt nicht mehr
    monkeypatch.setattr(nachrechnen, "ziel_fassung", lambda fp=None: {"fingerabdruck": fp, "auch_laufende_events": True})
    assert nachrechnen._event_fenster(db, fp) == []                                   # Fassung mit Schalter


def test_kein_event_knopf_mehr(client, fed, monkeypatch):
    """Der Admin-Endpunkt „mit neuer Analyse neu rechnen" ist weg; zusaetzliche Staende fuer Event-Wertungen kommen nur
    aus geltenden Fassungen mit auch_laufende_events."""
    from app.federation import netzprofil, wechsel
    r = client.post("/api/fed/admin/event/1/neue-analyse", json={"bestaetigt": True})
    assert r.status_code in (404, 405)
    jetzt = JETZT
    f = {"fassung": "n", "fingerabdruck": "n" * 16, "angekuendigt": _iso(jetzt - timedelta(hours=1)),
         "gilt_ab": _iso(jetzt - timedelta(hours=1)), "auch_laufende_events": True, "rechenwege": {"pumpfoil": "q" * 16}}
    monkeypatch.setattr(netzprofil, "fassungen", lambda: [f])
    assert wechsel.extra_fps(fed["db"], 1) == {"n" * 16, "q" * 16}
    f["auch_laufende_events"] = False
    assert wechsel.extra_fps(fed["db"], 1) is None


def test_nachrechnen_last_regler(tmp_path, monkeypatch):
    """Jan 02.12.2026: CPU- und RAM-Grenze je Knoten einstellbar (Regler im Fed-Admin), gedeckelt durch
    FED_NACHRECHNEN_CPU_MAX; der Takt rechnet nur darunter, das Zeitbudget waechst mit der CPU-Grenze."""
    from app.config import get_settings
    from app.federation import nachrechnen
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    monkeypatch.delenv("FED_NACHRECHNEN_BUDGET", raising=False)
    monkeypatch.delenv("FED_NACHRECHNEN_LAST", raising=False)
    monkeypatch.delenv("FED_NACHRECHNEN_CPU_MAX", raising=False)
    e = nachrechnen.einstellung()
    assert e == {"cpu_pct": 60, "ram_pct": 85, "cpu_max": 100, "quelle": "vorgabe"}
    assert nachrechnen.einstellung_setzen(100, 99) == {"cpu_pct": 100, "ram_pct": 95, "cpu_max": 100, "quelle": "admin"}
    assert nachrechnen._budget() == 25.0
    monkeypatch.setenv("FED_NACHRECHNEN_CPU_MAX", "60")                              # pumpfoil.org
    assert nachrechnen.einstellung()["cpu_pct"] == 60 and nachrechnen.einstellung_setzen(90, 50)["cpu_pct"] == 60
    monkeypatch.setattr(nachrechnen.os, "getloadavg", lambda: (0.5 * (nachrechnen.os.cpu_count() or 1), 0, 0))
    monkeypatch.setattr(nachrechnen, "_ram_pct", lambda: (40.0, 4096))
    assert not nachrechnen._last_zu_hoch()                                           # 50 % < 60 %, RAM 40 % < 50 %
    monkeypatch.setattr(nachrechnen, "_ram_pct", lambda: (70.0, 4096))
    assert nachrechnen._last_zu_hoch()                                               # RAM ueber der Grenze
    nachrechnen.einstellung_setzen(40, 90)
    monkeypatch.setattr(nachrechnen, "_ram_pct", lambda: (40.0, 4096))
    assert nachrechnen._last_zu_hoch()                                               # CPU 50 % > 40 %
    s = nachrechnen.system()
    assert s["cpus"] >= 1 and len(s["cpu_pct"]) == 3 and s["ram_pct"] == 40


def _quadrat_pid(x):
    import os as _os
    import time as _t
    _t.sleep(0.2)
    return x * x, _os.getpid()


def test_verteilen_auf_mehrere_prozesse():
    """Jan 02.12.2026: „parallelisiert das ueberhaupt auf mehrere cpus?" — jetzt ja: N Rechenprozesse, alle Ergebnisse
    kommen zurueck, die Stueckzahl-Grenze gilt, bei n=1 alles im selben Prozess."""
    import os
    from app.federation import nachrechnen
    erg = list(nachrechnen._verteilen(_quadrat_pid, [(i,) for i in range(6)], anzahl=100, budget_s=30, n=3))
    assert sorted(e[0] for _, e in erg) == [i * i for i in range(6)]
    pids = {e[1] for _, e in erg}
    assert len(pids) > 1 and os.getpid() not in pids                                 # wirklich parallel, eigene Prozesse
    assert len(list(nachrechnen._verteilen(_quadrat_pid, [(i,) for i in range(6)], anzahl=4, budget_s=30, n=3))) == 4
    einzeln = list(nachrechnen._verteilen(_quadrat_pid, [(i,) for i in range(3)], anzahl=100, budget_s=30, n=1))
    assert {e[1] for _, e in einzeln} == {os.getpid()}
    # Zeitbudget: die erste startet immer, danach keine neuen mehr
    assert len(list(nachrechnen._verteilen(_quadrat_pid, [(i,) for i in range(6)], anzahl=100, budget_s=0, n=3))) == 1
