"""/api/fed/session-ansicht/<uuid>: Partner-Session in der Form der lokalen Detailseite (02.12.2026, Jan: „KEINE eigene
Seite" — /federation/session/<uuid> rendert SessionDetail, session_ansicht.py uebersetzt die Daten)."""
import json

from fed_hilfe import _konto, fed  # noqa: F401  (Fixture)


def _zeile(db, p, uuid, k, det=None):
    from app.federation.modelle import FedFremdSession
    db.add(FedFremdSession(partner_id=p.id, session_uuid=uuid, remote_user_id="9", sport="pumpfoil",
                           daten_json=json.dumps(k), details_json=json.dumps(det) if det else None, stufe=2 if det else 1))
    db.commit()


def test_stufe2_als_sessionsummary(client, fed):  # noqa: F811
    db, p = fed["db"], fed["partner"]
    _, h = _konto(client, "ansicht@example.org", "Ansicht")
    k = {"start": "2026-11-10T09:00:00+00:00", "sport": "pumpfoil", "num_runs": 2, "foiling_distance_m": 160,
         "foiling_time_s": 50, "max_speed_mps": 5, "pump_count": 65, "caption": "Testtitel", "ort": "Testsee",
         "like_count": 3, "comment_count": 1,
         "foil": {"marke": "X", "modell": "Y", "groesse": "1000", "flaeche_cm2": 1000, "spannweite_cm": 90},
         "ausruestung": {"stab": "S 300", "mast_cm": 75, "board": "Brett"}}
    det = {"dauer_s": 600, "geraet": "Uhr", "kadenz_hz": 1.3, "fotos": [], "ort_verborgen": False,
           "laeufe": [{"start_s": 10, "dauer_s": 30, "strecke_m": 100, "max_mps": 5, "avg_mps": 3.3, "pumps": 40,
                       "max_3s": 4.6, "min_3s": 2.1, "longest_glide_s": 3.5},
                      {"start_s": 90, "dauer_s": 20, "strecke_m": 60, "max_mps": 4, "avg_mps": 3, "pumps": 25}],
           "lauf_tempo": [
               {"p": [[8.0, 49.0, 3.0], [8.001, 49.0, 4.0], [8.002, 49.0, 5.0]], "pump": [1.2, 1.3, 1.4],
                "hr": [140, 150, 160], "pumps": [[8.001, 49.0]],
                "sprints": {"sprint_100m": {"wert": 4.5, "pkt": [[8.001, 49.0], [8.002, 49.0]]}}},
               {"p": [[8.0, 49.001, 3.0], [8.001, 49.001, 4.0]], "pumps": []}]}
    _zeile(db, p, "ans-1", k, det)
    r = client.get("/api/fed/session-ansicht/ans-1", headers=h)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["id"] == 0 and s["owned"] is False and s["fed_uuid"] == "ans-1" and s["caption"] == "Testtitel"
    assert s["foil"]["brand"] == "X" and s["setup"]["mast_len_cm"] == 75 and s["setup"]["board"]["name"] == "Brett"
    assert s["ended_at"].startswith("2026-11-10T09:10") and s["duration_ms"] == 600000
    a = s["analysis"]
    segs = a["segments"]
    assert [(x["i_start"], x["i_end"]) for x in segs] == [(0, 2), (3, 4)]
    assert segs[0]["pump_idx"] == [1] and segs[0]["max_3s"] == 4.6 and segs[0]["min_3s"] == 2.1
    assert segs[1]["max_3s"] == 4 and "min_3s" not in segs[1]          # ohne Werte der Heimat: roher Hoechstwert
    assert (segs[0]["t_start_ms"], segs[0]["t_end_ms"]) == (10000, 40000)
    props = a["track_geojson"]["properties"]
    assert props["speeds_mps"] == [3.0, 4.0, 5.0, 3.0, 4.0] and props["hr"][:3] == [140, 150, 160]
    assert props["pump_hz"][3:] == [None, None]
    assert a["sprints"]["best"] == {"sprint_100m": 4.5} and a["sprints"]["fenster"]["sprint_100m"] == [25000, 40000]
    assert a["metrics"]["avg_hr_foil"] == 150 and a["metrics"]["max_hr"] == 160 and a["metrics"]["avg_pump_hz"] == 1.3
    assert "heimat" not in s                                           # nur fuer Admins


def test_stufe1_ohne_karte(client, fed):  # noqa: F811
    db, p = fed["db"], fed["partner"]
    _, h = _konto(client, "ansicht1@example.org", "Ansicht1")
    _zeile(db, p, "ans-2", {"start": "2026-11-10T09:00:00+00:00", "sport": "pumpfoil", "num_runs": 3,
                            "foiling_distance_m": 300})
    r = client.get("/api/fed/session-ansicht/ans-2", headers=h)
    assert r.status_code == 200, r.text
    a = r.json()["analysis"]
    assert a["segments"] == [] and a["track_geojson"] is None and a["num_runs"] == 3 and a["foiling_distance_m"] == 300
