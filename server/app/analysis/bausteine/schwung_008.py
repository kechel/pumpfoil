"""Schwuenge / Carves, Fassung 008 — NUR Skitour (ski_touring, Gruppe schnee), Jan 25.12.2026 („die aufstiege sind auch 'runs'
oder? nur mit andere kennzeichnung").

Fassung 007 (unveraendert importiert), dazu die einzelnen Aufstiege in LAUF-FORM: metrics["aufstieg"]["liste"] = je Aufstieg
{art: "auf", i_start, i_end (Index in der Spur), t_start_ms/t_end_ms (im Zuschnitt), t_*_session_ms, duration_s, distance_m,
avg_speed_mps, max_*s, hm, zeit_s, weg_m, hm_h, steigung_pct}. Sie stehen bewusst NICHT in segments_json: daraus rechnen
Rekorde, Bestenlisten, Events und die Lauf-Nummern (Aussortieren, Kuerzen), und das sind bei einer Tour die Abfahrten. Die
Oberflaeche haengt die Liste an die Laeufe an (web/src/lib/laufArt.ts). Tempo-Schnitt ueber die Gehzeit. Verfahren und Summen sind die aus 007; in der Liste
stehen alle Aufstiege ab der Umkehrschwelle (5 m), damit sie zusammen die Summe ergeben. `anzahl` zaehlt darum jetzt diese Liste
statt nur Aufstiege ab 10 m. `hm_h` je Aufstieg ab `LISTE_HM_H_AB_S` = 60 s Gehzeit, `steigung_pct` ab 20 m Weg.
"""
from __future__ import annotations

import json
import math
import types

import numpy as np

from . import schwung_007 as _v7
from .schwung_007 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 007 und davor

LISTE_HM_H_AB_S = 60.0

BESCHREIBUNG = {
    "de": "Schwünge wie bei Ski (alpin); dazu die Aufstiege einzeln und zusammen: Höhenmeter, Gehzeit, Strecke, Steigung, "
          "Puls, ohne Pausen und Lifte.",
    "en": "Turns as for ski (alpine); plus the climbs one by one and in total: vertical metres, moving time, distance, "
          "gradient, heart rate, without breaks and lifts.",
}
AENDERUNGEN = {
    "de": "Skitour: jeder Aufstieg steht einzeln in der Auswertung.",
    "en": "Ski touring: every climb is listed on its own.",
}


def aufstieg(gps: list, hoehe: list, a_ms: float | None = None, b_ms: float | None = None,
             lifte: list | None = None) -> tuple[dict | None, float]:
    """Wie schwung_007.aufstieg, dazu `liste`."""
    beine_je: list[tuple[int, int, float]] = []

    def merken(h):
        out = _v7.beine(h)
        beine_je.append(out)
        return out
    g = dict(_v7.__dict__)
    g["beine"] = merken
    summe, ab = types.FunctionType(_v7.aufstieg.__code__, g, "aufstieg", _v7.aufstieg.__defaults__)(gps, hoehe, a_ms, b_ms, lifte)
    if summe is None:
        return None, ab
    # Dieselben Punkte und Abschnitte wie in 007 (dort nur aufsummiert)
    pts = [p for p in (gps or []) if len(p) >= 3 and p[1] is not None and p[2] is not None
           and math.isfinite(p[1]) and math.isfinite(p[2]) and not (p[1] == 0 and p[2] == 0)
           and (a_ms is None or p[0] >= a_ms) and (b_ms is None or p[0] <= b_ms)]
    t = np.asarray([float(p[0]) for p in pts])
    lat, lon = np.asarray([float(p[1]) for p in pts]), np.asarray([float(p[2]) for p in pts])
    x = np.radians(lon - lon[0]) * 6371000.0 * math.cos(math.radians(float(lat.mean())))
    y = np.radians(lat - lat[0]) * 6371000.0
    geht = _v7.in_bewegung(t / 1000.0, x, y)
    dt = np.diff(t / 1000.0, prepend=t[0] / 1000.0)
    dt = np.where(dt > 10.0, 0.0, dt)
    weg = np.hypot(np.diff(x, prepend=x[0]), np.diff(y, prepend=y[0]))
    frei = np.ones(t.size, dtype=bool)
    for a, b in lifte or []:
        frei &= ~((t >= a) & (t <= b))
    liste = []
    for start, beine in zip(np.flatnonzero(np.diff(np.r_[0, frei.astype(int), 0]) == 1), beine_je):
        for i, j, dh in beine:
            if dh <= 0:
                continue
            s = slice(start + i + 1, start + j + 1)
            zeit, strecke = float(dt[s][geht[s]].sum()), float(weg[s][geht[s]].sum())
            liste.append({"art": "auf", "t_start_session_ms": int(t[start + i]), "t_end_session_ms": int(t[start + j]),
                          "duration_s": round((t[start + j] - t[start + i]) / 1000.0, 1), "distance_m": round(strecke, 1),
                          "avg_speed_mps": round(strecke / zeit, 2) if zeit > 0 else None, "hm": int(round(dh)),
                          "zeit_s": int(round(zeit)), "weg_m": int(round(strecke)),
                          "hm_h": int(round(dh / zeit * 3600.0)) if zeit >= LISTE_HM_H_AB_S else None,
                          "steigung_pct": round(100.0 * dh / strecke, 1) if strecke >= 20.0 else None})
    return {**summe, "anzahl": len(liste), "liste": liste}, ab


def auf_spur(liste: list[dict], track: dict | None, zeiten, trim_ms: int) -> list[dict]:
    """Index in der gespeicherten Spur und Hoechsttempo ergaenzen. `zeiten` = ms im Zuschnitt je Spurpunkt."""
    if zeiten is None or not len(zeiten):
        return liste
    props = (track or {}).get("properties") or {}
    out = []
    for a in liste:
        von, bis = a["t_start_session_ms"] - trim_ms, a["t_end_session_ms"] - trim_ms
        i0 = int(np.clip(np.searchsorted(zeiten, von), 0, len(zeiten) - 1))
        i1 = int(np.clip(np.searchsorted(zeiten, bis, side="right") - 1, 0, len(zeiten) - 1))
        if i1 <= i0:
            continue
        z = {**a, "i_start": i0, "i_end": i1, "t_start_ms": int(von), "t_end_ms": int(bis)}
        for w in ("1", "3", "5"):
            v = [float(x) for x in ((props.get("speeds") or {}).get(w) or [])[i0:i1 + 1] if x is not None]
            if v:
                z[f"max_{w}s"] = round(max(v), 2)
        z["max_speed_mps"] = z.get("max_3s")
        out.append(z)
    return out


def setzen(sess, result) -> bool:
    """Wie schwung_007.setzen, mit `aufstieg` dieser Fassung und den Aufstiegen auf der Spur."""
    if not types.FunctionType(_v7.setzen.__code__, globals() | {"_setzen_006": _v7._setzen_006}, "setzen")(sess, result):
        return False
    m = json.loads(result.metrics_json or "{}") or {}
    if (m.get("aufstieg") or {}).get("liste"):
        from ..pumpgleit import track_zeiten
        gj = result.track_geojson
        track = (json.loads(gj) if isinstance(gj, str) else gj) or {}
        n = len((track.get("geometry") or {}).get("coordinates") or [])
        zeiten = track_zeiten(sess, n) if n else None
        m["aufstieg"]["liste"] = auf_spur(m["aufstieg"]["liste"], track, zeiten, int(sess.trim_start_ms or 0))
        result.metrics_json = json.dumps(m)
    return True
