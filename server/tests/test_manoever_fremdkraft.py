"""Hoehe laufen / Wenden ohne Autofahrt und ohne Lauf (m12, Nutzermeldung 20.12.2026: 50 s Autofahrt im Trim ergaben
„beste VMG 73 km/h", weil die Session keinen Lauf und damit keine Obergrenze hatte)."""
import json
import math
from datetime import datetime, timezone
from types import SimpleNamespace

from app.api import sessions as S


def _spur(n_s: int, kmh: float, kurs_grad: float = 0.0):
    """Gerade Spur, 1 Hz: [t_ms, lat, lon, doppler_mps]."""
    lat0, lon0, out = 47.74, 13.39, []
    v = kmh / 3.6
    for i in range(n_s):
        d = v * i
        lat = lat0 + d * math.cos(math.radians(kurs_grad)) / 111_320
        lon = lon0 + d * math.sin(math.radians(kurs_grad)) / (111_320 * math.cos(math.radians(lat0)))
        out.append([i * 1000, lat, lon, v])
    return out


def _sitzung(keep=None):
    return SimpleNamespace(id=1, session_uuid="x", place_lat=47.74, place_lon=13.39, trim_start_ms=None, trim_end_ms=None,
                           started_at=datetime(2026, 12, 20, 12, tzinfo=timezone.utc), ended_at=datetime(2026, 12, 20, 13, tzinfo=timezone.utc),
                           fremdkraft_keep=json.dumps(keep) if keep else None)


def _ergebnis(segs, fremd):
    return SimpleNamespace(segments_json=json.dumps(segs), max_speed_mps=0 if not segs else 8.0,
                           metrics_json=json.dumps({"fremdkraft_laeufe": fremd}))


def _vorbereiten(monkeypatch, gps):
    import app.manoever as M
    import app.sessionwind as W
    monkeypatch.setattr(S.storage, "load_gps", lambda uuid: gps)
    monkeypatch.setattr(W, "session_wind", lambda *a, **k: {"stunden": []})
    monkeypatch.setattr(M, "wind_funktion", lambda w: [(0.0, 0.0)])   # Wind aus Nord, gerade Spur faehrt nach Nord
    monkeypatch.setattr(S, "_manoever_je_fahrt", lambda *a, **k: [])


def test_ohne_lauf_keine_hoehe(monkeypatch):
    _vorbereiten(monkeypatch, _spur(200, 60.0))
    erg = S._manoever_berechnen(None, _sitzung(), _ergebnis([], []))
    assert erg["hoehe"] is None


def test_autofahrt_fenster_raus(monkeypatch):
    gps = _spur(200, 25.0)          # unter der Obergrenze aus max_speed_mps (8 m/s -> 37,6 km/h)
    _vorbereiten(monkeypatch, gps)
    seg = [{"t_start_session_ms": 0, "t_end_session_ms": 5000}]
    erg = S._manoever_berechnen(None, _sitzung(), _ergebnis(seg, [{"t_start_ms": 0, "t_end_ms": 199_000, "quelle": "fahrt"}]))
    assert erg["hoehe"] is None                       # nur Autofahrt -> nichts uebrig
    # zurueckgeholt (fremdkraft_keep) -> zaehlt wieder
    erg = S._manoever_berechnen(None, _sitzung(keep=[[0, 199_000]]), _ergebnis(seg, [{"t_start_ms": 0, "t_end_ms": 199_000, "quelle": "fahrt"}]))
    assert erg["hoehe"] is not None and erg["hoehe"]["vmg_max_kmh"] > 0


def test_autofahrt_fenster_liste():
    res = _ergebnis([], [{"t_start_ms": 10, "t_end_ms": 20, "quelle": "fahrt"}, {"t_start_ms": 30, "t_end_ms": 40, "quelle": "fahrt"},
                         {"t_start_ms": 50, "t_end_ms": 60, "quelle": "v3"}, {"kaputt": 1}, "kaputt"])
    # nur Autofahrt; Wind-/Puls-Eintraege (quelle != "fahrt") bleiben in der Spur
    assert S._autofahrt_fenster(_sitzung(), res) == [(10.0, 20.0), (30.0, 40.0)]
    assert S._autofahrt_fenster(_sitzung(keep=[[35, 36]]), res) == [(10.0, 20.0)]
