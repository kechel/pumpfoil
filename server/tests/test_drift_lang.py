"""Lange Schwanzstuecke am Laufende: nur mit Drift-Signatur kappen (gps._repair_deadreckoning, Meldung 29.11.2026)."""
import numpy as np

from app.analysis import gps as G


def _lauf(tail_s: int, luecke: bool = False):
    """Lauf: 120 s seewaerts (Osten) und zurueck, dann `tail_s` s gerade und gleichmaessig weiter Richtung Land."""
    t, x = [], []
    for i in range(60):
        t.append(i); x.append(i * 4.0)               # raus
    for i in range(60):
        t.append(60 + i); x.append(240 - i * 4.0)    # zurueck
    for i in range(1, tail_s + 1):
        t.append(119 + i); x.append(x[119] - i * 4.0)   # ueber den Start hinaus an Land
    if luecke:   # 8 s ohne Fix mitten im Schwanz
        k = 120 + tail_s // 2
        del t[k:k + 8]; del x[k:k + 8]
    t_ms = np.array(t, dtype=float) * 1000.0
    lon = np.array(x) / (111320.0 * np.cos(np.radians(51.0)))
    lat = np.full(lon.size, 51.0) + np.arange(lon.size) * 1e-9
    v = np.full(lon.size, 4.0)
    step = np.r_[0.0, np.hypot(np.diff(x), 0)]
    speeds = {"1": v, "3": v, "5": v}
    seg = G._seg_fields(0, lon.size - 1, t_ms, step, speeds)
    return [seg], lat, lon, t_ms, step, speeds


def test_kurzer_schwanz_wird_gekappt():
    segs, lat, lon, t, step, sp = _lauf(8)
    out = G._repair_deadreckoning(segs, lat, lon, t, step, sp, 1)
    assert out[0].get("drift_cut_s")


def test_langer_gleichmaessiger_schwanz_bleibt():
    segs, lat, lon, t, step, sp = _lauf(36)
    i_end = segs[0]["i_end"]
    out = G._repair_deadreckoning(segs, lat, lon, t, step, sp, 1)
    assert not out[0].get("drift_cut_s")
    assert out[0]["i_end"] == i_end


def test_langer_schwanz_mit_luecke_wird_gekappt():
    segs, lat, lon, t, step, sp = _lauf(36, luecke=True)
    out = G._repair_deadreckoning(segs, lat, lon, t, step, sp, 1)
    assert out[0].get("drift_cut_s")
