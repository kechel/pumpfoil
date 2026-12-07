"""Lauferkennung v2, Fassung 004 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 07.12.2026.

Fassung 003 (detect_v2_003.py, unveraendert importiert) erkennt Lifte auch an der Hoehe — aber nur, wo die Aufnahme eine
Hoehe hat (hoehe.json aus FIT-Dateien). Handy-Recorder und die eigenen Uhr-Apps speichern keine; dort blieb nur die
Geometrie (Schlepplifte zaehlten als Abfahrt).

Einzige Aenderung: die Hoehe kommt aus app/gelaende.py — aus der Datei, wenn sie eine hat (wie bisher), sonst aus dem
Gelaendemodell Copernicus DEM GLO-30 (freigegebene Kacheln mit Pruefsumme; ohne Kachel keine Hoehe, dann rechnet die
Geometrie wie in 003). Alle Regeln und Schwellen bleiben die aus 003. Gemessen 07.12.2026 an Jans Garmin-Aufnahmen:
Gelaende minus Barometer im Mittel -5 bis +8 m (Barometer-Eichung), Streuung 2-7 m — fuer die Lift-Regel (>= 20 Hm bei
>= 0,25 m/s ueber 30 s) reicht das.
"""
from __future__ import annotations

import json

from .detect_v2_003 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 003
from .detect_v2_003 import build_timebase_for_session, detect_v2, v1

ALGO_VERSION = "v2-windows-1-schnee-004"

BESCHREIBUNG = {
    "de": "Lauferkennung v2 fuer Schnee: Despike gegen Rohwerte, Liftfahrten (Geometrie, Hoehe aus Datei oder "
          "Gelaendemodell, Stillstand im Lift) als eigene Abschnitte statt Fahrten.",
    "en": "Run detection v2 for snow: despike against raw values, lift rides (geometry, altitude from the file or a "
          "terrain model, stops on the lift) as separate sections instead of runs.",
}
AENDERUNGEN = {
    "de": "Aufnahmen ohne eigene Hoehe (Handy, Uhr-Apps) bekommen sie aus dem Gelaendemodell Copernicus DEM GLO-30 — "
          "damit werden Lifte (auch Schlepplifte) dort ebenfalls an der Hoehe erkannt.",
    "en": "Recordings without their own altitude (phone, watch apps) get it from the Copernicus DEM GLO-30 terrain "
          "model, so lifts (drag lifts too) are detected by altitude there as well.",
}


def analyze_session_v2(session, *, gps=None, accel=None, rebase: bool = True,
                       judge_fremdkraft: bool = True, **preset) -> dict:
    """Wie detect_v2_003.analyze_session_v2, Hoehe ueber app/gelaende.fuer_session (Datei, sonst Gelaendemodell)."""
    tb = build_timebase_for_session(session, gps=gps, accel=accel)
    keep = []
    try:
        for item in (json.loads(session.fremdkraft_keep) if getattr(session, "fremdkraft_keep", None) else []):
            a, b = int(item[0]), int(item[1])
            if b > a:
                keep.append((a, b))
    except (ValueError, TypeError, IndexError):
        keep = []
    _band, _spitze = v1.grenzen_fuer(getattr(session, "sport_class", None))
    preset.setdefault("max_foil_speed", _band)
    preset.setdefault("run_max_kmh", _spitze)
    hoehe = None
    try:
        from ... import gelaende
        hoehe, _info = gelaende.fuer_session(session)
    except Exception:  # noqa: BLE001 — ohne Hoehe rechnet die Geometrie wie in Fassung 002
        hoehe = None
    res = detect_v2(tb, gps_hz=session.gps_hz or 1, keep_windows=keep or None, session_id=getattr(session, "id", None),
                    judge_fremdkraft=judge_fremdkraft, hoehe=hoehe, **preset)
    res["algo_version"] = ALGO_VERSION
    for seg in res["segments"]:
        seg["t_start_session_ms"] = int(seg["t_start_ms"])
        seg["t_end_session_ms"] = int(seg["t_end_ms"])
    if rebase and tb.window_start_ms:
        off = int(tb.window_start_ms)
        for seg in res["segments"]:
            seg["t_start_ms"] = int(seg["t_start_ms"]) - off
            seg["t_end_ms"] = int(seg["t_end_ms"]) - off
    res["timebase"] = tb
    return res
