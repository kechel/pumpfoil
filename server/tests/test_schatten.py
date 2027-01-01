"""Nur-Rechnen-Modus (analysis/schatten.py, 02.12.2026): vorrechnen ohne Spuren, spaeter umschalten — Ergebnis wie direkt."""
from __future__ import annotations

from sqlalchemy import inspect as sa_inspect

from test_status_nicht_zurueckdrehen import _session_mit_daten


def _zeilen(sid):
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        s = db.get(models.Session, sid)
        r = db.query(models.AnalysisResult).filter_by(session_id=sid).all()
        sp = lambda o: {a.key: getattr(o, a.key) for a in sa_inspect(o).mapper.column_attrs}  # noqa: E731
        return sp(s), [sp(x) for x in r], db.query(models.AnalysisResult).count()
    finally:
        db.close()


def _ohne(d, *k):
    return {a: b for a, b in d.items() if a not in k}


def test_schatten_hinterlaesst_nichts_und_anwenden_gleich_direkt(client):
    from app import models
    from app.analysis import run_analysis, schatten
    from app.db import SessionLocal
    sid = _session_mit_daten(client, "schatten-1")
    vorher = _zeilen(sid)
    snap = schatten.rechnen(sid)
    assert snap and snap["ergebnis"] and snap["v"] == schatten.SCHNAPPSCHUSS_V
    assert _zeilen(sid) == vorher                              # nichts geschrieben, nichts geaendert
    db = SessionLocal()
    try:
        s = db.get(models.Session, sid)
        assert schatten.aktuell(s, snap)
        schatten.anwenden(db, s, snap)
        via = _zeilen(sid)[1][0]
        # Referenz: dieselbe Session direkt rechnen
        run_analysis(db, db.get(models.Session, sid), final=True)
    finally:
        db.close()
    direkt = _zeilen(sid)[1][0]
    assert _ohne(via, "id", "created_at") == _ohne(direkt, "id", "created_at")
    assert schatten.rechnen(sid) is not None


def test_schatten_veraltet_nach_aenderung(client):
    from datetime import datetime, timedelta, timezone
    from app import models
    from app.analysis import schatten
    from app.db import SessionLocal
    sid = _session_mit_daten(client, "schatten-2")
    snap = schatten.rechnen(sid)
    db = SessionLocal()
    try:
        s = db.get(models.Session, sid)
        s.updated_at = datetime.now(timezone.utc) + timedelta(seconds=5)   # z. B. zugeschnitten
        db.commit()
        assert not schatten.aktuell(s, snap)
    finally:
        db.close()


def test_festgehaltene_auswertung_kein_schatten(client):
    from app import models
    from app.analysis import schatten
    from app.db import SessionLocal
    sid = _session_mit_daten(client, "schatten-3")
    db = SessionLocal()
    try:
        db.get(models.Session, sid).auswertung_fest = True
        db.commit()
    finally:
        db.close()
    assert schatten.rechnen(sid) is None


def test_stichtage_liste_konsistent_und_sprint_weiche():
    from datetime import datetime, timezone
    from app.analysis import sprint, stichtage
    ids = [e["id"] for e in stichtage.EINTRAEGE]
    assert len(ids) == len(set(ids))
    for e in stichtage.EINTRAEGE:
        assert stichtage.ab(e["id"]).tzinfo is not None and e["text"] and e["text_en"]
    assert sprint.STICHTAG_V7 == datetime(2026, 11, 18, 7, 0, tzinfo=timezone.utc)
    assert sprint.version_fuer(None) == 6
    assert sprint.version_fuer(datetime(2026, 11, 18, 6, 59, 59, tzinfo=timezone.utc)) == 6
    assert sprint.version_fuer(datetime(2026, 11, 18, 7, 0)) == 7          # naiv = UTC
    assert stichtage.neue_seit([{"id": "sprint_v7", "ab": "2026-11-18T07:00:00Z"}]) == []
    assert [e["id"] for e in stichtage.neue_seit([])] == ["sprint_v7"]


def test_schatten_holt_keine_uferlinie_nach(client, monkeypatch):
    """31.12.2026: ohne Uferlinie im Cache rechnete der Hintergrund-Arbeiter die Session mit eigener Sitzung neu und schrieb."""
    from app import analysis, models, places
    from app.analysis import schatten
    from app.db import SessionLocal
    sid = _session_mit_daten(client, "schatten-wasser")
    analysis._wasser_arbeiter().submit(lambda: None).result(timeout=20)     # Nachholen vom Anlegen abwarten
    db = SessionLocal()
    try:
        db.query(models.WaterPolygon).delete()
        db.commit()
    finally:
        db.close()
    abrufe, gefragt = [], []
    monkeypatch.setattr(places, "lookup_water_rings",
                        lambda *a, **k: abrufe.append(a) or [[[0.0, 0.0], [0.0, 1.0], [1.0, 1.0]]])
    echt = analysis._water_rings_cached
    monkeypatch.setattr(analysis, "_water_rings_cached", lambda *a, **k: gefragt.append(1) or echt(*a, **k))
    vorher = _zeilen(sid)
    assert schatten.rechnen(sid)
    analysis._wasser_arbeiter().submit(lambda: None).result(timeout=20)
    assert gefragt and not abrufe                                           # gefragt, aber nichts nachgeholt
    assert _zeilen(sid) == vorher
