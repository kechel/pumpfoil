"""Laufstart bis zum Losfahren zurueckziehen (laufstart-1, Jans OK 28.11.2026).

Anlass: ein Nutzer meldete, jeder Pumpfoil-Lauf beginne erst 10-30 m vom Steg. Die Lauferkennung zaehlt ab ~10 km/h
(ENTER_SPEED); der Anlauf vom Steg (Aufspringen, die ersten Pumps bei 4-9 km/h) fehlte. `gps._extend_starts_back`
zieht nur bis ENTER_SPEED zurueck, und v3 schneidet nach dem Modellwert p, der beim Aufspringen noch niedrig ist.

Geeicht an der Beschleunigung (lesende Untersuchung 28.11.2026, 488 Sessions, 377 Fahrer, 5008 Laeufe): Wahrheit =
Ende der letzten Ruhe am Handgelenk vor dem Lauf (normierte Streuung < 0,35 g >= 1,5 s, GPS < 4 km/h). Heute lag der
Start im Median 3,0 s / 8,8 m dahinter, auf allen Plattformen. Diese Regel trifft das Losfahren aus GPS ALLEIN im
Median auf 1,0 s (75 % innerhalb +-1,5 s, heute 9 %), fahrerweise kreuzvalidiert; zu frueh nur 0,2 %.

Regel: vom erkannten Start rueckwaerts, solange das 3-s-Median-Tempo >= VMIN_KMH ist; Abbruch bei einer GPS-Luecke
> LUECKE_S, am Ende des Vorlaufs, an einem aussortierten Bereich, am Zuschnitt oder nach MAX_S. Uebernommen wird nur,
wenn der Rueckweg an einem STILLSTAND (< VMIN_KMH) endet — neuer Start ist dieser Stillstand-Punkt. Endet er anders
(Start aus der Bewegung, Luecke, Vorlauf), bleibt der Lauf wie er ist. Sprung-Schutz: ein Schritt, dessen
Positions-Tempo das Tempo um mehr als SPRUNG_KMH uebersteigt, wird nicht mitgenommen (sonst +80 m in 5 s).

Laeuft NACH v2/v3/Empfindlichkeit auf den fertigen Laeufen (nur Gruppen mit Pump-Erkennung, nicht Wind/Paddeln), damit
v3 die Verlaengerung nicht wieder abschneidet. Das Ende bleibt unveraendert. Jeder Fehler laesst die Laeufe wie sie sind.
"""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)

VERSION = "laufstart-1"
VMIN_KMH = 3.5
MAX_S = 10.0
LUECKE_S = 2.0
SPRUNG_KMH = 25.0


def neuer_start(t: np.ndarray, vs: np.ndarray, v: np.ndarray, step: np.ndarray, start_ms: float, grenze_ms: float) -> float | None:
    """Kern (rein, testbar). t: Session-ms, vs: 3-s-Median-Tempo m/s, v: Tempo m/s, step: Schrittweite m je Punkt.
    `grenze_ms`: davor darf der Start nie liegen (Vorlauf, Zuschnitt, aussortiert). -> neuer Start oder None."""
    i0 = int(np.searchsorted(t, start_ms - 1))
    if i0 >= t.size or i0 == 0:
        return None
    vmin = VMIN_KMH / 3.6
    j = i0
    while True:
        if j - 1 < 0 or t[j - 1] <= grenze_ms:
            return None
        if t[j] - t[j - 1] > LUECKE_S * 1000:
            return None
        dt = max((t[j] - t[j - 1]) / 1000.0, 0.2)
        if step[j] / dt > max(vs[j], vs[j - 1], v[j]) + SPRUNG_KMH / 3.6:
            return None
        if not vs[j - 1] >= vmin:
            break                              # Stillstand erreicht
        if start_ms - t[j - 1] > MAX_S * 1000:
            return None
        j -= 1
    if j == i0:
        return None
    return float(t[j - 1])


def verlaengern(res: dict, session) -> dict:
    """Alle Laeufe in `res["segments"]` (v2-Konvention: t_*_session_ms gesetzt) bis zum Losfahren zurueckziehen und
    die Summen neu setzen. Gibt `res` zurueck (bei Fehlern unveraendert)."""
    segs = res.get("segments") or []
    if not segs or any(s.get("t_start_session_ms") is None for s in segs):
        return res
    try:
        return _verlaengern(res, session, segs)
    except Exception:  # noqa: BLE001 - darf die Analyse nie brechen
        log.exception("laufstart: Session %s unveraendert", getattr(session, "id", "?"))
        return res


def _verlaengern(res, session, segs):
    from .. import storage
    from . import analyse_ausschluss
    from . import gps as v1
    from .detect_v2 import _clean_speed
    from .v3.nachbearbeitung import _index_im_zuschnitt as index_im_zuschnitt

    g = storage.load_gps(session.session_uuid)
    if len(g) < 5:
        return res
    t = np.array([float(x[0]) for x in g])
    lat = np.array([float(x[1]) for x in g]); lon = np.array([float(x[2]) for x in g])
    lat, lon = v1._fill_invalid_coords(lat, lon)
    lat, lon = v1._repair_spikes(lat, lon, t)
    hz = session.gps_hz or 1
    step, v_pos = v1.plausible_steps(lat, lon, t, hz)
    roh = np.array([float(x[3]) if len(x) > 3 and x[3] is not None else np.nan for x in g])
    speed = _clean_speed(np.where(np.isnan(roh), v_pos, roh), hz)
    vs = v1._running_median(speed, max(int(round(v1.SMOOTH_WINDOW_S * hz)), 1))
    speeds = {"1": speed, "3": vs, "5": v1._running_median(speed, max(int(round(5 * hz)), 1))}

    aus = analyse_ausschluss(session)
    trim0 = float(session.trim_start_ms) if session.trim_start_ms is not None else -1.0
    off = int(segs[0]["t_start_session_ms"]) - int(segs[0]["t_start_ms"])
    out, prev_end, n_neu, plus_s = [], trim0, 0, 0.0
    for s in sorted(segs, key=lambda x: x["t_start_session_ms"]):
        a, b = float(s["t_start_session_ms"]), float(s["t_end_session_ms"])
        # Grenze: Vorlauf-Ende, Zuschnitt, Ende eines aussortierten Bereichs vor dem Start
        grenze = max([prev_end] + [float(y) for x, y in aus if y <= a])
        neu = neuer_start(t, vs, speed, step, a, grenze)
        if neu is not None and neu < a:
            i = np.flatnonzero((t >= neu) & (t <= b))
            if i.size >= 2:
                f = v1._seg_fields(int(i[0]), int(i[-1]) + 1, t, step, speeds)
                s2 = dict(s)
                s2.update(f)
                s2["t_start_session_ms"], s2["t_end_session_ms"] = int(f["t_start_ms"]), int(f["t_end_ms"])
                s2["t_start_ms"] = int(f["t_start_ms"]) - off
                s2["t_end_ms"] = int(f["t_end_ms"]) - off
                s2["i_start"], s2["i_end"] = index_im_zuschnitt(session, s2)
                s2["start_pt"] = [round(float(lon[i[0]]), 6), round(float(lat[i[0]]), 6)]
                s2["laufstart_s"] = round((a - neu) / 1000.0, 1)
                plus_s += (a - neu) / 1000.0
                n_neu += 1
                s = s2
        out.append(s)
        prev_end = float(s["t_end_session_ms"])
    if not n_neu:
        return res
    res["segments"] = out
    res["foiling_time_s"] = round(sum(float(x.get("duration_s") or 0) for x in out), 1)
    res["foiling_distance_m"] = round(float(sum(x.get("distance_m") or 0 for x in out)), 1)
    m = res.setdefault("metrics", {})
    m["num_segments"] = len(out)
    m["longest_segment_s"] = round(max((x["duration_s"] for x in out), default=0.0), 1)
    m["farthest_segment_m"] = round(max((x["distance_m"] for x in out), default=0.0), 1)
    m["laufstart"] = {"version": VERSION, "laeufe": n_neu, "plus_s": round(plus_s, 1)}
    return res
