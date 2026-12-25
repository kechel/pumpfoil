"""Letzte Stufe der Auswertung, Fassung 003 — NUR Seilspringen (jump_rope), Nutzerwunsch, Jans OK 26.12.2026.

Beim Seilspringen steht man auf der Stelle: die Laeufe kommen nicht aus der Spur, sondern allein aus der Beschleunigung am
Handgelenk (drinnen gibt es gar kein GPS). Diese Stufe laeuft als letzte (Schnittstelle wie pumpgleit) und ERSETZT, was der
Kern an Laeufen gefunden hat:

* Achse/Einheit: timebase + skala wie der Kern, dann gleichmaessig HZ. Laeuft der Sensor am Blockanfang erst spaeter an, zieht
  die Achse die Werte des Blocks auseinander (Abstand > DEHNUNG x Median) — sie werden mit dem Median-Abstand ab Blockanfang
  neu gelegt, sonst stimmt der Takt nicht. Wo der Rest fehlt, ist eine Luecke, und eine Luecke trennt.
* Serie = Betrag der Beschleunigung weicht im Mittel ueber FENSTER_S um mehr als AKTIV_G von 1 g ab; Unterbrechungen unter
  PAUSE_S gehoeren dazu.
* Spruenge = Gipfel der Hauptachse (Bandpass BAND_HZ) im Takt der Serie; Takt = Verzoegerung mit der besten
  Selbstaehnlichkeit (kuerzeste, die mindestens OKTAVE des Besten erreicht — sonst zaehlte jeder zweite Sprung).
* ab MIN_SPRUENGE (3) Spruengen und Selbstaehnlichkeit >= MIN_R zaehlt es als Serie, darunter als Versuch (Wunsch des
  Melders); unrhythmische laengere Bewegung (Seil aufheben, entwirren) zaehlt nicht.

Grenzen: ein Doppelsprung (zwei Seildurchschlaege) zaehlt als EIN Sprung. Schwellen an der ersten Aufnahme gewaehlt (ein
Fahrer, Wear, 25 Hz), ohne mitgezaehlte Wahrheit: Gipfel, Phase und Dauer x Takt liegen dort bei den langen Serien 0-3 Spruenge
auseinander.

Gespeichert: segments_json = Serien in Lauf-Form (Strecke/Tempo 0, `spruenge`, `takt_min`) — nur mit Spur, weil aeltere Apps bei
Laeufen ohne Spur abstuerzen koennten; metrics["seil"] = Summen + `liste` (dieselben Serien, auch ohne Spur). is_pumpfoil = False:
zaehlt nicht in Pumpfoil-Summen, Rekorde, Bestenlisten und bekommt keinen Spot.
"""
from __future__ import annotations

import json

import numpy as np

from .pumpgleit_002 import ohne_pumps

VERSION = "seil-1"
BESCHREIBUNG = {
    "de": "Seilspringen allein aus der Beschleunigung: Serien, Sprünge, Takt; unter 3 Sprüngen ein Versuch. Kein GPS nötig.",
    "en": "Rope skipping from the acceleration alone: streaks, jumps, rhythm; fewer than 3 jumps is an attempt. No GPS needed.",
}
AENDERUNGEN = {
    "de": "Neue Sportart Seilspringen: Serien, Sprünge und Takt aus der Beschleunigung.",
    "en": "New sport rope skipping: streaks, jumps and rhythm from the acceleration.",
}

HZ = 25.0
MIN_HZ = 15.0            # darunter ist ein Takt bis 5 Hz nicht mehr sicher messbar
DEHNUNG = 1.25
LUECKE_S = 0.3
FENSTER_S = 0.5
AKTIV_G = 0.35
PAUSE_S = 0.6
MIN_SERIE_S = 0.4
BAND_HZ = (0.9, 6.0)
TAKT_S = (0.2, 1.05)     # 57 bis 300 Spruenge je Minute
OKTAVE = 0.8
MIN_R = 0.3
MIN_SPRUENGE = 3
ENDE_MS = 7 * 86_400_000    # „bis zum Schluss" fuer die Achse
GIPFEL_G = 0.25


def achse_entzerren(t_s: np.ndarray, block: float = DEHNUNG) -> np.ndarray:
    """Gedehnte Abschnitte (Sensor lief erst spaeter an) mit dem ueblichen Abstand ab ihrem Beginn neu legen."""
    t = np.asarray(t_s, float).copy()
    if t.size < 3:
        return t
    dt = np.diff(t)
    med = float(np.median(dt))
    weit = np.r_[dt > block * med, False]
    kanten = np.flatnonzero(np.diff(np.r_[0, weit.astype(int), 0]))
    for a, b in zip(kanten[::2], kanten[1::2]):
        if b - a >= 5 and dt[a:b].max() < 3 * med:      # gleichmaessig gedehnt, keine einzelne Luecke
            t[a:b] = t[a] + med * np.arange(b - a)
    return t


def stuecke(t_s: np.ndarray, g: np.ndarray):
    """(t, xyz) gleichmaessig mit HZ je zusammenhaengendem Stueck; hoehere Raten werden vorher gemittelt."""
    if t_s.size < 10:
        return
    schnitt = np.flatnonzero(np.diff(t_s) > LUECKE_S) + 1
    for t, x in zip(np.split(t_s, schnitt), np.split(g, schnitt)):
        if t.size < 10 or t[-1] - t[0] < MIN_SERIE_S:
            continue
        n = int(round((t.size - 1) / (t[-1] - t[0]) / HZ))
        if n > 1:
            kern = np.ones(n) / n
            x = np.stack([np.convolve(np.pad(x[:, i], n, mode="edge"), kern, "same")[n:-n] for i in range(3)], 1)
        neu = np.arange(t[0], t[-1], 1.0 / HZ)
        yield neu, np.stack([np.interp(neu, t, x[:, i]) for i in range(3)], 1)


def _band(x: np.ndarray) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt
    sos = butter(3, BAND_HZ, "band", fs=HZ, output="sos")
    return sosfiltfilt(sos, x, axis=0, padlen=min(30, x.shape[0] - 1))


def takt(x: np.ndarray) -> tuple[float, float] | None:
    """(Abstand der Spruenge in s, Selbstaehnlichkeit 0-1) aus den drei Achsen zusammen."""
    x = x - x.mean(0)
    n = x.shape[0]
    a, b = int(round(TAKT_S[0] * HZ)), min(int(round(TAKT_S[1] * HZ)), n - 6)
    if b - a < 3:
        return None
    r = np.zeros(b + 2)
    for lag in range(a - 1, b + 1):
        p, q = x[:n - lag], x[lag:]
        r[lag] = (p * q).sum() / max(np.sqrt((p ** 2).sum() * (q ** 2).sum()), 1e-9)
    gipfel = [k for k in range(a, b) if r[k] >= r[k - 1] and r[k] > r[k + 1]]
    if not gipfel:
        return None
    best = max(r[k] for k in gipfel)
    if best <= 0:
        return None
    k = next(k for k in gipfel if r[k] >= OKTAVE * best)
    nenner = r[k - 1] - 2 * r[k] + r[k + 1]
    fein = 0.5 * (r[k - 1] - r[k + 1]) / nenner if nenner < 0 else 0.0     # Scheitel zwischen zwei Abtastwerten
    return (k + fein) / HZ, float(r[k])


def serien(t_s: np.ndarray, g: np.ndarray) -> tuple[list[dict], int]:
    """(Serien [{von_s, bis_s, spruenge, takt_min, r}], Zahl der Versuche unter MIN_SPRUENGE) aus Zeiten (s) und Achsen (g)."""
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
            p, _ = find_peaks(np.r_[0.0, h, 0.0], distance=abstand, prominence=GIPFEL_G)
            n_spr = len(p)
            if tk and n_spr >= 2 and (b - a - (p[-1] - p[0])) / HZ < 0.5 * tk[0]:
                n_spr -= 1              # Gipfel an BEIDEN Raendern: zwei halbe Spruenge, ein ganzer
            if n_spr < MIN_SPRUENGE:
                versuche += 1 if n_spr else 0
            elif tk and tk[1] >= MIN_R:
                out.append({"von_s": float(t[a]), "bis_s": float(t[b - 1]), "spruenge": int(n_spr),
                            "takt_min": round(60.0 * (len(p) - 1) / (float(p[-1] - p[0]) / HZ), 1), "r": round(tk[1], 2)})
    return out, versuche


def zusammenfassung(liste: list[dict], versuche: int) -> dict:
    n = sum(s["spruenge"] for s in liste)
    zeit = sum(s["duration_s"] for s in liste)
    meiste = max(range(len(liste)), key=lambda i: liste[i]["spruenge"]) if liste else None
    # Takt ueber alle Serien: gewichtet mit den Abstaenden, damit kurze Serien nicht mehr zaehlen als lange
    ab = sum(s["spruenge"] - 1 for s in liste)
    dauer = sum((s["spruenge"] - 1) * 60.0 / s["takt_min"] for s in liste)
    return {"v": VERSION, "serien": len(liste), "versuche": versuche, "spruenge": n, "zeit_s": round(zeit, 1),
            "takt_min": round(60.0 * ab / dauer, 1) if dauer > 0 else None,
            "max_spruenge": liste[meiste]["spruenge"] if liste else None, "max_lauf": meiste, "liste": liste}


def _puls(puls: list, a_ms: int, b_ms: int) -> dict:
    """Ø und Hoechstwert waehrend der Serie; None ohne Werte (z. B. solange die Uhr noch keine Position hatte)."""
    w = [v for t, v in puls if a_ms <= t <= b_ms]
    return {"hr_avg": int(round(sum(w) / len(w))) if w else None, "hr_max": int(max(w)) if w else None}


def _lauf(s: dict, trim_ms: int, zeiten: np.ndarray | None, puls: list) -> dict:
    a, b = int(round(s["von_s"] * 1000)), int(round(s["bis_s"] * 1000))
    z = {"art": "seil", "t_start_ms": a - trim_ms, "t_end_ms": b - trim_ms, "t_start_session_ms": a, "t_end_session_ms": b,
         "duration_s": round((b - a) / 1000.0, 1), "distance_m": 0.0, "avg_speed_mps": 0.0, "max_speed_mps": 0.0,
         "pumps": None, "pump_idx": [], "glides": [], "avg_pump_hz": None, "longest_glide_s": None,
         "spruenge": s["spruenge"], "takt_min": s["takt_min"], "r": s["r"],
         **_puls(puls, a, b)}
    if zeiten is not None and len(zeiten) >= 2:
        i0 = int(np.clip(np.searchsorted(zeiten, a - trim_ms, side="right") - 1, 0, len(zeiten) - 2))
        i1 = int(np.clip(np.searchsorted(zeiten, b - trim_ms), i0 + 1, len(zeiten) - 1))
        z["i_start"], z["i_end"] = i0, i1
    return z


def _achse(s, accel):
    """Zeitachse der Beschleunigung OHNE Bezug auf das GPS: die gemeinsame Achse endet mit der letzten Position, und drinnen
    gibt es keine (oder sie bricht ab). Nur wenn die Bloecke keine Startzeiten haben, hilft das GPS bei der Rate."""
    from ... import storage
    from .. import analyse_ausschluss, timebase as T
    u = s.session_uuid
    kw = dict(chunk_counts=T._accel_chunk_counts(u), t0_by_index=T.accel_t0(s), t1_by_index=T.accel_t1(s),
              trim_start_ms=s.trim_start_ms, trim_end_ms=s.trim_end_ms if s.trim_end_ms is not None else ENDE_MS,
              excluded_ranges=analyse_ausschluss(s), accel_luecken=storage.accel_luecken(u), uuid=u)
    tb = T.build_timebase([], accel, s.accel_scale, s.accel_hz, **kw)
    if tb.source == "exact_chunks":
        return tb
    gps = storage.load_gps(u)
    return T.build_timebase(gps, accel, s.accel_scale, s.accel_hz, **kw) if gps else tb


def rechnen_session(s, n_spur: int) -> dict | None:
    """metrics["seil"] einer Session; None = keine brauchbare Beschleunigung."""
    from ... import storage
    from .. import skala
    from ..pumpgleit import track_zeiten
    accel = storage.load_accel(s.session_uuid)
    if accel.shape[0] < 50:
        return None
    tb = _achse(s, accel)
    t = np.asarray(tb.t_accel_ms, float) / 1000.0
    if t.size < 50 or 1.0 / float(np.median(np.diff(t))) < MIN_HZ:
        return None
    # Einheit aus der GANZEN Aufnahme (wie im Kern), nicht aus dem Zuschnitt
    g = np.asarray(tb.accel, float) / float(skala.fuer_session(s, accel))
    roh, versuche = serien(t, g)
    zeiten = track_zeiten(s, n_spur) if n_spur >= 2 else None
    puls = [(p[0], p[4]) for p in storage.load_gps(s.session_uuid) if len(p) > 4 and p[4]]
    return zusammenfassung([_lauf(x, int(s.trim_start_ms or 0), zeiten, puls) for x in roh], versuche)


def stufe(s, result, rechnen: bool = True) -> bool:
    if result is None:
        return False
    ohne_pumps(result)
    track = json.loads(result.track_geojson or "null") or {}
    n_spur = len((track.get("geometry") or {}).get("coordinates") or [])
    seil = rechnen_session(s, n_spur)
    liste = (seil or {}).get("liste") or []
    laeufe = [x for x in liste if "i_start" in x]
    m = json.loads(result.metrics_json or "{}") or {}
    m["seil"] = seil
    m["num_segments"] = len(liste)
    m["longest_segment_s"] = max((x["duration_s"] for x in liste), default=0.0)
    m["farthest_segment_m"] = 0.0
    m["is_pumpfoil"] = False
    m["avg_speed_mps"] = None
    for k in ("fremdkraft_laeufe", "pumpfoil_per_light", "pumpfoil_per_versuche", "gps_frozen"):   # Stehen ist hier normal
        m.pop(k, None)
    result.metrics_json = json.dumps(m)
    result.segments_json = json.dumps(laeufe)
    result.sensitivity_json = None                  # die Empfindlichkeit gilt nur fuers Foilen
    result.start_attempts_json = json.dumps([])
    result.num_runs = len(liste)
    result.foiling_time_s = round(sum(x["duration_s"] for x in liste), 1)
    result.foiling_distance_m = 0.0
    result.max_speed_mps = 0.0
    result.best_distance_m = result.best_speed_mps = 0.0
    result.best_distance_idx = result.best_speed_idx = None
    result.best_duration_s = m["longest_segment_s"]
    result.best_duration_idx = max(range(len(liste)), key=lambda i: liste[i]["duration_s"]) if liste else None
    result.lauf_start_at = result.lauf_ende_at = None
    result.hr_foil_json = result.hr_by_min_json = None
    result.sprint_json = None
    result.sprint_100m_mps = result.sprint_200m_mps = result.sprint_300m_mps = result.sprint_60s_mps = 0.0
    result.track_preview = None                     # Zittern auf der Stelle, kein Streckenbild
    s.is_pumpfoil = False
    return True
