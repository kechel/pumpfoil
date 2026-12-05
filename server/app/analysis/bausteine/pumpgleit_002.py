"""Pump-/Gleit-Stufe, Fassung 002 — NUR Ski/Snowboard alpin (Gruppe schnee): Pumps und Gleitphasen AUS. Jans OK 05.12.2026.

Jan, 05.12.2026: „Pumperkennung kann ganz abgeschaltet werden natuerlich bei Alpine."

Fassung 001 (analysis/pumpgleit/, pg-1) ist fuer Schnee ohnehin nicht zustaendig (`zustaendig()`: Sportart nicht in
SPORTARTEN) und leert nur die pg-Felder. Die ALTE Pumpzaehlung im Kern (`find_pumps_cadence` je Lauf, Gleiten = Luecke
zwischen zwei Pumps, Pump-Kadenz je Trackpunkt) laeuft dort aber fuer jede Aufnahme mit Beschleunigung — am Hang zaehlt
sie Schwuenge, Bodenwellen und Armbewegungen als „Pumps" (Jans Snowboard-Abfahrt: 800 Pumps, laengstes „Gleiten" 1,9 s).
Diese Stufe laeuft als letzte der Auswertung und entfernt fuer den Rechenweg, der sie eintraegt, ALLES Pump-/Gleit-
Bezogene, damit es nirgends mehr auftaucht (Kacheln, Lauftabelle, Karte, Rekorde, Statistik):

* analysis_results: pump_count, avg_cadence_hz, max_pump_hz, best_glide_s/_idx, accel_windows_json (Pump-Spektren)
  -> None; pg-Felder wie in Fassung 001 geleert.
* je Lauf (segments_json und jedes Preset in sensitivity_json): pumps, avg/max/min_pump_hz, pumps_per_min,
  t_to_first_pump_s, dist_per_pump_m, num_glides, avg/longest_glide_s -> None, pump_idx/glides -> [].
* metrics_json: avg/max/min_pump_hz, gleit_s entfernt; track_geojson.properties.pump_hz entfernt.

Die Beschleunigung selbst bleibt (Last je Schwung, schwung_002). Gibt wie 001 True zurueck, wenn es etwas zu speichern
gibt.
"""
from __future__ import annotations

import json

from ..pumpgleit import _leeren as _pg_leeren

VERSION = "pumpgleit-aus-002"
BESCHREIBUNG = {
    "de": "Keine Pumps und Gleitphasen: alle Pump-/Gleit-Werte werden aus der Auswertung entfernt.",
    "en": "No pumps or glides: all pump/glide values are removed from the analysis.",
}
AENDERUNGEN = {
    "de": "Pumps, Pump-Takt und Gleitphasen entfallen fuer Ski/Snowboard (die alte Zaehlung erkannte Schwuenge als Pumps).",
    "en": "Pumps, pump cadence and glides are dropped for ski/snowboard (the old count mistook turns for pumps).",
}

LAUF_NONE = ("pumps", "avg_pump_hz", "max_pump_hz", "min_pump_hz", "pumps_per_min", "t_to_first_pump_s",
             "dist_per_pump_m", "num_glides", "avg_glide_s", "longest_glide_s")
LAUF_LEER = ("pump_idx", "glides")
METRICS_WEG = ("avg_pump_hz", "max_pump_hz", "min_pump_hz", "gleit_s")


def _laeufe_leeren(segs: list) -> list:
    for g in segs:
        if not isinstance(g, dict):
            continue
        for k in LAUF_NONE:
            if k in g:
                g[k] = None
        for k in LAUF_LEER:
            if k in g:
                g[k] = []
        for k in [k for k in g if k.startswith("pg_")]:
            g.pop(k)
    return segs


def _json(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def ohne_pumps(result) -> None:
    """Alle Pump-/Gleit-Werte aus einem Ergebnis entfernen (s. Modulkopf)."""
    _pg_leeren(result)
    result.pump_count = None
    result.avg_cadence_hz = None
    result.max_pump_hz = None
    result.best_glide_s = None
    result.best_glide_idx = None
    result.accel_windows_json = None
    segs = _json(result.segments_json)
    if isinstance(segs, list):
        result.segments_json = json.dumps(_laeufe_leeren(segs))
    sens = _json(result.sensitivity_json)
    if isinstance(sens, dict):
        for p in sens.values():
            if isinstance(p, dict):
                if isinstance(p.get("segments"), list):
                    _laeufe_leeren(p["segments"])
                for k in ("pump_count", "avg_cadence_hz", "best_glide_s", "best_glide_idx", "pg_pump_count",
                          "pg_avg_cadence_hz", "pg_best_glide_s", "pg_best_glide_idx"):
                    if k in p:
                        p[k] = None
        result.sensitivity_json = json.dumps(sens)
    m = _json(result.metrics_json)
    if isinstance(m, dict):
        for k in METRICS_WEG:
            m.pop(k, None)
        result.metrics_json = json.dumps(m)
    tg = _json(result.track_geojson)
    if isinstance(tg, dict) and isinstance(tg.get("properties"), dict) and "pump_hz" in tg["properties"]:
        tg["properties"].pop("pump_hz")
        result.track_geojson = json.dumps(tg)
    if hasattr(result, "tempo_hist_json"):
        result.tempo_hist_json = None   # Gleiten geaendert -> Tempo-Verteilung neu (analysis/tempo_hist.py)


def stufe(s, result, rechnen: bool = True) -> bool:
    if result is None:
        return False
    ohne_pumps(result)
    return True
