"""Beschleunigung: Rate wenn der Sensor laeuft + Anteil der Foil-Zeit mit Daten (app/accel_abdeckung.py, 06.12.2026)."""
from app import accel_abdeckung, storage


def _bloecke(tmp_path, monkeypatch, bloecke):
    monkeypatch.setattr(storage, "session_dir", lambda u: tmp_path / u)
    d = tmp_path / "u1" / "accel"
    d.mkdir(parents=True)
    for i, (t0, n) in enumerate(bloecke):
        (d / f"{i}.bin").write_bytes(b"\0" * (6 * n))
        (d / f"{i}.t0").write_text(str(t0))


def test_pausen_senken_den_anteil_nicht_die_rate(tmp_path, monkeypatch):
    # 25 Hz, alle 10 s ein Block mit 250 Werten; nach Block 5 eine Pause von 100 s
    bl, t = [], 0
    for i in range(12):
        bl.append((t, 250))
        t += 10_000 if i != 5 else 110_000
    _bloecke(tmp_path, monkeypatch, bl)
    r = accel_abdeckung.berechnen("u1", None)
    assert abs(r["hz"] - 25.0) < 0.5
    # 120 s Daten in 220 s Aufnahme (letzter Block zaehlt bis zu seinem Ende)
    assert abs(r["anteil"] - 120 / 220) < 0.01
    # Lauf nur im lueckenlosen Anfang -> volle Abdeckung
    assert accel_abdeckung.berechnen("u1", [(0, 50_000)])["anteil"] == 1.0
    # Lauf genau in der Pause -> kaum Abdeckung
    assert accel_abdeckung.berechnen("u1", [(70_000, 150_000)])["anteil"] < 0.05


def test_ohne_startzeiten_nichts(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "session_dir", lambda u: tmp_path / u)
    assert accel_abdeckung.berechnen("u2", None) is None
