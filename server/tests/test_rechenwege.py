"""Rechenweg je Sportart (analysis/rechenwege): Fassung 001 = analysis/ selbst, neue Fassungen nur fuer eingetragene
Sportarten und ab ihrem Datum; jede Sportart der Liste hat einen Rechenweg."""
import importlib
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from app.analysis import rechenwege as R


def test_jede_sportart_hat_einen_rechenweg():
    ordner = Path(R.__file__).parent
    dateien = {p.stem for p in ordner.glob("*.py") if p.stem != "__init__"}
    assert R.sportarten() <= dateien, sorted(R.sportarten() - dateien)
    assert dateien <= R.sportarten(), sorted(dateien - R.sportarten())   # keine verwaisten Rechenwege
    for s in R.sportarten():
        assert isinstance(R.bausteine(s), dict)


def test_rechenweg_wahl():
    assert R.fuer(None) == "pumpfoil"
    assert R.fuer("snowboard_alpin") == "snowboard_alpin"
    assert R.fuer("wake") == R.UNBEKANNT == "other"          # Altwert ohne Listeneintrag


def _ohne_bausteine(n=1):
    """Sportarten, deren Rechenweg (noch) nichts ersetzt — ein Klon darf eigene Bausteine eingetragen haben."""
    frei = [s for s in sorted(R.sportarten()) if not R.bausteine(s)]
    assert len(frei) >= n
    return frei[:n]


def test_ohne_rechenweg_und_fassung_001_dieselben_module():
    from app.analysis import schwung, detect_v2
    from app.analysis.v3 import nachbearbeitung
    assert R.modul("schwung") is schwung
    (frei,) = _ohne_bausteine(1)
    with R.aktiv(SimpleNamespace(sport_class=frei, started_at=datetime.now(timezone.utc))):
        assert R.modul("schwung") is schwung
        assert R.modul("detect_v2") is detect_v2
        assert R.modul("v3.nachbearbeitung") is nachbearbeitung


def test_neue_fassung_nur_fuer_eingetragene_sportart_und_ab_datum(monkeypatch):
    fake = types.ModuleType("app.analysis.bausteine.schwung_002")
    monkeypatch.setitem(sys.modules, "app.analysis.bausteine.schwung_002", fake)
    eins, zwei = _ohne_bausteine(2)
    snow = importlib.import_module(f"app.analysis.rechenwege.{eins}")
    monkeypatch.setattr(snow, "BAUSTEINE", {"schwung": [("schwung_002", "2027-01-10T08:00:00Z")]})
    R.bausteine.cache_clear()
    try:
        from app.analysis import schwung
        neu = datetime(2027, 2, 1, tzinfo=timezone.utc)
        alt = datetime(2026, 12, 1, tzinfo=timezone.utc)
        with R.aktiv(SimpleNamespace(sport_class=eins, started_at=neu)):
            assert R.modul("schwung") is fake
        with R.aktiv(SimpleNamespace(sport_class=eins, started_at=alt)):
            assert R.modul("schwung") is schwung
        with R.aktiv(SimpleNamespace(sport_class=eins, started_at=None)):
            assert R.modul("schwung") is schwung                    # ohne Start nie neu
        with R.aktiv(SimpleNamespace(sport_class=zwei, started_at=neu)):
            assert R.modul("schwung") is schwung                    # andere Sportart unberuehrt
        assert R.modul("schwung") is schwung                        # Block verlassen -> 001
    finally:
        R.bausteine.cache_clear()


def test_beschreibungen_vorhanden():
    """Jeder Rechenweg beschreibt sich (de/en); jede Bausteindatei hat BESCHREIBUNG und AENDERUNGEN (Changelog)."""
    for s in R.sportarten():
        m = importlib.import_module(f"app.analysis.rechenwege.{s}")
        assert m.BESCHREIBUNG.get("de") and m.BESCHREIBUNG.get("en"), s
    ordner = Path(R.__file__).parents[1] / "bausteine"
    for p in ordner.glob("*.py"):
        if p.name == "__init__.py":
            continue
        m = importlib.import_module(f"app.analysis.bausteine.{p.stem}")
        for feld in ("BESCHREIBUNG", "AENDERUNGEN"):
            assert getattr(m, feld, {}).get("de") and getattr(m, feld, {}).get("en"), f"{p.name}: {feld} fehlt"
    from app.analysis.bausteine import MODULE_001
    import re
    quelle = (Path(R.__file__).parents[1] / "__init__.py").read_text()
    for name in set(re.findall(r'modul\("([a-z_0-9.]+)"\)', quelle)) - {"kern"}:
        assert name in MODULE_001, f"MODULE_001 ohne Beschreibung fuer {name}"


def test_downwind_laufstart_002_kurze_laeufe_sind_versuche(monkeypatch):
    """Downwind (12.12.2026): Laeufe unter 100 m fallen aus den Laeufen (bleiben als Fehlstart in den Metriken)."""
    from app.analysis.bausteine import laufstart_002 as L2
    monkeypatch.setattr(L2, "_verlaengern_001", lambda res, s: res)
    res = {"segments": [{"distance_m": 80.0, "duration_s": 12.0, "t_start_ms": 0},
                        {"distance_m": 4000.0, "duration_s": 600.0, "t_start_ms": 60_000},
                        {"distance_m": 99.9, "duration_s": 15.0, "t_start_ms": 900_000}],
           "foiling_time_s": 627.0, "foiling_distance_m": 4179.9, "metrics": {"num_segments": 3}}
    out = L2.verlaengern(res, None)
    assert [g["distance_m"] for g in out["segments"]] == [4000.0]
    assert out["foiling_time_s"] == 600.0 and out["foiling_distance_m"] == 4000.0
    assert out["metrics"]["num_segments"] == 1 and len(out["metrics"]["fehlstarts_kurz"]) == 2
    assert R.datei_fuer("surf_downwind", "laufstart", None) == "laufstart_002"
    assert R.datei_fuer("pumpfoil", "laufstart", None) is None
