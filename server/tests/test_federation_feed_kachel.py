"""Partner-Sessions in der Tages-Kachel des Feeds wie lokale (02.12.2026, Jan: „fehlt die anzeige einfach noch fuer
nodefremde sessions in den kacheln?"): Foil + Ausruestung aus Stufe 1, Kombi-Spur der Tages-Gruppe aus Stufe 2."""
import json
from datetime import datetime, timezone

from fed_hilfe import fed  # noqa: F401  (Fixture)


def _fremd(db, p, uuid, stunde, details=None, **extra):
    from app.federation.modelle import FedFremdSession
    d = {"num_runs": 2, "foiling_distance_m": 800, "ort": "Kachelsee", "start": f"2026-11-20T{stunde:02d}:00:00+00:00",
         **extra}
    db.add(FedFremdSession(partner_id=p.id, session_uuid=uuid, remote_user_id="kachel-1", sport="pumpfoil",
                           started_at=datetime(2026, 11, 20, stunde, tzinfo=timezone.utc), daten_json=json.dumps(d),
                           details_json=json.dumps(details) if details else None))


def test_foil_ausruestung_und_gruppen_spur(fed):  # noqa: F811
    from app.federation.bestenlisten import feed_gruppen_dazu
    db, p = fed["db"], fed["partner"]
    spur = {"lauf_spuren": [[[9.10, 47.60], [9.11, 47.61]], [[9.12, 47.60], [9.12, 47.62]]]}
    _fremd(db, p, "kachel-a", 9, details=spur,
           foil={"marke": "Testmarke", "modell": "Flug", "groesse": "1200", "flaeche_cm2": 1200, "spannweite_cm": 100},
           ausruestung={"stab": "Stabmarke S 300", "mast_cm": 75, "board": "Kurzbrett"})
    _fremd(db, p, "kachel-b", 11, details=spur)
    _fremd(db, p, "kachel-c", 13)                  # nur Stufe 1: keine Spur, stoert die Gruppe nicht
    db.commit()
    g = next(x for x in feed_gruppen_dazu(db, [], "all", False, None, None, None, False)
             if any(s["link"].endswith("kachel-a") for s in x["sessions"]))
    assert g["count"] == 3
    assert len(g["track_previews"]) == 1 and json.loads(g["track_previews"][0])["lines"]
    a = next(s for s in g["sessions"] if s["link"].endswith("kachel-a"))
    assert a["foil"] == {"brand": "Testmarke", "model": "Flug", "size": "1200", "area_cm2": 1200, "span_cm": 100}
    assert a["setup"] == {"stab": {"brand": "Stabmarke S 300", "model": "", "size": ""}, "mast_len_cm": 75,
                          "board": {"name": "Kurzbrett"}}
    assert a["track_preview"]
    c = next(s for s in g["sessions"] if s["link"].endswith("kachel-c"))
    assert c["foil"] is None and c["setup"] is None and c["track_preview"] is None
