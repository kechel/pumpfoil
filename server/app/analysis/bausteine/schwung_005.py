"""Schwuenge / Carves, Fassung 005 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 10.12.2026.

Anlass: Rekord „Haertester Carve" 5,16 g bei einem Sturz am Laufende (40 km/h -> Stand in 2 s, Uhrsensor am Anschlag
±8 g je Achse). Jan: „direkt am laufanfang und laufende sollte auch nicht zaehlen, man sollte schon weitergefahren
sein damit ein carve zaehlt".

Fassung 004 (unveraendert importiert), dazu drei Regeln je Schwung:
1. RAND: ein Schwung zaehlt nur, wenn er mind. `RAND_S` nach dem Laufbeginn anfaengt und mind. `RAND_S` vor dem Laufende
   aufhoert (wie der Rand der Technik-Kennzahlen beim Pumpfoil, lage.TECHNIK_RAND_S = 5 s). Sonst faellt er ganz weg
   (zaehlt auch nicht als Schwung).
2. WEITERGEFAHREN: faellt das Tempo innerhalb von `HALT_FENSTER_S` nach dem Schwung unter `HALT_KMH` (Sturz, Halt
   mitten im Lauf), faellt der Schwung ebenso weg.
3. ANSCHLAG: war der Beschleunigungssensor im Schwung am Anschlag (Rohwert an der Messgrenze der Aufnahme), sagt das
   1-s-Mittel nichts ueber die Last — der Schwung behaelt seine GPS-Last, aber kein `acc_*`.

`lastreihe` liefert zusaetzlich (dritter Wert) die Anschlag-Marke je Wert; Aufrufer mit zwei Werten (last[0], last[1])
bleiben gueltig.
"""
from __future__ import annotations

import math
import types

import numpy as np

from . import schwung_003 as _v3
from .schwung_003 import _hoehe_lauf  # noqa: F401 — von _laeufe gebraucht
from .schwung_004 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 004/003
from .schwung_004 import setzen as _setzen_004

VERSION = "schwung-5"

BESCHREIBUNG = {
    "de": "Schwünge/Carves aus dem GPS mit Last je Schwung (Beschleunigung im 1-s-Mittel, sonst GPS); ohne Schwünge "
          "am Laufanfang/-ende und vor einem Halt; Höhenmeter aus der Datei, sonst aus dem Geländemodell.",
    "en": "Turns/carves from GPS with load per turn (1-s mean of acceleration, otherwise GPS); without turns at the "
          "start/end of a run or right before a stop; vertical metres from the file, otherwise from a terrain model.",
}
AENDERUNGEN = {
    "de": "Schwünge in den ersten und letzten 5 s eines Laufs und direkt vor einem Halt (Sturz) zählen nicht mehr; "
          "steht der Sensor am Anschlag, gilt die Last aus dem GPS.",
    "en": "Turns in the first and last 5 s of a run and right before a stop (fall) no longer count; if the sensor "
          "is saturated, the load from GPS is used.",
}

RAND_S = 5.0             # Abstand zum Laufbeginn/-ende (s), wie lage.TECHNIK_RAND_S
HALT_FENSTER_S = 3.0     # so lange nach dem Schwung ...
HALT_KMH = 10.0          # ... darf das Tempo nicht unter diese Grenze fallen (= MIN_TEMPO_KMH der Schwung-Erkennung)
ANSCHLAG_ANTEIL = 0.98   # Rohwert >= 98 % des Hoechstwerts der Aufnahme ...
ANSCHLAG_MIN_N = 5       # ... und dieser Hoechstwert mind. so oft = Messgrenze (Plateau), kein einzelner echter Spitzenwert


def lastreihe(sess) -> tuple | None:
    """(t_ms Session, Last in g, am Anschlag) — wie Fassung 003, plus Marke je Wert, ob im 1-s-Fenster ein Rohwert an
    der Messgrenze lag."""
    try:
        from ..timebase import build_timebase_for_session
        tb = build_timebase_for_session(sess)
        a = np.asarray(tb.accel, dtype=float)
        t = np.asarray(tb.t_accel_ms, dtype=float) + float(sess.trim_start_ms or 0)
    except Exception:  # noqa: BLE001
        return None
    if a.ndim != 2 or a.shape[0] < 200 or t.size != a.shape[0]:
        return None
    mag = np.linalg.norm(a, axis=1)
    g0 = float(np.median(mag))
    if not math.isfinite(g0) or g0 <= 0:
        return None
    hz = 1000.0 / float(np.median(np.diff(t))) if t.size > 1 else 0.0
    if not math.isfinite(hz) or hz < 5:
        return None
    w = max(1, int(round(ACC_MITTEL_S * hz)))  # noqa: F405
    lp = np.convolve(mag, np.ones(w) / w, "same") / g0
    absa = np.abs(a)
    grenze = float(absa.max())
    an = (absa >= ANSCHLAG_ANTEIL * grenze).any(axis=1)
    if int(an.sum()) < ANSCHLAG_MIN_N or grenze <= 0:
        an = np.zeros(len(a), dtype=bool)
    an_fenster = np.convolve(an.astype(float), np.ones(w), "same") > 0
    k = max(1, int(round(hz / 4)))
    return t[::k], lp[::k], an_fenster[::k]


def lauf(gps: list, a_ms: float, b_ms: float, last=None) -> list[dict]:
    """Schwuenge im Lauf wie Fassung 003, ohne Rand-/Halt-Schwuenge; Last aus der Beschleunigung nur ohne Anschlag."""
    zwei = (last[0], last[1]) if last is not None else None
    out = _v3.lauf(gps, a_ms, b_ms, zwei)
    if not out:
        return out
    tv = [(float(p[0]) / 1000.0, float(p[3])) for p in gps
          if a_ms <= float(p[0]) <= b_ms + (HALT_FENSTER_S + 2) * 1000 and len(p) > 3
          and isinstance(p[3], (int, float)) and not isinstance(p[3], bool) and math.isfinite(float(p[3]))]
    a_s, b_s = a_ms / 1000.0, b_ms / 1000.0
    behalten = []
    for sw in out:
        if sw["t0"] < a_s + RAND_S or sw["t1"] > b_s - RAND_S:
            continue
        if any(sw["t1"] < t <= sw["t1"] + HALT_FENSTER_S and v * 3.6 < HALT_KMH for t, v in tv):
            continue
        if last is not None and len(last) > 2 and "acc_max" in sw:
            m = (last[0] >= sw["t0"] * 1000.0) & (last[0] <= sw["t1"] * 1000.0)
            if m.any() and bool(np.asarray(last[2])[m].any()):
                sw.pop("acc_max", None)
                sw.pop("acc_mittel", None)
        behalten.append(sw)
    return behalten


# session/_laeufe der Fassung 003 rufen `lauf` und `VERSION` aus ihrem Modul — hier an DIESES Modul binden.
session = types.FunctionType(_v3.session.__code__, globals(), "session", _v3.session.__defaults__)
_laeufe = types.FunctionType(_v3._laeufe.__code__, globals(), "_laeufe", _v3._laeufe.__defaults__)


def setzen(sess, result) -> bool:
    """Wie schwung_004.setzen, mit den Regeln dieser Fassung (lastreihe/_laeufe aus diesem Modul)."""
    f = types.FunctionType(_setzen_004.__code__, globals(), "setzen", _setzen_004.__defaults__)
    return f(sess, result)
