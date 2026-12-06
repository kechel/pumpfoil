"""Wasserflaechen-Cache: zwei gleichzeitige Auswertungen am selben Ort duerfen nicht scheitern.

25.11.2026: drei Aufnahmen vom selben, noch nicht gecachten Ort kamen innerhalb von 18 s an und wurden
gleichzeitig ausgewertet. Jede fand keinen Cache-Eintrag, fragte Overpass (~20 s), die erste schrieb, die
anderen scheiterten mit UniqueViolation auf ix_water_polygons_grid_key und blieben auf `complete` haengen.
Hier wird der Verlierer nachgestellt: waehrend des (abgeklemmten) Overpass-Abrufs schreibt eine zweite
DB-Sitzung denselben Rasterschluessel.
"""
from app import models
from app.analysis import _water_nachholen
from app.db import SessionLocal

RINGE = [[[8.0, 47.0], [8.001, 47.0], [8.001, 47.001], [8.0, 47.0]]]


def test_verlierer_des_wettlaufs_scheitert_nicht(client, monkeypatch):
    gps = [[i * 1000, 47.1234, 8.5678, 0.0] for i in range(30)]
    key = "47.123,8.568"

    def zweiter_schreibt_zuerst(lat, lon):
        andere = SessionLocal()
        try:
            andere.add(models.WaterPolygon(grid_key=key, rings_json="[]"))
            andere.commit()
        finally:
            andere.close()
        return RINGE

    # der Knoten holt die Uferlinie asynchron (_water_nachholen im Wasser-Arbeiter, Lauf 10); der
    # Wettlauf passiert dort beim Speichern. Gleicher Fall wie oeffentlich: ein anderer Prozess schreibt zuerst.
    monkeypatch.setattr("app.places.lookup_water_rings", zweiter_schreibt_zuerst)
    db = SessionLocal()
    try:
        db.query(models.WaterPolygon).filter_by(grid_key=key).delete()
        db.commit()
        _water_nachholen(key, 47.1234, 8.5678)          # kein IntegrityError
        db.expire_all()
        row = db.query(models.WaterPolygon).filter_by(grid_key=key).one()
        assert row.rings_json and len(gps) == 30
    finally:
        db.query(models.WaterPolygon).filter_by(grid_key=key).delete()
        db.commit()
        db.close()
