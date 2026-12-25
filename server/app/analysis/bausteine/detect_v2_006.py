"""Lauferkennung v2, Fassung 006 — NUR Skitour (ski_touring, Gruppe schnee), Jans OK 25.12.2026.

Fassung 005 (unveraendert importiert), dazu zwei Regeln fuer Touren mit Fellen:
1. FLACHES SCHIEBEN ist keine Abfahrt: ein Lauf muss netto mindestens `ABFAHRT_MIN_HM` = 6 m verlieren (nur mit Hoehe).
   Gemessen am 25.12.2026: von 797 Laeufen der alpinen Sessions verliert keiner 3-6 m (8 darunter, einer 6-8 m, der Rest
   mehr); auf der ersten Skitour liegen die flachen Stuecke bei -1 bis 4,4 m, die Abfahrten ab 11 m. Was wegfaellt, steht
   mit `grund` "flach" neben den Fusswegen in metrics["fusswege"].
2. AUFSTIEG ist kein Lift: der gleichmaessige, gerade Aufstieg auf Fellen erfuellt die Lift-Geometrie (ab 4 km/h) und
   steil auch die Hoehenregel. Als Lift zaehlt hier nur anhaltend bergauf (Regel aus 003) UND im Mittel mindestens
   `LIFT_MIN_KMH_TOUR` = 7 km/h. Ohne Hoehe gibt es keine Lifte. (7 km/h ist eine Annahme: Schlepplifte fahren 8-12 km/h,
   auf Fellen geht bergauf fast niemand schneller als 5-6.)

Ohne Hoehe (Gelaendekachel fehlt) rechnet die Fassung sonst wie 005.
"""
from __future__ import annotations

import types

import numpy as np

from . import detect_v2_005 as _v5
from .detect_v2_003 import _stuecke, hoehe_auf_spur, lift_maske_hoehe
from .detect_v2_005 import *  # noqa: F401,F403 — alles Uebrige aus 005/004/003
from .detect_v2_005 import fusswege_abtrennen as _fusswege_005

ALGO_VERSION = "v2-windows-1-schnee-006"

ABFAHRT_MIN_HM = 6.0         # Hoehenverlust Anfang -> Ende (m), darunter ist es flaches Schieben
RAND_PUNKTE = 5              # Hoehe am Anfang/Ende = Mittel ueber so viele Punkte (Gelaendemodell + GPS-Zittern)
LIFT_MIN_KMH_TOUR = 7.0

BESCHREIBUNG = {
    "de": "Lauferkennung v2 für Skitouren: wie Schnee, aber eine Abfahrt muss mindestens 6 Höhenmeter verlieren, und der "
          "Aufstieg auf Fellen gilt nicht als Lift.",
    "en": "Run detection v2 for ski tours: like snow, but a descent has to lose at least 6 vertical metres, and climbing "
          "on skins is not treated as a lift.",
}
AENDERUNGEN = {
    "de": "Neu für Skitouren: flaches Schieben zählt nicht als Abfahrt, Aufstiege zählen nicht als Liftfahrt.",
    "en": "New for ski tours: pushing along on the flat does not count as a descent, climbs do not count as lift rides.",
}


def lifte_bestimmen(t_ms, lat, lon, speed, hoehe=None) -> "np.ndarray":
    """Lift-Maske je GPS-Punkt: nur anhaltend bergauf und schneller, als man auf Fellen geht."""
    z = hoehe_auf_spur(t_ms, hoehe)
    if z is None:
        return np.zeros(len(t_ms), dtype=bool)
    m = np.array(lift_maske_hoehe(t_ms, z, speed), dtype=bool)
    v = np.asarray(speed, dtype=float)
    for a, b in _stuecke(m):
        vv = v[a:b + 1][np.isfinite(v[a:b + 1])]
        if not vv.size or float(vv.mean()) * 3.6 < LIFT_MIN_KMH_TOUR:
            m[a:b + 1] = False
    return m


def flach_abtrennen(segments: list, z) -> tuple[list, list]:
    """(Abfahrten, uebrige Wege): Fusswege wie 005, dazu Laeufe ohne Hoehenverlust. Ohne Hoehe nur die Fusswege."""
    fahrten, wege = _fusswege_005(segments)
    if z is None:
        return fahrten, wege
    bleibt = []
    for sg in fahrten:
        h = np.asarray(z[sg["i_start"]: sg["i_end"] + 1], dtype=float)
        n = max(1, min(RAND_PUNKTE, h.size // 2))
        ab = float(h[:n].mean() - h[-n:].mean()) if h.size else 0.0
        if ab >= ABFAHRT_MIN_HM:
            bleibt.append(sg)
        else:
            wege.append({"t_start_ms": int(sg["t_start_ms"]), "t_end_ms": int(sg["t_end_ms"]),
                         "dauer_s": float(sg.get("duration_s") or 0.0), "weg_m": float(sg.get("distance_m") or 0.0),
                         "kmh": round(float(sg.get("max_5s") or 0.0) * 3.6, 1), "hm_ab": round(ab, 1), "grund": "flach"})
    return bleibt, sorted(wege, key=lambda w: w["t_start_ms"])


def detect_v2(tb, *args, **kw) -> dict:
    """detect_v2_005.detect_v2 mit `lifte_bestimmen` dieser Fassung und der Hoehenregel statt nur der Fussweg-Regel."""
    z = hoehe_auf_spur(np.asarray(tb.t_gps_ms, dtype=float), kw.get("hoehe"))
    g = dict(_v5.__dict__)
    g.update(ALGO_VERSION=ALGO_VERSION, lifte_bestimmen=lifte_bestimmen,
             fusswege_abtrennen=lambda segments: flach_abtrennen(segments, z))
    return types.FunctionType(_v5.detect_v2.__code__, g, "detect_v2", _v5.detect_v2.__defaults__)(tb, *args, **kw)


def analyze_session_v2(session, **kw) -> dict:
    """Wie detect_v2_005.analyze_session_v2 mit dem detect_v2 dieser Fassung."""
    g = dict(_v5.__dict__)
    g.update(ALGO_VERSION=ALGO_VERSION, detect_v2=detect_v2)
    f = types.FunctionType(_v5.analyze_session_v2.__code__, g, "analyze_session_v2", _v5.analyze_session_v2.__defaults__)
    f.__kwdefaults__ = _v5.analyze_session_v2.__kwdefaults__
    return f(session, **kw)
