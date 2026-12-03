"""Garmin-Accel-Achse: Aufnahmen ohne meta zeit_v (ab 1.0.71) werden fuer die Analyse um −1450 ms verschoben (timebase.py), alles andere nie."""
import json
from types import SimpleNamespace

from app.analysis import timebase as T


def _s(ver, uuid="abc", device_id=1, model=None):
    return SimpleNamespace(session_uuid=uuid, app_version=ver, device_id=device_id, device_model=model)


def _mit_geraet(monkeypatch, platform="garmin", part="006-B4376-00"):
    import sqlalchemy.orm as orm
    dev = SimpleNamespace(platform=platform, part_number=part)
    monkeypatch.setattr(orm, "object_session", lambda s: SimpleNamespace(get=lambda m, i: dev))


def test_versatz_nur_fuer_garmin_bestand(monkeypatch, tmp_path):
    from app import storage
    monkeypatch.setattr(storage, "session_dir", lambda u: tmp_path / u)
    _mit_geraet(monkeypatch)
    assert T.garmin_achse_versatz_ms(_s("1.0.71")) == -1450
    assert T.garmin_achse_versatz_ms(_s("1.0.105")) == -1450
    assert T.garmin_achse_versatz_ms(_s("1.0.106")) == 0          # Uhr-Fix (ohne meta: nach Version)
    assert T.garmin_achse_versatz_ms(_s("1.0.70")) == 0           # vor t0-Sidecars
    assert T.garmin_achse_versatz_ms(_s(None)) == 0
    assert T.garmin_achse_versatz_ms(_s("1.0.90", uuid="garmin-1")) == 0   # FIT-Import
    assert T.garmin_achse_versatz_ms(_s("1.0.90", uuid="merge-1")) == 0
    # meta zeit_v (Uhr-Fix) hat Vorrang
    (tmp_path / "neu").mkdir()
    (tmp_path / "neu" / "meta.json").write_text(json.dumps({"zeit_v": 2}))
    assert T.garmin_achse_versatz_ms(_s("1.0.90", uuid="neu")) == 0
    assert T.garmin_achse_versatz_ms(_s("1.0.107", uuid="neu")) == 0
    # vor dem Update aufgenommen, danach hochgeladen: neue app_version, meta ohne zeit_v -> alte Achse
    (tmp_path / "alt").mkdir()
    (tmp_path / "alt" / "meta.json").write_text(json.dumps({"accel_hz": 25}))
    assert T.garmin_achse_versatz_ms(_s("1.0.106", uuid="alt")) == -1450
    assert T.garmin_achse_versatz_ms(_s("1.0.70", uuid="alt")) == 0      # vor t0-Sidecars bleibt ohne


def test_kein_versatz_fr55_und_andere_plattformen(monkeypatch, tmp_path):
    from app import storage
    monkeypatch.setattr(storage, "session_dir", lambda u: tmp_path / u)
    _mit_geraet(monkeypatch, part="006-B3869-00")
    assert T.garmin_achse_versatz_ms(_s("1.0.90")) == 0
    _mit_geraet(monkeypatch, platform="wear")
    assert T.garmin_achse_versatz_ms(_s("1.0.90")) == 0


def test_t0_t1_verschoben(monkeypatch, tmp_path):
    from app import storage
    monkeypatch.setattr(storage, "session_dir", lambda u: tmp_path / u)
    monkeypatch.setattr(storage, "load_accel_t0", lambda u: {0: 2000, 1: 62000})
    monkeypatch.setattr(storage, "load_accel_t1", lambda u: {})
    _mit_geraet(monkeypatch)
    s = _s("1.0.90")
    assert T.accel_t0(s) == {0: 550, 1: 60550}
    assert T.accel_t1(s) == {}
    _mit_geraet(monkeypatch, platform="apple")
    assert T.accel_t0(_s("1.0.90")) == {0: 2000, 1: 62000}


def test_v3_ersatz_session_bekommt_versatz(monkeypatch, tmp_path):
    """v3 rechnet auf `merkmale.ganze_aufnahme` (ohne App-Version/Geraet): der Versatz muss von aussen kommen."""
    from app import storage
    from app.analysis.v3 import merkmale as M
    monkeypatch.setattr(storage, "load_accel_t0", lambda u: {0: 2000})
    monkeypatch.setattr(storage, "load_accel_t1", lambda u: {})
    ganz = M.ganze_aufnahme({"uuid": "x", "accel_hz": 25})
    assert T.accel_t0(ganz) == {0: 2000}           # ohne Durchreichen: unkorrigiert
    ganz._garmin_achse_ms = -1450
    assert T.accel_t0(ganz) == {0: 550}
    import inspect
    from app.analysis.v3 import nachbearbeitung as N
    assert "ganz._garmin_achse_ms = garmin_achse_versatz_ms(session)" in inspect.getsource(N)
