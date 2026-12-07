"""Schwuenge / Carves, Fassung 004 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 07.12.2026.

Fassung 003 (schwung_003.py, unveraendert importiert) zaehlt Hoehenmeter nur, wo die Datei eine Hoehe hat (FIT-Importe).
Einzige Aenderung: die Hoehe kommt aus app/gelaende.py — aus der Datei (metrics.hoehe.quelle "datei", wie bisher), sonst
aus dem Gelaendemodell Copernicus DEM GLO-30 (quelle "gelaende"). Gleiche Hysterese (3 m), gleiche Felder.

Fehlt eine noetige Kachel, gibt es keine Hoehenmeter und `metrics.hoehe_fehlt` = {grund, kacheln, modell} sagt warum
(nie eine teilweise Hoehe; Gruende in app/gelaende.py). `metrics.hoehe` behaelt genau die Form aus 003 — die Apps im
Feld lesen sie so.

Gemessen 07.12.2026 an Jans sechs Garmin-Aufnahmen (dieselben Abfahrten, Barometer gegen Gelaende): Hoehenmeter bergab
7628 m (Barometer) gegen 7857 m (Gelaende), +3 % (je Aufnahme +1 bis +4 %).
"""
from __future__ import annotations

import json

from .schwung_003 import *  # noqa: F401,F403 — alle Funktionen und Schwellen der Fassung 003
from .schwung_003 import _laeufe, lastreihe, zustaendig

BESCHREIBUNG = {
    "de": "Schwünge/Carves aus dem GPS mit Last je Schwung; Höhenmeter je Abfahrt aus der Datei (Barometer), sonst aus "
          "dem Geländemodell Copernicus DEM GLO-30.",
    "en": "Turns/carves from GPS with load per turn; vertical metres per run from the file (barometer), otherwise from "
          "the Copernicus DEM GLO-30 terrain model.",
}
AENDERUNGEN = {
    "de": "Höhenmeter jetzt auch für Aufnahmen ohne eigene Höhe (Handy, Uhr-Apps), aus dem Geländemodell; die Quelle "
          "steht dabei.",
    "en": "Vertical metres now also for recordings without their own altitude (phone, watch apps), from the terrain "
          "model; the source is shown.",
}


def setzen(sess, result) -> bool:
    """Wie schwung_003.setzen, Hoehe ueber app/gelaende.fuer_session (Datei, sonst Gelaendemodell)."""
    if result is None or not zustaendig(getattr(sess, "sport_class", None)):
        return False
    from ... import gelaende, storage
    try:
        segs = json.loads(result.segments_json or "[]")
    except ValueError:
        segs = []
    if not isinstance(segs, list):
        segs = []
    try:
        sens = json.loads(result.sensitivity_json) if result.sensitivity_json else None
    except ValueError:
        sens = None
    trim = int(sess.trim_start_ms or 0)
    gps = storage.load_gps(sess.session_uuid)
    last = lastreihe(sess) if gps else None
    try:
        hoehe, info = gelaende.fuer_session(sess)
    except Exception as e:  # noqa: BLE001 — Hoehe darf die Schwuenge nie verhindern
        hoehe, info = None, {"grund": "fehler", "text": type(e).__name__}
    segs, summen = _laeufe(gps, segs, trim, last, hoehe)
    result.segments_json = json.dumps(segs)
    if isinstance(sens, dict):
        for p in sens.values():
            if isinstance(p, dict) and isinstance(p.get("segments"), list):
                _laeufe(gps, p["segments"], trim, last, hoehe)
        result.sensitivity_json = json.dumps(sens)
    try:
        m = json.loads(result.metrics_json or "{}") or {}
    except ValueError:
        m = {}
    m["schwuenge"] = summen["schwuenge"]
    m.pop("hoehe_fehlt", None)
    if summen["hoehe"]:
        h = summen["hoehe"]
        h["quelle"] = info.get("quelle") or "datei"
        if h["quelle"] == "gelaende":
            h["modell"] = info.get("modell")
        m["hoehe"] = h
    else:
        m.pop("hoehe", None)
        if info.get("grund"):
            m["hoehe_fehlt"] = info
    result.metrics_json = json.dumps(m)
    return True
