"""GET /api/sessions/longest-runs: die laengsten EIGENEN Laeufe ueber alle Sessions (Jan, 02.10.2026)."""
import json
import uuid
from datetime import datetime, timezone

from app import models
from app.db import SessionLocal


def _konto(client, mail):
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return auth, client.get("/api/auth/me", headers=auth).json()["id"]


def _session(uid, dauern, pumpfoil=True, sport="pumpfoil", placement=None):
    db = SessionLocal()
    s = models.Session(session_uuid=str(uuid.uuid4()), started_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
                       user_id=uid, is_pumpfoil=pumpfoil, sport_class=sport, status="analyzed",
                       placement=placement)
    db.add(s); db.flush()
    segs = [{"duration_s": d, "distance_m": d * 4, "i_start": 0, "i_end": 1} for d in dauern]
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", detection="model", num_runs=len(segs),
                                 segments_json=json.dumps(segs),
                                 metrics_json=json.dumps({"is_pumpfoil": pumpfoil, "detection": "model"})))
    db.commit(); sid = s.id; db.close()
    return sid


def test_laengste_eigene_laeufe_sortiert_und_gefiltert(client):
    ich, uid = _konto(client, "laeufe@lang.example.com")
    _, fremd = _konto(client, "fremd@lang.example.com")
    a = _session(uid, [30, 300, 45])
    b = _session(uid, [120, 600])
    _session(uid, [9999], pumpfoil=False)            # kein Pumpfoil -> zaehlt nicht
    _session(uid, [8888], sport="wingfoil")           # andere Sportart -> zaehlt nicht
    _session(fremd, [7777])                           # fremde Session -> nie
    r = client.get("/api/sessions/longest-runs?n=3", headers=ich)
    assert r.status_code == 200, r.text
    got = [(x["session_id"], x["run_idx"], x["duration_s"]) for x in r.json()]
    assert got == [(b, 1, 600), (a, 1, 300), (b, 0, 120)]


def test_nur_brett(client):
    ich, uid = _konto(client, "brett@lang.example.com")
    _session(uid, [900])                              # Uhr, laenger -> faellt raus
    c = _session(uid, [50, 70], placement="board")
    r = client.get("/api/sessions/longest-runs?n=5&nur_brett=true", headers=ich)
    assert [(x["session_id"], x["run_idx"]) for x in r.json()] == [(c, 1), (c, 0)]


def _session_voll(uid, laeufe, sprints=None, foil_id=None):
    """laeufe: Liste von dicts (Segmentfelder); sprints: Liste je Lauf fuer sprint_json."""
    db = SessionLocal()
    s = models.Session(session_uuid=str(uuid.uuid4()), started_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
                       user_id=uid, is_pumpfoil=True, sport_class="pumpfoil", status="analyzed", foil_id=foil_id)
    db.add(s); db.flush()
    segs = [{"i_start": 0, "i_end": 1, **x} for x in laeufe]
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", detection="model", num_runs=len(segs),
                                 segments_json=json.dumps(segs),
                                 metrics_json=json.dumps({"is_pumpfoil": True, "detection": "model"}),
                                 sprint_json=json.dumps({"v": 7, "laeufe": sprints}) if sprints is not None else None))
    db.commit(); sid = s.id; db.close()
    return sid


def test_auswahl_nach_tempo_sprint_effizienz_und_foil(client):
    """Jan 02.12.2026: Auswahl auf der Vergleichsseite — schnellste (3 s), schnellste Minute / 100 m (Sprint je Lauf),
    effizienteste (Strecke je Pump, ab 10 Pumps), jeweils auch nur mit einem Foil."""
    ich, uid = _konto(client, "auswahl@lang.example.com")
    db = SessionLocal()
    f = models.Foil(brand="Testmarke", model="Probe", size="1000", span_cm=80, area_cm2=1000)
    db.add(f); db.commit(); fid = f.id; db.close()
    a = _session_voll(uid, [{"duration_s": 300, "max_3s": 5.0, "pumps": 50, "dist_per_pump_m": 2.0},
                            {"duration_s": 20, "max_3s": 6.5, "pumps": 3, "dist_per_pump_m": 9.0}],
                      sprints=[{"sprint_60s": 4.0, "sprint_100m": 4.4}, {}], foil_id=fid)
    b = _session_voll(uid, [{"duration_s": 100, "max_3s": 6.0, "pumps": 20, "dist_per_pump_m": 3.0}],
                      sprints=[{"sprint_60s": 4.8, "sprint_100m": 4.2}])

    def ids(q):
        r = client.get(f"/api/sessions/longest-runs?n=5&{q}", headers=ich)
        assert r.status_code == 200, r.text
        return [(x["session_id"], x["run_idx"]) for x in r.json()]
    assert ids("nach=dauer") == [(a, 0), (b, 0), (a, 1)]
    assert ids("nach=tempo") == [(a, 1), (b, 0), (a, 0)]
    assert ids("nach=minute") == [(b, 0), (a, 0)]                     # Lauf ohne Sprint faellt raus
    assert ids("nach=m100") == [(a, 0), (b, 0)]
    assert ids("nach=effizienz") == [(b, 0), (a, 0)]                  # 3 Pumps: zu wenige
    assert ids(f"nach=tempo&foil_id={fid}") == [(a, 1), (a, 0)]
    assert ids("foil_id=0") == [(b, 0)]                               # ohne Foil
    assert client.get("/api/sessions/longest-runs?nach=quatsch", headers=ich).status_code == 422
    foils = client.get("/api/sessions/longest-runs/foils", headers=ich).json()
    assert foils == [{"foil_id": fid, "label": "Testmarke Probe 1000", "area_cm2": 1000, "sessions": 1,
                      "stabs": [{"stab_id": 0, "label": None, "sessions": 1}]},
                     {"foil_id": 0, "label": None, "area_cm2": None, "sessions": 1, "stabs": [{"stab_id": 0, "label": None, "sessions": 1}]}]


def test_sprints_bei_empfindlichkeit_light_ueber_die_zeit(client):
    """Jan 02.12.2026: mit Preset „light" sind die Laeufe andere als die normalen — die Sprints je Lauf werden ueber die
    Zeit zugeordnet (Fenster liegt im Zeitraum des Preset-Laufs), statt wegzufallen."""
    ich, uid = _konto(client, "light@lang.example.com")
    db = SessionLocal()
    db.get(models.User, uid).foil_sensitivity = "light"
    s = models.Session(session_uuid=str(uuid.uuid4()), started_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
                       user_id=uid, is_pumpfoil=True, sport_class="pumpfoil", status="analyzed")
    db.add(s); db.flush()
    normal = [{"i_start": 0, "i_end": 1, "duration_s": 30, "t_start_ms": 1000, "t_end_ms": 31000},
              {"i_start": 2, "i_end": 3, "duration_s": 40, "t_start_ms": 40000, "t_end_ms": 80000}]
    light = [{"i_start": 0, "i_end": 3, "duration_s": 79, "t_start_ms": 1000, "t_end_ms": 80000}]   # ein langer Lauf
    db.add(models.AnalysisResult(
        session_id=s.id, algo_version="t", detection="model", num_runs=2, segments_json=json.dumps(normal),
        metrics_json=json.dumps({"is_pumpfoil": True, "detection": "model"}),
        sensitivity_json=json.dumps({"light": {"segments": light, "num_runs": 1}}),
        sprint_json=json.dumps({"v": 7, "laeufe": [{"sprint_100m": 4.0}, {"sprint_100m": 4.6, "sprint_60s": 4.2}],
                                "laeufe_fenster": [{"sprint_100m": [2000, 26000]},
                                                   {"sprint_100m": [50000, 72000], "sprint_60s": [41000, 79000]}]})))
    db.commit(); sid = s.id; db.close()
    r = client.get("/api/sessions/longest-runs?nach=m100", headers=ich).json()
    assert [(x["session_id"], x["run_idx"], x["sprint_100m_mps"]) for x in r] == [(sid, 0, 4.6)]   # bester im Zeitraum
    assert client.get("/api/sessions/longest-runs?nach=minute", headers=ich).json()[0]["sprint_60s_mps"] == 4.2


def test_ruhig_gleiten_puls_foilwechsel_setup_aehnlich(client, monkeypatch):
    """Jan 02.12.2026 abends: die uebrigen Auswahlen — ruhigstes Pumpen (bei mindestens mittlerem Tempo), laengste
    Gleitphase, niedrigster Puls (Laeufe ab 60 s), aktuelles gegen vorheriges Foil; gleiches Setup (Stab) und aehnliche
    Foils (+-10 % Flaeche)."""
    import numpy as np
    from datetime import timedelta
    from app.api import mcp
    ich, uid = _konto(client, "rest@lang.example.com")
    db = SessionLocal()
    f1 = models.Foil(brand="Testmarke", model="Alt", size="900", span_cm=80, area_cm2=900)
    f2 = models.Foil(brand="Testmarke", model="Neu", size="950", span_cm=80, area_cm2=950)      # +5,6 % -> aehnlich
    f3 = models.Foil(brand="Testmarke", model="Gross", size="1400", span_cm=90, area_cm2=1400)
    st = models.Stab(brand="Teststab", model="S", size="200")
    db.add_all([f1, f2, f3, st]); db.commit()
    ids = (f1.id, f2.id, f3.id, st.id); db.close()
    f1, f2, f3, stab = ids

    def sess(tag, laeufe, foil, stab_id=None):
        db = SessionLocal()
        s = models.Session(session_uuid=str(uuid.uuid4()), started_at=datetime(2026, 9, tag, tzinfo=timezone.utc),
                           user_id=uid, is_pumpfoil=True, sport_class="pumpfoil", status="analyzed", foil_id=foil, stab_id=stab_id)
        db.add(s); db.flush()
        segs = [{"i_start": 0, "i_end": 1, **x} for x in laeufe]
        db.add(models.AnalysisResult(session_id=s.id, algo_version="t", detection="model", num_runs=len(segs),
                                     segments_json=json.dumps(segs), metrics_json=json.dumps({"is_pumpfoil": True, "detection": "model"})))
        db.commit(); i = s.id; db.close()
        return i
    a = sess(1, [{"duration_s": 90, "avg_speed_mps": 4.0, "avg_pump_hz": 1.5, "longest_glide_s": 3.0, "t_start_ms": 0, "t_end_ms": 90000},
                 {"duration_s": 30, "avg_speed_mps": 3.0, "avg_pump_hz": 1.0, "longest_glide_s": 6.0, "t_start_ms": 100000, "t_end_ms": 130000}], f1)
    b = sess(5, [{"duration_s": 70, "avg_speed_mps": 4.5, "avg_pump_hz": 1.3, "longest_glide_s": 2.0, "t_start_ms": 0, "t_end_ms": 70000}], f2, stab)
    c = sess(3, [{"duration_s": 200, "avg_speed_mps": 4.2, "avg_pump_hz": 1.8, "t_start_ms": 0, "t_end_ms": 200000}], f3)

    def ids_(q):
        r = client.get(f"/api/sessions/longest-runs?n=5&{q}", headers=ich)
        assert r.status_code == 200, r.text
        return [(x["session_id"], x["run_idx"]) for x in r.json()]
    # ruhig: nur Laeufe ab dem mittleren Tempo (Median 4,2 m/s) — der langsame (3,0 m/s, 1,0 Hz) und a0 (4,0) zaehlen nicht
    assert ids_("nach=ruhig") == [(b, 0), (c, 0)]
    assert ids_("nach=gleiten") == [(a, 1), (a, 0), (b, 0)]
    # aktuelles Foil = das der neuesten Session (b, f2), vorheriges = zuletzt gefahrenes anderes (c am 3., f3)
    r = client.get("/api/sessions/longest-runs?n=5&nach=foilwechsel", headers=ich).json()
    assert [(x["session_id"], x["gruppe"], x["foil"]) for x in r] == [(b, "aktuell", "Testmarke Neu 950"), (c, "vorher", "Testmarke Gross 1400")]
    assert ids_(f"foil_id={f2}&stab_id={stab}") == [(b, 0)]
    assert ids_(f"foil_id={f1}&aehnlich=true") == [(a, 0), (b, 0), (a, 1)]           # f2 aehnlich, f3 nicht
    # Puls: Reihe ersetzt — a Lauf 0 (90 s) 150, b (70 s) 130, c (200 s) 160; der 30-s-Lauf ist zu kurz
    werte = {a: 150.0, b: 130.0, c: 160.0}
    monkeypatch.setattr(mcp, "_puls_reihe", lambda s: (np.arange(0, 300000, 1000.0), np.full(300, werte[s.id])))
    r = client.get("/api/sessions/longest-runs?n=5&nach=puls", headers=ich).json()
    assert [(x["session_id"], x["avg_hr"]) for x in r] == [(b, 130), (a, 150), (c, 160)]


def test_gleiches_foil_gegen_andere(client):
    """Jan 02.12.2026 (Nummer 10): mit gewaehltem Foil auch die Laeufe anderer — Name statt Ort/Uhrzeit, versteckte,
    gelöschte und blockierte nie; ohne Foil oder bei puls nur die eigenen."""
    ich, uid = _konto(client, "ich@andere.example.com")
    _, fremd = _konto(client, "fremd@andere.example.com")
    _, versteckt = _konto(client, "versteckt@andere.example.com")
    _, blockiert = _konto(client, "blockiert@andere.example.com")
    db = SessionLocal()
    f = models.Foil(brand="Testmarke", model="Gemeinsam", size="1100", span_cm=80, area_cm2=1100)
    db.add(f); db.flush(); fid = f.id
    db.get(models.User, fremd).display_name = "Fremder Testfahrer"
    db.get(models.User, versteckt).hidden = True
    db.add(models.UserBlock(blocker_id=blockiert, blocked_id=uid))
    db.commit(); db.close()
    eigen = _session_voll(uid, [{"duration_s": 100}], foil_id=fid)
    andere = _session_voll(fremd, [{"duration_s": 300}], foil_id=fid)
    _session_voll(versteckt, [{"duration_s": 400}], foil_id=fid)
    _session_voll(blockiert, [{"duration_s": 500}], foil_id=fid)
    _session_voll(fremd, [{"duration_s": 900}])                       # anderes Foil (keins)
    r = client.get(f"/api/sessions/longest-runs?foil_id={fid}&andere=true", headers=ich).json()
    assert [(x["session_id"], x.get("fahrer")) for x in r] == [(andere, "Fremder Testfahrer"), (eigen, None)]
    assert r[0]["spot"] is None and r[0]["started_at"].endswith("12:00:00+00:00")     # keine Uhrzeit, kein Ort
    assert [x["session_id"] for x in client.get("/api/sessions/longest-runs?andere=true", headers=ich).json()] == [eigen]
    assert [x["session_id"] for x in client.get(f"/api/sessions/longest-runs?foil_id={fid}&andere=true&nach=puls", headers=ich).json()] == []
    # aufraeumen: ein Foil mit mehreren Fahrern erschiene sonst in den Community-Foil-Statistiken anderer Tests
    db = SessionLocal()
    db.query(models.Session).filter(models.Session.foil_id == fid).update({"deleted": True})
    db.commit(); db.close()
