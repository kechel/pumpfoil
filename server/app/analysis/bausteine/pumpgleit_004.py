"""Letzte Stufe der Auswertung, Fassung 004 — NUR Seilspringen (jump_rope), Jans OK 28.12.2026.

Anlass: ein Fahrer hat eine ganze Aufnahme mitgezaehlt (28 Serien). Die Reihenfolge passte durchgehend, aber Fassung 003 zaehlte
je Serie im Mittel 1,9 Spruenge zu viel (22 vergleichbare Serien: 299 statt 257): An- und Ausschwingen des Seils gibt an den
Raendern kleine Gipfel. Eine Serie fiel mit Selbstaehnlichkeit 0,295 ganz heraus.

Fassung 003 (unveraendert importiert), dazu ZWEI Aenderungen in `serien`:
* ein Gipfel zaehlt nur, wenn seine Hoehe mindestens ANTEIL_GIPFEL des Medians der Serie erreicht. Dieselben 22 Serien: 265,
  mittlerer Fehler 0,6 statt 1,9; zwischen 0,45 und 0,7 aendert sich daran wenig (0,8 bis 0,5).
* liegt die Selbstaehnlichkeit unter MIN_R (unveraendert 0,3), wird sie noch einmal nur ueber die gezaehlten Spruenge gemessen, ohne
  An- und Ausschwingen. Das nimmt die verworfene Serie auf. MIN_R einfach auf 0,28 zu senken, verdoppelte die Fehlserien bei
  unrhythmischer Bewegung (300 Zufallssignale: 40 statt 21); so sind es 23.

Grenzen: ein Fahrer, eine mitgezaehlte Aufnahme (nach eigener Aussage nicht auf den Sprung genau), dieselbe, an der die Schwelle
gewaehlt ist. Doppelsprung = EIN Sprung, wie 003.
"""
from __future__ import annotations

import types

import numpy as np

from . import pumpgleit_003 as _v3
from .pumpgleit_003 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 003
from .pumpgleit_003 import (AKTIV_G, FENSTER_S, GIPFEL_G, HZ, MIN_R, MIN_SERIE_S, MIN_SPRUENGE, PAUSE_S, _achse, _band, _lauf,  # noqa: F401
                            _puls, achse_entzerren, json, ohne_pumps, stuecke, takt)

VERSION = "seil-2"
BESCHREIBUNG = {
    "de": "Seilspringen allein aus der Beschleunigung: Serien, Sprünge, Takt; An- und Ausschwingen zählt nicht als Sprung; unter "
          "3 Sprüngen ein Versuch. Kein GPS nötig.",
    "en": "Rope skipping from the acceleration alone: streaks, jumps, rhythm; swinging in and out does not count as a jump; fewer "
          "than 3 jumps is an attempt. No GPS needed.",
}
AENDERUNGEN = {
    "de": "Schwache Ausschläge am Anfang und Ende einer Serie zählen nicht mehr als Sprung (vorher etwa 2 zu viel je Serie); "
          "kurze Serien fallen deswegen auch nicht mehr heraus.",
    "en": "Weak swings at the start and end of a streak no longer count as jumps (about 2 too many per streak before); short "
          "streaks are no longer dropped because of them.",
}

ANTEIL_GIPFEL = 0.5      # Hoehe eines Gipfels gegen den Median der Serie


def serien(t_s: np.ndarray, g: np.ndarray) -> tuple[list[dict], int]:
    """Wie pumpgleit_003.serien, schwache Gipfel zaehlen nicht."""
    from scipy.signal import find_peaks
    out, versuche = [], 0
    for t, x in stuecke(achse_entzerren(t_s), g):
        n = int(FENSTER_S * HZ)
        akt = np.convolve(np.abs(np.linalg.norm(x, axis=1) - 1.0), np.ones(n) / n, "same") > AKTIV_G
        kanten = np.flatnonzero(np.diff(np.r_[0, akt.astype(int), 0]))
        bereiche: list[list[int]] = []
        for a, b in zip(kanten[::2], kanten[1::2]):
            if bereiche and (a - bereiche[-1][1]) / HZ < PAUSE_S:
                bereiche[-1][1] = b
            else:
                bereiche.append([a, b])
        if not bereiche:
            continue
        band = _band(x)
        for a, b in bereiche:
            if (b - a) / HZ < MIN_SERIE_S:
                continue
            y = band[a:b]
            tk = takt(y)
            _, _, v = np.linalg.svd(y - y.mean(0), full_matrices=False)
            h = y @ v[0]
            h = h if h.max() >= -h.min() else -h
            abstand = max(1, int(0.6 * (tk[0] if tk else 0.45) * HZ))
            p, eig = find_peaks(np.r_[0.0, h, 0.0], distance=abstand, prominence=GIPFEL_G)
            if len(p):
                hoehe = eig["prominences"]
                p = p[hoehe >= ANTEIL_GIPFEL * np.median(hoehe)]
            n_spr = len(p)
            if tk and n_spr >= 2 and (b - a - (p[-1] - p[0])) / HZ < 0.5 * tk[0]:
                n_spr -= 1              # Gipfel an BEIDEN Raendern: zwei halbe Spruenge, ein ganzer
            if n_spr < MIN_SPRUENGE:
                versuche += 1 if n_spr else 0
                continue
            if tk and tk[1] < MIN_R:
                halb = int(round(0.5 * tk[0] * HZ))        # p zaehlt ab 1 (vorn eine 0 angehaengt)
                tk = takt(y[max(0, p[0] - 1 - halb):p[-1] + halb]) or tk
            if tk and tk[1] >= MIN_R:
                out.append({"von_s": float(t[a]), "bis_s": float(t[b - 1]), "spruenge": int(n_spr),
                            "takt_min": round(60.0 * (len(p) - 1) / (float(p[-1] - p[0]) / HZ), 1), "r": round(tk[1], 2)})
    return out, versuche


# Diese drei rufen `serien`, `zusammenfassung`, `rechnen_session` und `VERSION` aus ihrem Modul — hier an DIESES Modul binden.
zusammenfassung = types.FunctionType(_v3.zusammenfassung.__code__, globals(), "zusammenfassung", _v3.zusammenfassung.__defaults__)
rechnen_session = types.FunctionType(_v3.rechnen_session.__code__, globals(), "rechnen_session", _v3.rechnen_session.__defaults__)
stufe = types.FunctionType(_v3.stufe.__code__, globals(), "stufe", _v3.stufe.__defaults__)
