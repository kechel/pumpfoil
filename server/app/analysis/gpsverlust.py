"""GPS verloren, Geraet rechnet weiter: solche Punkte sind keine Messung (31.12.2026).

Anlass: Nutzer-Meldung zu einer Wing-Aufnahme mit dem Handy — 45 bzw. 48 km/h Hoechsttempo, gemessen waren rund 25. Nach
dem Sturz (Einschlag in der Beschleunigung, danach Ruhe) hatte das Handy im Wasser keinen Empfang, rechnete aber sieben
Sekunden mit gleichem Tempo und gleichem Kurs geradeaus weiter. Die gemeldete Ungenauigkeit stieg dabei von 5 auf 277 m.
Die Lauf-Verlaengerung (`gps._extend_ends_forward`) sieht nur das Tempo und nahm das Stueck in den Lauf.
`gps._repair_deadreckoning` kappt so etwas nur, wenn die Spur landwaerts vom Start endet.

Zwei getrennte Fragen, beide aus der vom Geraet GEMELDETEN Guete (Feld 6 hAcc in m, Feld 7 Tempo-Ungenauigkeit in m/s,
nur iPhone), immer im Vergleich zum selben Lauf — nie absolut, ein Handy in der Tasche meldet dauerhaft 14 m:

1. TEMPO: ein Punkt, dessen Guete weggebrochen ist (`verloren`), setzt kein Hoechsttempo. Er bleibt im Lauf.
2. LAUFENDE: gekuerzt wird nur, wenn die Guete bis zum Laufende wegbricht UND ein zweiter Beleg dazukommt:
   a) die Beschleunigung wird im selben Moment ruhig (Geraet im Wasser), oder
   b) das Geraet rechnet nachweislich nur weiter: mindestens drei gleich lange, gleich gerichtete Schritte in Folge bei
      weggebrochener Tempo-Guete (nur iPhone; dort in 97 % der Faelle auch ruhig, in 1 % bewegt — gemessen an 568 Laeufen).
      Noetig fuer Handys in der Tasche beim Wingen, wo die Bewegung schon vor dem Sturz klein ist.
   Schlechte Guete allein reicht nicht: bei Uhren am Handgelenk faehrt in rund einem Viertel solcher Stuecke der Fahrer
   weiter, und gleiche Schritte allein auch nicht (Suunto glaettet so, Wear in 18 % mit weiter bewegtem Arm).

Geraete ohne echte Guete (Garmin meldet nur Stufen 1-4, viele Importe gar nichts) bleiben unveraendert. Garmin haelt nach
dem Untertauchen das letzte gemessene Tempo, falsche Hoechstwerte entstehen dort nicht.
"""
from __future__ import annotations

import logging
import math

import numpy as np

log = logging.getLogger(__name__)

VERSION = 1

BASIS_PERZENTIL = 25      # uebliche Guete des Laufs = unteres Viertel (der schlechte Schwanz soll sie nicht anheben)
BASIS_VORLAUF = 10        # so viele Punkte vor dem Lauf zaehlen mit (kurze Laeufe bestehen sonst nur aus dem Schwanz)
HACC_MIN_M = 15.0         # wie gps.MAX_HACC: darueber gilt eine Position als unbrauchbar
HACC_FAKTOR = 2.0
HACC_KLEIN_M = 8.0        # gute Empfaenger (2 m): 12 m sind dort schon Verlust, obwohl unter 15 — dafuer strengerer Faktor
HACC_KLEIN_FAKTOR = 3.0
SACC_MIN_MPS = 2.5
SACC_FAKTOR = 2.0
RAND_FAKTOR = 1.5         # Beginn des Wegbrechens: ab hier rueckwaerts bis zum letzten guten Punkt
RUHE_FAKTOR = 0.4         # Bewegung im Schwanz unter 40 % der Bewegung davor = Geraet liegt im Wasser
VOR_S = 12.0              # Vergleichszeit vor dem Verlust
GLEICH_MPS = 0.15         # zwei Schritte (als Geschwindigkeitsvektor) gelten als gleich
GLEICH_SCHRITTE = 3       # so viele gleiche Schritte in Folge = nur weitergerechnet
MIN_WERTE_HACC = 4        # weniger verschiedene Werte = Platzhalter oder Guetestufen, keine Messung


def _spalte(samples: list, k: int) -> np.ndarray:
    a = np.array([float(p[k]) if len(p) > k and p[k] is not None else np.nan for p in samples], dtype=float)
    a[~(a > 0)] = np.nan
    return a


def _perzentil(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return float(np.percentile(a, BASIS_PERZENTIL)) if a.size else float("nan")


def guete(hacc: np.ndarray, sacc: np.ndarray, i0: int, i1: int) -> tuple[np.ndarray, np.ndarray]:
    """(verloren, angeschlagen) je Punkt i0..i1. verloren = Tempo/Position keine Messung mehr; angeschlagen = deutlich
    schlechter als in diesem Lauf ueblich (nur um den Beginn des Verlusts zu finden)."""
    v = slice(max(0, i0 - BASIS_VORLAUF), i1 + 1)
    h0, s0 = _perzentil(hacc[v]), _perzentil(sacc[v])
    h, s = hacc[i0:i1 + 1], sacc[i0:i1 + 1]
    with np.errstate(invalid="ignore"):
        verloren = (((h > HACC_MIN_M) & (h > HACC_FAKTOR * h0)) | ((h > HACC_KLEIN_M) & (h > HACC_KLEIN_FAKTOR * h0))
                    | ((s > SACC_MIN_MPS) & (s > SACC_FAKTOR * s0)))
        angeschlagen = verloren | (h > RAND_FAKTOR * h0) | (s > RAND_FAKTOR * s0)
    return verloren, angeschlagen


def bewegung_je_s(accel, hz: float, echt=None) -> np.ndarray | None:
    """Streuung des Beschleunigungsbetrags je Sekunde (Rohwerte, Einheit egal — es zaehlt nur das Verhaeltnis)."""
    if accel is None or getattr(accel, "shape", (0,))[0] == 0 or not hz or hz <= 0:
        return None
    m = np.linalg.norm(np.asarray(accel, dtype=np.float64), axis=1)
    b = (np.arange(m.size) / hz).astype(int)
    if echt is not None and len(echt) == m.size:
        m, b = m[echt], b[echt]
    if not m.size:
        return None
    n = int(b.max()) + 1
    c = np.bincount(b, minlength=n)
    with np.errstate(all="ignore"):
        mu = np.bincount(b, m, n) / c
        sd = np.sqrt(np.maximum(np.bincount(b, m * m, n) / c - mu * mu, 0.0))
    sd[c < 4] = np.nan
    return sd


def ruhe_beginn(sd: np.ndarray | None, t: np.ndarray, i0: int, j: int, i1: int) -> int | None:
    """Letzter Punkt vor der Ruhe: ab hier bleibt die Bewegung bis zum Laufende unter RUHE_FAKTOR x der Bewegung vor dem
    letzten guten Punkt j. None = wird nicht ruhig. So faellt nur weg, was die Beschleunigung belegt — auch wenn die
    Guete schon frueher schlechter wurde und der Fahrer noch weiterfuhr."""
    if sd is None:
        return None
    s = lambda a, b: sd[max(int(a // 1000), 0):max(int(b // 1000) + 1, 0)]  # noqa: E731
    vor = s(max(float(t[i0]), float(t[j]) - VOR_S * 1000), float(t[j]) - 1000)
    vor = vor[np.isfinite(vor)]
    if vor.size < 3 or not float(np.median(vor)) > 0:
        return None
    grenze = RUHE_FAKTOR * float(np.median(vor))

    def ruhig(a, b):
        x = s(a, b)
        x = x[np.isfinite(x)]
        return x.size > 0 and float(np.median(x)) < grenze

    for k in range(j, i1):
        a = float(t[k]) + 1000.0          # die Sekunde des Sturzes selbst zaehlt nicht
        if ruhig(a, min(a + 2000.0, float(t[i1]))) and ruhig(a, float(t[i1])):
            return k
    return None


def weitergerechnet(g: list, sacc: np.ndarray, s0: float, a: int, b: int) -> bool:
    """Punkte a..b: mind. GLEICH_SCHRITTE gleiche Schritte in Folge, am Ende mit weggebrochener Tempo-Guete?"""
    if not np.isfinite(s0) or b - a < GLEICH_SCHRITTE:
        return False
    folge, vorher = 1, None
    for i in range(a + 1, b + 1):
        p, q = g[i - 1], g[i]
        dt = (q[0] - p[0]) / 1000.0
        if dt <= 0 or None in (p[1], p[2], q[1], q[2]):
            folge, vorher = 1, None
            continue
        k = 111320.0 / dt
        schritt = ((q[2] - p[2]) * k * math.cos(math.radians(p[1])), (q[1] - p[1]) * k)
        gleich = (vorher is not None and math.hypot(*schritt) > 1.0
                  and math.hypot(schritt[0] - vorher[0], schritt[1] - vorher[1]) < GLEICH_MPS)
        folge = folge + 1 if gleich else 1
        vorher = schritt
        if folge >= GLEICH_SCHRITTE and sacc[i] > SACC_FAKTOR * s0 and sacc[i] > SACC_MIN_MPS:
            return True
    return False


def ende_kuerzen(t, verloren, angeschlagen, i0: int, i1: int, sd, g=None, sacc=None, s0=float("nan")) -> int:
    """Index des neuen letzten Punkts, wenn der Lauf mit einem GPS-Verlust im Wasser endet — sonst i1."""
    j = i1
    while j > i0 and angeschlagen[j - i0]:
        j -= 1
    if i1 - j < 2 or not verloren[j + 1 - i0:].any():
        return i1
    k = ruhe_beginn(sd, t, i0, j, i1)
    if k is None and g is not None and weitergerechnet(g, sacc, s0, j, i1):
        k = j
    return i1 if k is None or i1 - k < 2 else k


def anwenden(res: dict, session, gps_samples: list, accel, accel_hz: float, accel_echt=None, min_segment_s=None) -> dict:
    """Laeufe nach den beiden Regeln oben berichtigen. `gps_samples`, `accel` und `t_start_ms` der Laeufe liegen auf
    derselben Achse (nach Zuschnitt). Fehler lassen das Ergebnis unveraendert."""
    try:
        return _anwenden(res, session, gps_samples, accel, accel_hz, accel_echt, min_segment_s)
    except Exception:  # noqa: BLE001 — darf die Analyse nie kosten
        log.exception("gpsverlust: Session %s unveraendert", getattr(session, "id", "?"))
        return res


def _anwenden(res, session, g, accel, accel_hz, accel_echt, min_segment_s):
    from . import gps as v1
    from .detect_v2 import _clean_speed

    segs = res.get("segments") or []
    if not segs or len(g) < 5:
        return res
    hacc, sacc = v1.hacc_platzhalter_weg(_spalte(g, 5)), _spalte(g, 6)
    if np.unique(hacc[np.isfinite(hacc)]).size < MIN_WERTE_HACC or np.nanmax(hacc) <= HACC_KLEIN_M:
        return res
    t = np.array([float(x[0]) for x in g])
    daten = None      # Tempo/Schritte erst rechnen, wenn ein Lauf betroffen ist
    sd = False
    min_s = float(min_segment_s if min_segment_s is not None else v1.MIN_SEGMENT_S)
    out, weg, gekuerzt, tempo, minus_s = [], 0, 0, 0, 0.0
    for s in segs:
        ii = np.flatnonzero((t >= float(s["t_start_ms"]) - 5) & (t <= float(s["t_end_ms"]) + 5))
        if ii.size < 3:
            out.append(s)
            continue
        i0, i1 = int(ii[0]), int(ii[-1])
        verloren, angeschlagen = guete(hacc, sacc, i0, i1)
        if not verloren.any():
            out.append(s)
            continue
        if daten is None:
            daten = _tempo(v1, _clean_speed, g, t, session.gps_hz or 1)
        if sd is False:
            sd = bewegung_je_s(accel, accel_hz, accel_echt)
        lat, lon, step, speeds = daten
        s0 = _perzentil(sacc[max(0, i0 - BASIS_VORLAUF):i1 + 1])
        j = ende_kuerzen(t, verloren, angeschlagen, i0, i1, sd, g, sacc, s0)
        s = dict(s)
        if j < i1:
            minus_s += (t[i1] - t[j]) / 1000.0
            if (t[j] - t[i0]) / 1000.0 < min_s:
                weg += 1          # ohne das weitergerechnete Stueck war es kein Lauf
                continue
            _neues_ende(v1, s, g, t, lat, lon, step, speeds, i0, i1, j)
            gekuerzt += 1
        gut = np.zeros(t.size, dtype=bool)
        gut[i0:j + 1] = ~verloren[:j + 1 - i0]
        if _tempo_nur_gemessen(s, speeds, gut):
            tempo += 1
        out.append(s)
    if not (weg or gekuerzt or tempo):
        return res
    res["segments"] = out
    _summen(res, out)
    res.setdefault("metrics", {})["gps_verlust"] = {
        "version": VERSION, "gekuerzt": gekuerzt, "entfallen": weg, "tempo": tempo, "minus_s": round(minus_s, 1)}
    return res


def _tempo(v1, clean, g, t, hz):
    lat = np.array([float(x[1]) if x[1] is not None else np.nan for x in g])
    lon = np.array([float(x[2]) if x[2] is not None else np.nan for x in g])
    lat, lon = v1._fill_invalid_coords(lat, lon)
    lat, lon = v1._repair_spikes(lat, lon, t)
    step, v_pos = v1.plausible_steps(lat, lon, t, hz)
    roh = np.array([float(x[3]) if len(x) > 3 and x[3] is not None else np.nan for x in g])
    speed = clean(np.where(np.isnan(roh), v_pos, roh), hz)
    return lat, lon, step, {"1": speed, "3": v1._running_median(speed, max(int(round(v1.SMOOTH_WINDOW_S * hz)), 1)),
                            "5": v1._running_median(speed, max(int(round(5 * hz)), 1))}


def _neues_ende(v1, s, g, t, lat, lon, step, speeds, i0, i1, j):
    """Lauf endet am Punkt j. i_start/i_end und t_*_session_ms behalten ihren Bezug."""
    alt_ende = int(s["t_end_ms"])
    f = v1._seg_fields(i0, j + 1, t, step, speeds)
    beginn = {k: s[k] for k in ("t_start_ms", "i_start")}
    s.update(f)
    s.update(beginn)
    # Der Beginn kann zwischen zwei Punkten liegen (exakter Aufsprung): Dauer ab dort
    s["duration_s"] = round((float(t[j]) - float(s["t_start_ms"])) / 1000.0, 1)
    s["t_end_ms"] = int(t[j])
    s["i_end"] = int(s["i_start"]) + (j - i0)
    if "t_end_session_ms" in s:
        s["t_end_session_ms"] = int(s["t_end_session_ms"]) - (alt_ende - int(t[j]))
    s["end_pt"] = [round(float(lon[j]), 6), round(float(lat[j]), 6)]
    s["gps_verlust_s"] = round((float(t[i1]) - float(t[j])) / 1000.0, 1)      # mitschreiben, nicht still verwerfen


def _tempo_nur_gemessen(s, speeds, gut) -> bool:
    """Hoechstwerte des Laufs nur aus gemessenen Punkten — nur nach unten, sonst bleibt alles, wie es war."""
    if gut.sum() < 2:
        return False
    neu = False
    for feld, w in (("max_speed_mps", "3"), ("max_1s", "1"), ("max_3s", "3"), ("max_5s", "5")):
        wert = round(float(np.nanmax(speeds[w][gut])), 2)
        if s.get(feld) is not None and wert < float(s[feld]) - 0.005:
            s[feld] = wert
            neu = True
    return neu


def _summen(res, segs):
    res["foiling_time_s"] = round(sum(float(x.get("duration_s") or 0) for x in segs), 1)
    res["foiling_distance_m"] = round(float(sum(x.get("distance_m") or 0 for x in segs)), 1)
    res["max_speed_mps"] = round(max((float(x.get("max_speed_mps") or 0) for x in segs), default=0.0), 2)
    m = res.setdefault("metrics", {})
    m["num_segments"] = len(segs)
    m["longest_segment_s"] = round(max((float(x["duration_s"]) for x in segs), default=0.0), 1)
    m["farthest_segment_m"] = round(max((float(x["distance_m"]) for x in segs), default=0.0), 1)
    if m.get("max_speed_5s_mps") is not None:
        m["max_speed_5s_mps"] = round(max((float(x.get("max_5s") or 0) for x in segs), default=0.0), 2) or None
