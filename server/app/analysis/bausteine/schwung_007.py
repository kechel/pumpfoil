"""Schwuenge / Carves, Fassung 007 — NUR Skitour (ski_touring, Gruppe schnee), Jans OK 25.12.2026.

Fassung 006 (unveraendert importiert), dazu der AUFSTIEG als eigene Zahl: metrics["aufstieg"] =
{hm, zeit_s, weg_m, hm_h, anzahl}. Gerechnet auf der Hoehe der Aufnahme (Datei, sonst Gelaendemodell) im Zuschnitt und
ohne Liftfahrten:
- Aufstiege = Abschnitte vom Tief- zum naechsten Hochpunkt; eine Umkehr zaehlt ab `UMKEHR_HM` = 5 m,
  gerechnet auf der ueber `GLATT_S` = 20 s gemittelten Hoehe, damit Zittern keine Hoehenmeter macht. Gegen vier
  Barometer-Aufnahmen (Piste, 25.12.2026) liegt das 1 % ueber der Hysterese aus 003. In welligem Gelaende haengt die Zahl
  an der Schwelle (erste Skitour, Gelaendemodell: 3 m 192, 5 m 184, 8 m 166 m).
- `zeit_s` ist nur die Zeit in Bewegung: Punkte, von denen man sich in `STAND_FENSTER_S` Sekunden weniger als
  `STAND_WEG_M` Meter entfernt, sind Pause. Gemessen an der Position, nicht am Tempo der Uhr: manche Uhren melden beim
  Gehen dauerhaft 0 km/h.
- `anzahl` zaehlt Aufstiege ab `AUFSTIEG_MIN_HM` = 10 m; `hm_h` (Hoehenmeter je Stunde) erst ab 5 min.
metrics["hoehe"]["ab"] ist bei Skitouren der ganze Abstieg im selben Verfahren, nicht nur die erkannten Abfahrten — sonst
passten rauf und runter nicht zusammen.
"""
from __future__ import annotations

import json
import math

import numpy as np

from .schwung_006 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 006 und davor
from .schwung_006 import setzen as _setzen_006

UMKEHR_HM = 5.0
GLATT_S = 20.0
FLACH_HM = 0.5
AUFSTIEG_MIN_HM = 10.0
STAND_FENSTER_S = 20.0
STAND_WEG_M = 5.0
HM_H_AB_S = 300.0

BESCHREIBUNG = {
    "de": "Schwünge wie bei Ski (alpin); dazu Höhenmeter und Gehzeit im Aufstieg, ohne Pausen und Lifte.",
    "en": "Turns as for ski (alpine); plus vertical metres and moving time on the climbs, without breaks and lifts.",
}
AENDERUNGEN = {
    "de": "Neu für Skitouren: der Aufstieg mit Höhenmetern, Zeit in Bewegung und Höhenmetern pro Stunde.",
    "en": "New for ski tours: the climb with vertical metres, moving time and vertical metres per hour.",
}


def beine(h) -> list[tuple[int, int, float]]:
    """Auf- und Abstiege als (Anfang, Ende, Hoehenunterschied) zwischen den Umkehrpunkten (Umkehr ab UMKEHR_HM)."""
    h = np.asarray(h, dtype=float)
    out: list[tuple[int, int, float]] = []
    if h.size < 2:
        return out
    tief = hoch = start = 0
    richtung = 0
    for i in range(1, h.size):
        if h[i] >= h[hoch]:
            hoch = i
        if h[i] < h[tief]:
            tief = i
        if richtung >= 0 and h[hoch] - h[i] >= UMKEHR_HM:
            if richtung > 0:
                out.append((start, hoch, float(h[hoch] - h[start])))
            richtung, start, tief = -1, hoch, i
        elif richtung <= 0 and h[i] - h[tief] >= UMKEHR_HM:
            if richtung < 0:
                out.append((start, tief, float(h[tief] - h[start])))
            richtung, start, hoch = 1, tief, i
    ende = hoch if richtung > 0 else tief
    if richtung and ende > start:
        out.append((start, ende, float(h[ende] - h[start])))
    return [_ohne_flach(h, i, j, dh) for i, j, dh in out]


def _ohne_flach(h, i: int, j: int, dh: float) -> tuple[int, int, float]:
    """Flache Strecke vor und nach dem Hang gehoert nicht dazu: von der letzten Stelle bis zur ersten Stelle, die hoechstens
    FLACH_HM vom Tief- bzw. Hochpunkt entfernt ist. Der Hoehenunterschied bleibt."""
    s = h[i:j + 1] if dh > 0 else -h[i:j + 1]
    a = int(np.flatnonzero(s <= s[0] + FLACH_HM)[-1])
    b = int(np.flatnonzero(s >= s[-1] - FLACH_HM)[0])
    return (i + a, i + b, dh) if b > a else (i, j, dh)


def geglaettet(t_s, h, fenster_s: float = GLATT_S) -> "np.ndarray":
    """Mittel der Hoehe ueber `fenster_s` Sekunden um jeden Punkt (am Rand entsprechend kuerzer)."""
    t_s, h = np.asarray(t_s, dtype=float), np.asarray(h, dtype=float)
    a = np.searchsorted(t_s, t_s - fenster_s / 2)
    b = np.searchsorted(t_s, t_s + fenster_s / 2, side="right")
    c = np.r_[0.0, np.cumsum(h)]
    return (c[b] - c[a]) / np.maximum(b - a, 1)


def in_bewegung(t_s, x, y) -> "np.ndarray":
    """Bool je Punkt: hat man sich im Fenster STAND_FENSTER_S um den Punkt mindestens STAND_WEG_M entfernt?"""
    halb = STAND_FENSTER_S / 2
    a = np.clip(np.searchsorted(t_s, t_s - halb), 0, t_s.size - 1)
    b = np.clip(np.searchsorted(t_s, t_s + halb, side="right") - 1, 0, t_s.size - 1)
    return np.hypot(x[b] - x[a], y[b] - y[a]) >= STAND_WEG_M


def aufstieg(gps: list, hoehe: list, a_ms: float | None = None, b_ms: float | None = None,
             lifte: list | None = None) -> tuple[dict | None, float]:
    """(Aufstieg, Hoehenmeter bergab) im Fenster [a_ms, b_ms] ohne `lifte` ([(von_ms, bis_ms)]); (None, 0) ohne Hoehe."""
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in (gps or [])
           if len(p) >= 3 and p[1] is not None and p[2] is not None and math.isfinite(p[1]) and math.isfinite(p[2])
           and not (p[1] == 0 and p[2] == 0)
           and (a_ms is None or p[0] >= a_ms) and (b_ms is None or p[0] <= b_ms)]
    if len(pts) < 2 or not hoehe or len(hoehe) < 2:
        return None, 0.0
    p = np.asarray(pts, dtype=float)
    hh = np.asarray(hoehe, dtype=float)
    t = p[:, 0]
    if hh[-1, 0] < t[0] or hh[0, 0] > t[-1]:
        return None, 0.0
    h = np.interp(t, hh[:, 0], hh[:, 1])
    x = np.radians(p[:, 2] - p[0, 2]) * 6371000.0 * math.cos(math.radians(float(p[:, 1].mean())))
    y = np.radians(p[:, 1] - p[0, 1]) * 6371000.0
    ts = t / 1000.0
    geht = in_bewegung(ts, x, y)
    dt = np.diff(ts, prepend=ts[0])
    dt = np.where(dt > 10.0, 0.0, dt)               # Luecken in der Spur sind keine Gehzeit
    weg = np.hypot(np.diff(x, prepend=x[0]), np.diff(y, prepend=y[0]))
    frei = np.ones(t.size, dtype=bool)
    for a, b in lifte or []:
        frei &= ~((t >= a) & (t <= b))
    d = np.diff(np.r_[0, frei.astype(int), 0])
    hm = ab = zeit = strecke = 0.0
    anzahl = 0
    for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
        for i, j, dh in beine(geglaettet(ts[a:b], h[a:b])):
            if dh < 0:
                ab -= dh
                continue
            s = slice(a + i + 1, a + j + 1)
            hm += dh
            anzahl += dh >= AUFSTIEG_MIN_HM
            zeit += float(dt[s][geht[s]].sum())
            strecke += float(weg[s][geht[s]].sum())
    return {"hm": int(round(hm)), "zeit_s": int(round(zeit)), "weg_m": int(round(strecke)),
            "hm_h": int(round(hm / zeit * 3600.0)) if zeit >= HM_H_AB_S else None, "anzahl": int(anzahl)}, ab


def setzen(sess, result) -> bool:
    """Wie schwung_006.setzen, dazu metrics["aufstieg"] und der ganze Abstieg in metrics["hoehe"]["ab"]."""
    if not _setzen_006(sess, result):
        return False
    from ... import gelaende, storage
    m = json.loads(result.metrics_json or "{}") or {}
    m.pop("aufstieg", None)
    try:
        hoehe, _info = gelaende.fuer_session(sess)
        if hoehe:
            auf, ab = aufstieg(storage.load_gps(sess.session_uuid), hoehe, sess.trim_start_ms, sess.trim_end_ms,
                               [(li["t_start_ms"], li["t_end_ms"]) for li in m.get("lifte") or []])
            if auf:
                m["aufstieg"] = auf
                if m.get("hoehe"):
                    m["hoehe"]["ab"] = int(round(ab))
    except Exception:  # noqa: BLE001 — der Aufstieg darf die Auswertung nie verhindern
        import logging
        logging.getLogger(__name__).exception("Aufstieg nicht berechnet")
    result.metrics_json = json.dumps(m)
    return True
