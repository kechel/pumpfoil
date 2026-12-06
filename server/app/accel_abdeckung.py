"""Beschleunigung: Rate, wenn der Sensor laeuft, und Anteil der Fahrt mit Daten (06.12.2026, nur ANZEIGE).

Anlass: ein Nutzer mit einer Wear-OS-Uhr sah „~5 Hz" und hielt den Sensor fuer kaputt. Tatsaechlich lieferte die Uhr
volle 25-26 Hz, pausierte den Sensor aber immer wieder fuer Minuten (Energiesparen). Die eine Durchschnittszahl
(Werte / Dauer) mischt beides. Jan: „waere vielleicht auch besser wenn wir das anders anzeigen, z.b. als 25Hz/70%
wobei die 70% der anteil der on-foil strecken mit voller rate darstellen wuerden".

Grundlage sind die Startzeiten der Datenbloecke (`accel/<n>.t0`, s. storage.load_accel_t0) und ihre Groesse. Die Rate
„wenn er laeuft" ist das 90. Perzentil der Rate je Block (Werte / Abstand zum naechsten Block) — Bloecke ohne Pause
liegen dort, Bloecke vor einer Pause darunter. Jeder Block deckt ab seinem Start Werte / Rate ab; der Anteil ist die
abgedeckte Zeit innerhalb der Laeufe (Zeit auf dem Foil) durch deren Gesamtdauer, ohne Laeufe die ganze Aufnahme.
Rechnet nichts an der Auswertung, liest nur Dateien. Ohne Startzeiten (Altbestand, FIT-Import) -> None.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from . import storage

BYTES_JE_WERT = 6          # int16 x/y/z (storage.save_accel_chunk)
MIN_BLOECKE = 3
HZ_MAX = 400.0


def _bloecke(uuid: str) -> list[tuple[float, int]]:
    d = storage.session_dir(uuid) / "accel"
    if not d.exists():
        return []
    t0 = storage.load_accel_t0(uuid)
    out = []
    for i, t in t0.items():
        f = d / f"{i}.bin"
        try:
            n = f.stat().st_size // BYTES_JE_WERT
        except OSError:
            continue
        if n > 0:
            out.append((float(t), n))
    out.sort()
    return out


def _vereinigung(iv: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _ueberlapp(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> float:
    s, i, j = 0.0, 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if hi > lo:
            s += hi - lo
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return s


def berechnen(uuid: str, laeufe_ms: list[tuple[float, float]] | None) -> dict | None:
    """-> {"hz": Rate wenn der Sensor laeuft, "anteil": 0..1 der Zeit auf dem Foil mit Daten} oder None."""
    bl = _bloecke(uuid)
    if len(bl) < MIN_BLOECKE:
        return None
    t = np.array([b[0] for b in bl])
    n = np.array([b[1] for b in bl], dtype=float)
    dt = np.diff(t) / 1000.0
    ok = dt > 0
    if ok.sum() < MIN_BLOECKE - 1:
        return None
    raten = n[:-1][ok] / dt[ok]
    hz = float(np.percentile(raten, 90))
    if not (0 < hz <= HZ_MAX):
        return None
    ende = np.minimum(t + n / hz * 1000.0, np.append(t[1:], np.inf))
    gedeckt = _vereinigung(list(zip(t.tolist(), ende.tolist())))
    fenster = _vereinigung([(float(a), float(b)) for a, b in (laeufe_ms or []) if a is not None and b is not None])
    if not fenster:
        fenster = [(float(t[0]), float(ende[-1]))]
    gesamt = sum(b - a for a, b in fenster)
    if gesamt <= 0:
        return None
    return {"hz": round(hz, 1), "anteil": round(min(1.0, _ueberlapp(gedeckt, fenster) / gesamt), 3)}


@lru_cache(maxsize=512)
def gecacht(uuid: str, stand: str, laeufe: tuple[tuple[float, float], ...]) -> dict | None:
    """Wie berechnen, je (Session, Auswertungsstand) einmal je Prozess."""
    return berechnen(uuid, list(laeufe))
