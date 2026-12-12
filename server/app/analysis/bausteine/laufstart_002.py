"""Laufstart, Fassung 002 — NUR Downwind (Foil), Jans OK 12.12.2026.

Anlass: Rueckmeldung eines Downwind-Fahrers (11.12.2026): „Anything under 100m could be considered a failed paddle-up".
Beim Downwind paddelt man sich auf eine Welle und verbindet dann Welle um Welle, oft kilometerweit; ein „Lauf" unter
100 m ist ein Paddle-up, der nicht gehalten hat. Bestand 12.12.2026: 81 von 263 Downwind-Laeufen waren kuerzer.

Fassung 001 (Laufstart bis zum Losfahren zurueckziehen) unveraendert, danach:
- Laeufe mit weniger als `MIN_LAUF_M` Strecke fallen aus den Laeufen heraus (Foil-Zeit/-Strecke, Lauf-Zahl ohne sie).
- Sie stehen in `metrics["fehlstarts_kurz"]` (Strecke, Dauer, Zeit) und zaehlen weiter als Paddle-up-VERSUCH: die
  Versuchszaehlung (startversuche bzw. attempts-Preset, ab ~8 km/h fuer >= 2 s) findet sie selbst, nur eben nicht mehr
  als Lauf — so sinkt die Paddle-up-Quote (Laeufe / Versuche) um genau diese Fehlstarts.
"""
from __future__ import annotations

from ..laufstart import *  # noqa: F401,F403 — Fassung 001
from ..laufstart import verlaengern as _verlaengern_001

VERSION = "laufstart-2"
MIN_LAUF_M = 100.0

BESCHREIBUNG = {
    "de": "Laufstart bis zum Losfahren zurückgezogen; Läufe unter 100 m zählen nicht als Lauf, nur als Paddle-up-Versuch.",
    "en": "Run start pulled back to setting off; runs under 100 m do not count as a run, only as a paddle-up attempt.",
}
AENDERUNGEN = {
    "de": "Läufe unter 100 m gelten als gescheiterter Paddle-up: sie zählen als Versuch, nicht mehr als Lauf.",
    "en": "Runs under 100 m count as a failed paddle-up: they count as an attempt, no longer as a run.",
}


def verlaengern(res: dict, session) -> dict:
    """Wie Fassung 001, danach Laeufe unter MIN_LAUF_M als gescheiterte Paddle-ups aussortieren."""
    res = _verlaengern_001(res, session)
    segs = res.get("segments") or []
    bleiben = [g for g in segs if float(g.get("distance_m") or 0.0) >= MIN_LAUF_M]
    if len(bleiben) == len(segs):
        return res
    kurz = [g for g in segs if float(g.get("distance_m") or 0.0) < MIN_LAUF_M]
    res["segments"] = bleiben
    res["foiling_time_s"] = round(sum(float(x.get("duration_s") or 0) for x in bleiben), 1)
    res["foiling_distance_m"] = round(float(sum(x.get("distance_m") or 0 for x in bleiben)), 1)
    m = res.setdefault("metrics", {})
    m["num_segments"] = len(bleiben)
    m["fehlstarts_kurz"] = [{
        "t_start_ms": g.get("t_start_ms"), "t_start_session_ms": g.get("t_start_session_ms"),
        "strecke_m": round(float(g.get("distance_m") or 0.0), 1), "dauer_s": round(float(g.get("duration_s") or 0.0), 1),
    } for g in kurz]
    m["fehlstart_min_m"] = MIN_LAUF_M
    return res
