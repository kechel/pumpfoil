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
    assert foils == [{"foil_id": fid, "label": "Testmarke Probe 1000", "sessions": 1}, {"foil_id": 0, "label": None, "sessions": 1}]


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
