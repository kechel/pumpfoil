"""Schwuenge / Carves, Fassung 006 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 12.12.2026.

Anlass: „Max. Last 1,69 g" bei Jans Snowboard-Session vom 12.12.2026 erschien zu wenig. Befund: die Last aus der
Beschleunigung war der BETRAG je Probe, auf 1 s gemittelt. Der Scheitel eines Schwungs ist kuerzer als 1 s und wird
dabei weggemittelt (0,5 s: 2,08 g, 1 s: 1,76 g); der Betrag je Probe zaehlt dafuer Rattern und Schlaege mit (Betrag
von Rauschen ist immer positiv).

Fassung 005 (unveraendert importiert), dazu EINE Aenderung in `lastreihe`:
- Last = Betrag des auf `ACC_MITTEL_S` = 0,5 s gemittelten VEKTORS (je Achse mitteln, dann Betrag), geteilt durch den
  Median-Betrag der Aufnahme (= 1 g, Schwerkraft eingerechnet). Rattern hebt sich im Vektor-Mittel auf, die anhaltende
  Last im Scheitel bleibt. Am 12.12.2026: 1,91 g statt 1,69 g; Median der Schwung-Spitzen 1,25 g.
- Anschlag-Marke wie 005, ueber dasselbe 0,5-s-Fenster.
"""
from __future__ import annotations

import math
import types

import numpy as np

from . import schwung_003 as _v3
from .schwung_003 import _hoehe_lauf  # noqa: F401 — von _laeufe gebraucht
from .schwung_004 import setzen as _setzen_004
from .schwung_005 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 005/004/003

VERSION = "schwung-6"
ACC_MITTEL_S = 0.5       # Vektor der Beschleunigung auf so viele Sekunden mitteln (Fassung 005: Betrag, 1 s)

BESCHREIBUNG = {
    "de": "Schwünge/Carves aus dem GPS mit Last je Schwung (Beschleunigung als 0,5-s-Mittel des Vektors, sonst GPS); "
          "ohne Schwünge am Laufanfang/-ende und vor einem Halt; Höhenmeter aus der Datei, sonst aus dem Geländemodell.",
    "en": "Turns/carves from GPS with load per turn (0.5 s mean of the acceleration vector, otherwise GPS); without "
          "turns at the start/end of a run or right before a stop; vertical metres from the file, otherwise from a "
          "terrain model.",
}
AENDERUNGEN = {
    "de": "Die Last je Schwung mittelt die Beschleunigung über 0,5 s statt 1 s und als Richtung (Rattern hebt sich auf) — "
          "die Spitze im Scheitel wird nicht mehr weggemittelt.",
    "en": "The load per turn averages the acceleration over 0.5 s instead of 1 s and as a vector (chatter cancels "
          "out) — the peak at the apex is no longer averaged away.",
}


def lastreihe(sess) -> tuple | None:
    """(t_ms Session, Last in g, am Anschlag) — Betrag des 0,5-s-Vektormittels / Median-Betrag; Anschlag wie 005."""
    try:
        from ..timebase import build_timebase_for_session
        tb = build_timebase_for_session(sess)
        a = np.asarray(tb.accel, dtype=float)
        t = np.asarray(tb.t_accel_ms, dtype=float) + float(sess.trim_start_ms or 0)
    except Exception:  # noqa: BLE001
        return None
    if a.ndim != 2 or a.shape[0] < 200 or t.size != a.shape[0]:
        return None
    g0 = float(np.median(np.linalg.norm(a, axis=1)))
    if not math.isfinite(g0) or g0 <= 0:
        return None
    hz = 1000.0 / float(np.median(np.diff(t))) if t.size > 1 else 0.0
    if not math.isfinite(hz) or hz < 5:
        return None
    w = max(1, int(round(ACC_MITTEL_S * hz)))
    kern = np.ones(w) / w
    lp = np.linalg.norm(np.stack([np.convolve(a[:, i], kern, "same") for i in range(a.shape[1])], axis=1), axis=1) / g0
    absa = np.abs(a)
    grenze = float(absa.max())
    an = (absa >= ANSCHLAG_ANTEIL * grenze).any(axis=1)  # noqa: F405
    if int(an.sum()) < ANSCHLAG_MIN_N or grenze <= 0:  # noqa: F405
        an = np.zeros(len(a), dtype=bool)
    an_fenster = np.convolve(an.astype(float), np.ones(w), "same") > 0
    # 4 Werte je Sekunde; je Block das Maximum, damit die Spitze beim Ausduennen nicht verloren geht
    k = max(1, int(round(hz / 4)))
    n = (len(lp) // k) * k
    if n == 0:
        return None
    lp_b = lp[:n].reshape(-1, k).max(axis=1)
    an_b = an_fenster[:n].reshape(-1, k).any(axis=1)
    t_b = t[:n].reshape(-1, k)[:, k // 2]
    return t_b, lp_b, an_b


# session/_laeufe/setzen rufen `lauf`, `lastreihe` und `VERSION` aus ihrem Modul — hier an DIESES Modul binden.
session = types.FunctionType(_v3.session.__code__, globals(), "session", _v3.session.__defaults__)
_laeufe = types.FunctionType(_v3._laeufe.__code__, globals(), "_laeufe", _v3._laeufe.__defaults__)


def setzen(sess, result) -> bool:
    """Wie schwung_005.setzen, mit der Last-Reihe dieser Fassung."""
    f = types.FunctionType(_setzen_004.__code__, globals(), "setzen", _setzen_004.__defaults__)
    return f(sess, result)
