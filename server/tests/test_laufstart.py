"""Laufstart bis zum Losfahren zurueckziehen (app/analysis/laufstart.py, 28.11.2026)."""
import numpy as np

from app.analysis.laufstart import neuer_start


def _reihe(kmh):
    t = np.arange(len(kmh), dtype=float) * 1000.0
    v = np.array(kmh, float) / 3.6
    return t, v, v.copy(), v * 1.0   # vs, v, step (1 s je Schritt -> Schritt in m = Tempo in m/s)


def test_anlauf_vom_steg_wird_mitgenommen():
    # 5 s Stand, 4 s Anlauf 5-9 km/h, Lauf ab 12 km/h (erkannt bei t=9 s)
    t, vs, v, step = _reihe([0, 0, 0, 0, 0, 5, 6, 8, 9, 12, 13, 14, 14])
    assert neuer_start(t, vs, v, step, 9000.0, -1.0) == 4000.0     # der Stillstand-Punkt davor


def test_start_aus_der_bewegung_bleibt():
    # nie unter 3,5 km/h in den 10 s davor -> kein Stillstand -> unveraendert
    t, vs, v, step = _reihe([5] * 15 + [12, 13])
    assert neuer_start(t, vs, v, step, 15000.0, -1.0) is None


def test_vorlauf_und_luecke_stoppen():
    t, vs, v, step = _reihe([0, 0, 5, 6, 8, 12, 13])
    assert neuer_start(t, vs, v, step, 5000.0, 3000.0) is None     # Vorlauf endet bei 3 s
    t2 = t.copy(); t2[3:] += 5000.0                                 # GPS-Luecke 6 s
    assert neuer_start(t2, vs, v, step, t2[5], -1.0) is None


def test_gps_sprung_wird_nicht_mitgenommen():
    t, vs, v, step = _reihe([0, 0, 5, 6, 8, 12, 13])
    step = step.copy(); step[3] = 40.0                               # 40 m in 1 s bei 6 km/h
    assert neuer_start(t, vs, v, step, 5000.0, -1.0) is None



def test_session_variante_importiert(monkeypatch):
    """Die Session-Variante importiert lazy; ein falscher relativer Import fiel am 28.11. nur still auf „unveraendert"
    (verlaengern faengt jeden Fehler). Hier die innere Funktion direkt, damit ein ImportError auffaellt."""
    from types import SimpleNamespace
    from app import storage
    import app.analysis.laufstart as L
    monkeypatch.setattr(storage, "load_gps", lambda uuid: [])
    res = {"segments": [{"t_start_session_ms": 1000, "t_end_session_ms": 5000, "t_start_ms": 1000, "t_end_ms": 5000}]}
    s = SimpleNamespace(session_uuid="x", gps_hz=1, trim_start_ms=None, id=0)
    assert L._verlaengern(res, s, res["segments"]) is res
