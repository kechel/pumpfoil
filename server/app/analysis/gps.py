"""GPS-basierte Foile-Erkennung (MVP).

State-Machine statt nacktem Speed-Threshold:
  Ein Sample gilt als "Kandidat foilend", wenn gleichzeitig
    - geglättete Geschwindigkeit >= ENTER_SPEED  (bzw. >= EXIT_SPEED zum Halten), und
    - die kurzfristige Speed-Varianz niedrig ist (CV < MAX_CV; Gleiten ist glatt,
      Paddeln/Anschieben choppy), und
    - die GPS-Genauigkeit brauchbar ist (h_acc <= MAX_HACC, falls vorhanden).
  Hysterese + Dwell: foilend wird man erst nach ENTER_DWELL_S anhaltender Kandidatur,
  und verlässt den Zustand erst nach EXIT_DWELL_S. Segmente < MIN_SEGMENT_S werden verworfen.

Alle Schwellen sind hier zentral als Konstanten — Tuning erfolgt mit echten Sessions.
"""
from __future__ import annotations

import math

import numpy as np

from .geo import haversine_m, step_distances_m

ALGO_VERSION = "gps-mvp-3"   # 3: Physik-Gate (Läufe >40 km/h verworfen, gated_runs in metrics)

# --- Tuning-Konstanten (m/s, s, Meter) ---
# Foilen passiert in einem charakteristischen Speed-Band (~8-25 km/h), meist mit
# abruptem Start/Ende. Wir gaten Kandidaten auf dieses Band: zu langsam = paddeln/
# im Wasser, zu schnell = vermutlich GPS-Ausreißer oder andere Fortbewegung.
# Physik: das größte Foil trägt erst ab ~10 km/h; darunter droppt es -> kein Foiling.
ENTER_SPEED = 2.8          # ~10 km/h: untere Schwelle für foile-Kandidat
EXIT_SPEED = 2.5           # ~9 km/h: darunter (gehalten) -> raus (Hysterese)
MAX_FOIL_SPEED = 7.0       # ~25 km/h: obere Bandgrenze (darüber kein Foile-Kandidat)
MAX_CV = 0.25             # max. Variationskoeffizient der Speed im Glättungsfenster
MAX_HACC = 15.0           # max. horizontale GPS-Ungenauigkeit in m (None = ignorieren)
SMOOTH_WINDOW_S = 3        # Median-Glättung der Geschwindigkeit
ENTER_DWELL_S = 3          # so lange Kandidat -> Zustand "foilend"
EXIT_DWELL_S = 3          # so lange kein Kandidat -> Zustand verlassen
MIN_SEGMENT_S = 5          # kürzere Foil-Segmente verwerfen
GAP_SPLIT_S = 15           # GPS-Lücke darüber = Dropout (Sturz/Schwimmen) -> Lauf endet hier
MOVE_FLOOR_MPS = 2.0       # gps_only: Mindest-Positionsbewegung fürs Foilen (~7 km/h)
MAX_STEP_M = 60.0         # Teleport-Ausreißer (GPS-Sprung) clampen
OUTLIER_STEP_M = 25.0     # 1-s-Schritt darüber (~>90 km/h) = GPS-Glitch -> reparieren
OUTLIER_SPEED_MPS = 25.0  # dasselbe als Tempo: gilt fuer JEDEN Punktabstand, nicht nur 1 s (plausible_steps)
MAX_GLITCH_PUNKTE = 10    # so viele Punkte am Stueck unplausibel -> Bezugspunkt war falsch, neu ansetzen
# Ein echter Lauf hält ~10-22 km/h; schnelles Gehen an Land nur ~7-8 km/h.
# Segmente mit zu niedrigem Ø-Speed sind keine echten Foil-Läufe -> verwerfen.
MIN_SEG_AVG_SPEED = 2.8   # ~10 km/h
GAP_FILL_S = 2            # ML-Maske: Lücken bis 2 s schließen (Gleit-Pausen)

# Per-User-Empfindlichkeit: übersteuert die 4 Erkennungs-Limits (leichte/langsame Fahrer, kurze
# Startversuche). Die Stufe des BESITZERS ist die maßgebliche Auswertung der Session — überall
# gleich, öffentlich wie privat: Community, Rekorde, Bestenlisten und Listen lesen dieselben
# kanonischen Spalten (`analysis_results.num_runs`/`segments_json`/`foiling_*`), und die sind mit
# genau diesem Preset gerechnet (analysis/__init__.py, `_preset_kw`). Es gibt keinen zweiten Lauf
# mit "normal".
#   Hier stand bis 01.09. das Gegenteil ("Community/Rekorde nutzen IMMER normal"). Das war seit
#   dem 08.07. falsch (Commit bbaa57c1 „gewähltes Preset ist die maßgebliche Analyse — überall,
#   auch öffentlich"), nur hat niemand den Kommentar mitgezogen. Nachgemessen am Bestand: bei 12
#   von 12 Sessions von Nutzern mit light/attempts sind die kanonischen Spalten identisch mit dem
#   Preset-Cache des Besitzers (`sensitivity_json[<stufe>]`) — also KEIN Normal-Ergebnis.
# Werte >= MOVE_FLOOR_MPS (2.0) halten, sonst greift der Positions-Floor.
SENSITIVITY_PRESETS: dict[str, dict[str, float]] = {
    "normal":   {"enter_speed": ENTER_SPEED, "exit_speed": EXIT_SPEED, "min_segment_s": MIN_SEGMENT_S, "min_seg_avg_speed": MIN_SEG_AVG_SPEED},
    "light":    {"enter_speed": 2.4, "exit_speed": 2.2, "min_segment_s": 3, "min_seg_avg_speed": 2.4},   # ~8,6 km/h, 3 s
    "attempts": {"enter_speed": 2.2, "exit_speed": 2.0, "min_segment_s": 2, "min_seg_avg_speed": 2.2},   # ~8 km/h, 2 s (auch Startversuche)
}
# Prinzip: ein START setzt voraus, dass man davor langsam/stehend war. Lagen zwischen
# zwei erkannten Läufen NIE ein echter Stopp (Speed blieb über NOSTOP_SPEED) und kein
# GPS-Dropout, ist es in Wahrheit EIN Lauf (Modell-Aussetzer) -> mergen, egal wie lang.
# 1.5 m/s (~5,4 km/h): darunter = echter Stopp (abgesunken/gestanden/gestürzt), darüber nur
# ein Soft-Moment/Touchdown zwischen Pumps (auf dem Foil hält man <5 km/h nicht). Trennt in
# Session A sauber die Soft-Moments (dip 1,9-2,7) von echten Stopps (dip ~0) -> 22 Läufe (Fahrer-
# Wahrheit) (Fall 2026-07-04-a); übrige Sessions regressionsgeprüft unverändert. War 2,8 = zu hoch (zerhackte Cruises).
NOSTOP_SPEED = 1.5
IMPULSE_BACK_S = 3        # Aufsprung-Impuls bis 3 s VOR dem erkannten Start suchen
IMPULSE_FWD_S = 2         # ... bis 2 s danach
SPEED_SPIKE_MPS = 2.5     # 1-s-Speed-Abweichung darüber (~9 km/h) = Glitch -> clampen
GLITCH_SPEED_MPS = 90.0 / 3.6   # darüber = sicher GPS-Glitch -> gegen Median ersetzen
# --- Mehrsekündige Doppler-Bursts abfangen (2026-07-04) ---------------------------------
# Befund: GPS-only-Sessions (Polar-Import) enthalten kurze (~3 s) Doppler-Bursts, die WEIT
# über der echten Fahrt liegen, aber UNTER GLITCH_SPEED (90) bleiben. Beispiele:
#   • Session A: sonst p99=18,6 km/h, aber Sek. 3390-3392 = 56/48/49 km/h. (Fall 2026-07-04-b)
#   • Session B: sonst ≤23 km/h, aber ein 3-s-Blip auf 30-33 km/h.
#   • Session #71  (Jan):   221-s-Test, 95 % Stillstand, 2-s-Start-Blip auf 29-30 km/h.
# Ein 3-s-Burst füllt das 3-s- UND 5-s-Median-Fenster -> der geglättete Max bleibt hoch und
# reißt das 30-km/h-Pumpfoil-Gate (unten) -> Session fälschlich als „kein Pumpfoil" aussortiert
# (+ falscher Topspeed-Rekord). Fix: gegen einen robusten 15-s-Median ersetzen, der gegen
# kurze (bis ~halbes Fenster) Bursts unempfindlich ist.
# Zwei Bedingungen, damit KEIN echter Lauf beschnitten wird (validiert über alle 381 Sessions):
#   1) mehr als BURST_MARGIN über dem 15-s-Median  (relativ: isolierter Ausreißer)
#   2) UND absolut über BURST_ABS_MIN (~28 km/h)    (schützt normale Foil-Läufe: ein 20-km/h-
#      Lauf in einer idle-lastigen Session hätte sonst allein über Median+Marge ausgelöst).
# Regressions-Check: nur Session A & Session B kippen korrekt auf pumpfoil=true; #71 (echter
# 2-s-Start-Glitch, keine echte Session) kippt korrekt auf false; sonst keine Klassifikations-
# Änderung, alle betroffenen Topspeeds nur nach unten (Glitch-Bereinigung).
# Kausaler Despike (Beschleunigung): ein Wert, der den Median der letzten Sekunden um mehr
# als SPIKE_JUMP übersteigt UND absolut hoch ist, ist ein physikalisch unmöglicher Sprung
# (GPS-Glitch). Wirkt auch am TRACK-ENDE, wo symmetrische Median-Filter durch Rand-Padding
# versagen — z. B. Session #426 (Jan): letzter Punkt springt 15->33 km/h (+18/s, normal p95 +4).
SPIKE_JUMP_MPS = 4.0            # ~14 km/h über dem Rückwärts-Median = unmöglich
SPIKE_ABS_MIN_MPS = 20.0 / 3.6  # nur oberhalb ~20 km/h prüfen (langsame Übergänge unangetastet)
SPIKE_TRAIL_WIN_S = 5
BURST_MARGIN_MPS = 5.0          # ~18 km/h über 15-s-Median …
BURST_ABS_MIN_MPS = 28.0 / 3.6  # … UND absolut über ~28 km/h (echte Pump-Läufe bleiben unberührt)
BURST_MEDIAN_WIN_S = 15
PUMPFOIL_GPS_MAX_MPS = 30.0 / 3.6   # OHNE Accel: geglätteter Max darüber = angetrieben = kein Pumpfoil
# Ende-Klassifikation: Sturz = abrupter Einbruch von "auf Foil" -> "im Wasser".
FALL_ONFOIL_MPS = 3.0     # ~11 km/h: am Lauf-Ende klar noch auf dem Foil
FALL_WATER_MPS = 1.7      # ~6 km/h: kurz danach praktisch im Wasser
FALL_LOOKAHEAD_S = 3      # Fenster nach dem Lauf-Ende für den Speed-Abfall


def _fill_invalid_coords(lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Ungültige GPS-Koordinaten (|lat|>90 oder |lon|>180 — z. B. der (180,180)-Sentinel
    korrupter Fixes) durch die nächstgelegene GÜLTIGE Nachbar-Koordinate ersetzen. Robust
    auch am ERSTEN/LETZTEN Punkt und bei mehreren aufeinanderfolgenden — was die Einzelpunkt-
    Logik von _repair_spikes nicht abdeckt. Ersetzung = gleiche Position wie Nachbar → Schritt 0
    (keine Falsch-Distanz) + sauberer Track/Karten-Bounds. Timestamps/Indizes bleiben erhalten."""
    lat = lat.copy(); lon = lon.copy()
    invalid = (np.abs(lat) > 90.0) | (np.abs(lon) > 180.0)
    valid_idx = np.where(~invalid)[0]
    if not invalid.any() or valid_idx.size == 0:
        return lat, lon
    for i in np.where(invalid)[0]:
        j = int(valid_idx[np.argmin(np.abs(valid_idx - i))])   # nächster gültiger Punkt
        lat[i] = lat[j]; lon[i] = lon[j]
    return lat, lon


def _repair_spikes(lat: np.ndarray, lon: np.ndarray, t_ms: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Einzelpunkt-GPS-Glitches glätten: springt ein Punkt weit von beiden Nachbarn weg,
    während die Nachbarn selbst nah beieinander liegen (raus-und-zurück), wird er durch
    die Mitte der Nachbarn ersetzt. So verschwinden Karten-Spikes + Falsch-Distanzen.
    Mit `t_ms` skalieren die Schwellen mit dem Punktabstand (Smart Recording, 2-8 s; Session A) — (Fall 2026-10-27-c)
    bei 1 s sind sie genau die alten 25 m."""
    lat = lat.copy(); lon = lon.copy()
    n = lat.size
    for i in range(1, n - 1):
        d_prev = float(haversine_m(lat[i - 1], lon[i - 1], lat[i], lon[i]))
        d_next = float(haversine_m(lat[i], lon[i], lat[i + 1], lon[i + 1]))
        d_skip = float(haversine_m(lat[i - 1], lon[i - 1], lat[i + 1], lon[i + 1]))
        if t_ms is None:
            g_prev = g_next = g_skip = OUTLIER_STEP_M
        else:
            g_prev = OUTLIER_STEP_M * max((t_ms[i] - t_ms[i - 1]) / 1000.0, 1.0)
            g_next = OUTLIER_STEP_M * max((t_ms[i + 1] - t_ms[i]) / 1000.0, 1.0)
            g_skip = OUTLIER_STEP_M / 2.0 * max((t_ms[i + 1] - t_ms[i - 1]) / 1000.0, 2.0)
        if d_prev > g_prev and d_next > g_next and d_skip < g_skip:
            lat[i] = (lat[i - 1] + lat[i + 1]) / 2.0
            lon[i] = (lon[i - 1] + lon[i + 1]) / 2.0
    return lat, lon


def plausible_steps(lat: np.ndarray, lon: np.ndarray, t_ms: np.ndarray, gps_hz: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Schrittdistanzen ohne GPS-Glitches, plus Tempo aus der Position je Punkt.

    Bis 26.10.2026 galt jeder Schritt ueber 25 m als Glitch und zaehlte 0 — gedacht fuer Punkte im
    Sekundentakt. Smart Recording (Garmin-FIT, Punkte alle 2-8 s) verlor so jeden schnellen Schritt:
    Session A (Wing) 8,3 von 28,1 km, obwohl Spur-Tempo und Doppler dort auf 1 % uebereinstimmen. (Fall 2026-10-26-h)
    Jetzt: unplausibel ist ein Punkt, der vom letzten GUTEN Punkt schneller als 25 m/s entfernt ist;
    er zaehlt nicht, und der naechste gute Punkt misst wieder vom letzten guten — die Strecke ueber
    den Glitch ist die Gerade dazwischen. Die Glitch-Punkte bekommen das Tempo dieser Geraden.
    Sind MAX_GLITCH_PUNKTE am Stueck unplausibel, war der Bezugspunkt selbst falsch: dort neu
    ansetzen, der Sprung zaehlt 0 (wie frueher).
    Nur bis GAP_SPLIT_S: eine laengere Luecke ist ein Aussetzer (Uhr unter Wasser, Pause, Auto) — die
    Gerade dorthin waere keine gefahrene Strecke. Dort gilt die alte Regel (bis 25 m zaehlt, sonst 0),
    sonst wuchs z. B. Session B (Pumpfoil, 1 Hz) im Probelauf von 3,4 auf 7,1 km."""
    import math
    n = lat.size
    step = np.zeros(n)
    v_pos = np.zeros(n)
    dt_min = 1.0 / max(gps_hz, 1)
    rad = math.radians
    def dist(a: int, b: int) -> float:
        p1, p2 = rad(lat[a]), rad(lat[b])
        h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(rad(lon[b] - lon[a]) / 2) ** 2
        return 2 * 6371000.0 * math.asin(math.sqrt(min(max(h, 0.0), 1.0)))
    g = 0
    schlecht = 0
    for i in range(1, n):
        d = dist(g, i)
        span = max((t_ms[i] - t_ms[g]) / 1000.0, dt_min)
        if span > GAP_SPLIT_S:
            if d <= OUTLIER_STEP_M:
                step[i] = d
                v_pos[i] = d / span
            g, schlecht = i, 0
            continue
        if d > OUTLIER_STEP_M and d / span > OUTLIER_SPEED_MPS:
            schlecht += 1
            if schlecht < MAX_GLITCH_PUNKTE:
                continue
            g, schlecht = i, 0          # neu ansetzen: Sprung zaehlt nicht
            continue
        step[i] = d
        v_pos[g + 1:i + 1] = d / span
        g, schlecht = i, 0
    return step, v_pos


def _running_median(x: np.ndarray, win: int) -> np.ndarray:
    if win <= 1 or x.size == 0:
        return x.astype(float)
    half = win // 2
    padded = np.pad(x.astype(float), half, mode="edge")
    out = np.empty_like(x, dtype=float)
    for i in range(x.size):
        out[i] = np.median(padded[i : i + win])
    return out


def _running_cv(speed: np.ndarray, win: int) -> np.ndarray:
    """Variationskoeffizient (std/mean) in gleitendem Fenster."""
    if speed.size == 0:
        return speed.astype(float)
    half = max(win // 2, 1)
    padded = np.pad(speed.astype(float), half, mode="edge")
    cv = np.empty_like(speed, dtype=float)
    for i in range(speed.size):
        w = padded[i : i + 2 * half + 1]
        m = w.mean()
        cv[i] = (w.std() / m) if m > 1e-6 else 999.0
    return cv


def _close_gaps(mask: np.ndarray, max_gap: int) -> np.ndarray:
    """Schließt False-Lücken bis max_gap, die zwischen True-Bereichen liegen."""
    if mask.size == 0:
        return mask
    out = mask.copy()
    i = 0
    n = out.size
    while i < n:
        if not out[i]:
            j = i
            while j < n and not out[j]:
                j += 1
            if 0 < i and j < n and (j - i) <= max_gap:
                out[i:j] = True
            i = j
        else:
            i += 1
    return out


def _heuristic_mask(speed_s, cv, quality_ok, gps_hz: int,
                    enter_speed: float = ENTER_SPEED, exit_speed: float = EXIT_SPEED,
                    max_foil: float = MAX_FOIL_SPEED, exit_dwell_s: float = EXIT_DWELL_S) -> np.ndarray:
    """GPS-State-Machine (Hysterese + Dwell) als Fallback, wenn kein ML-Modell da ist.
    `exit_dwell_s` nur fuer die Wind-Erkennung (windlauf.py) abweichend; Standard = bisher."""
    n = speed_s.size
    enter_dwell = max(int(round(ENTER_DWELL_S * gps_hz)), 1)
    exit_dwell = max(int(round(exit_dwell_s * gps_hz)), 1)
    mask = np.zeros(n, dtype=bool)
    foiling = False
    cand_streak = 0
    noncand_streak = 0
    for i in range(n):
        if not foiling:
            cand = enter_speed <= speed_s[i] <= max_foil and cv[i] < MAX_CV and quality_ok[i]
            cand_streak = cand_streak + 1 if cand else 0
            if cand_streak >= enter_dwell:
                foiling = True
                noncand_streak = 0
                mask[i - enter_dwell + 1 : i + 1] = True
        else:
            hold = exit_speed <= speed_s[i] <= max_foil and quality_ok[i]
            noncand_streak = 0 if hold else noncand_streak + 1
            if noncand_streak >= exit_dwell:
                foiling = False
                cand_streak = 0
            else:
                mask[i] = True
    return mask


FROST_MAX_S = 20.0          # laengster eingefrorener Abschnitt, der repariert wird
FROST_MIN_LUFTLINIE = 1.5   # darunter (m/s ueber die ganze Luecke) ist es ein echter Stopp -> nichts anfassen


BUENDEL_MIN_N = 4         # Punkte im Buendel (inkl. erstem nach der Luecke)
BUENDEL_MAX_DT_MS = 50    # Abstand innerhalb des Buendels
BUENDEL_SCHRITT_MS = 1000 # hoechstens 1 Punkt je Sekunde zurueckverteilen


def buendel_verteilen(samples: list) -> tuple[list, int]:
    """GPS-Buendel mit Zustellzeit statt Messzeit entzerren (18.11.2026, Jans OK; Befund Session A „140 m in 0:00"). (Fall 2026-11-18-c)

    Manche Wear-Uhren (v. a. OnePlus OWWE251/OPWWE251 ueber Health Services) liefern nach einer GPS-Stille alle
    zurueckgehaltenen Positionen auf einmal und stempeln sie mit der Zustellzeit: 19 Punkte in 25 ms, ein Lauf mit
    Strecke, aber 0 s Dauer. Ein Buendel (>= BUENDEL_MIN_N Punkte, je <= BUENDEL_MAX_DT_MS Abstand) wird rueckwaerts
    gleichmaessig in die Luecke davor verteilt (Abstand <= 1 s, der letzte Punkt behaelt seine Zeit). Positionen und
    Tempo bleiben, nur die Zeiten aendern sich; Reihenfolge und Indizes bleiben (Segmente zeigen per Index).
    Trockenlauf scripts/gps-buendel-trocken.py: 292 Wear-Sessions, 4 geaendert, Sprints unveraendert.
    -> (Samples, Zahl der Buendel)."""
    n = len(samples)
    if n < BUENDEL_MIN_N + 1:
        return samples, 0
    t = [float(p[0]) for p in samples]
    neu = None
    zahl = 0
    i = 1
    while i < n:
        j = i
        while j + 1 < n and t[j + 1] - t[j] <= BUENDEL_MAX_DT_MS:
            j += 1
        if j - i + 1 >= BUENDEL_MIN_N:
            if neu is None:
                neu = [list(p) for p in samples]
            k_n = j - i + 1
            schritt = min(BUENDEL_SCHRITT_MS, (t[j] - t[i - 1]) / k_n)
            for k in range(k_n):
                neu[i + k][0] = int(round(t[j] - (k_n - 1 - k) * schritt))
            zahl += 1
            i = j + 1
        else:
            i += 1
    return (neu if neu is not None else samples), zahl


def eingefroren_reparieren(samples: list) -> tuple[list, int]:
    """NOCH NICHT EINGEHAENGT (13.11.2026): Regression `scripts/v3/regression-eingefroren.py` — 145 Sessions betroffen,
    nur in detect_v2 eingehaengt aendern sich 7; v3 vermisst geaenderte Laeufe aber aus der UNreparierten Zeitachse
    (Min-Tempo 0,0). Richtig waere die Zeitachse selbst — die speist auch die v3-Merkmale -> eigene Pruefung, nach dem
    Event. Kurz eingefrorenes GPS reparieren (13.11.2026, Ground Truth Session A): mindestens 2 Fixe mit Doppler EXAKT 0 bei (Fall 2026-11-13-q)
    kaum Bewegung (< 2,5 m/s aus der Position), kurz davor Fahrt (Doppler >= 2 m/s), direkt danach ein Aufholsprung
    (Positions-Tempo >= 5 m/s und >= 1,5 x Doppler; bis zu 3 Fixe mit stehender Position duerfen davor liegen). Dazwischen liegen Fixe, die das Handy nicht gemessen, sondern
    wiederholt hat — sie sahen aus wie ein Stopp, trennten den Lauf und drueckten das Mindesttempo auf 0.

    Repariert statt geloescht (Indizes bleiben — Segmente zeigen per Index in den Track): zwischen dem letzten guten Fix
    VOR dem Abschnitt und dem Aufholfix werden die Positionen zeitlich gleichmaessig verteilt, das Tempo ist die
    Luftlinie ueber die Luecke. Liegt die Luftlinie unter FROST_MIN_LUFTLINIE, war es ein echter Stopp: nichts anfassen.
    Nur fuer Geraete MIT Doppler (sonst gibt es keine „exakt 0"-Werte). -> (Samples, Zahl reparierter Abschnitte)."""
    n = len(samples)
    if n < 6:
        return samples, 0

    def v(i):
        x = samples[i][3] if len(samples[i]) > 3 else None
        return None if x is None else float(x)

    def m(i, j):
        a, b = samples[i], samples[j]
        dla = math.radians(b[1] - a[1]); dlo = math.radians(b[2] - a[2]) * math.cos(math.radians(a[1]))
        return 6371000.0 * math.hypot(dla, dlo)

    def vpos(i):            # Tempo aus der Position zum vorigen Fix
        dt = (samples[i][0] - samples[i - 1][0]) / 1000.0
        return m(i - 1, i) / dt if dt > 0 else 0.0

    out, rep, i = None, 0, 1
    while i < n - 1:
        if v(i) != 0.0 or vpos(i) >= 2.5:
            i += 1
            continue
        j = i
        while j + 1 < n and v(j + 1) == 0.0 and vpos(j + 1) < 2.5:
            j += 1
        # Aufholfix: bis zu 3 Fixe nach dem 0-Block darf die POSITION noch stehen (dort hat `load_gps` das fehlende
        # Tempo oft schon aus den Nachbarn aufgefuellt — Session A: 2033/2034 s Doppler 3,6/5,2 bei stehender Position) (Fall 2026-11-13-r)
        k = j + 1
        while k < n and k - j <= 3 and vpos(k) < 2.5:
            k += 1
        ok = (j > i and k < n and (samples[k][0] - samples[i][0]) / 1000.0 <= FROST_MAX_S
              and vpos(k) >= 5.0 and vpos(k) >= 1.5 * (v(k) or 0.0))
        a = i - 1                                           # letzter guter Fix davor (kein Sprung, Fahrt)
        while ok and a > 0 and vpos(a) > 2.0 * max(v(a) or 0.0, 1.0) + 2.0 and i - a < 3:
            a -= 1
        ok = ok and (v(a) or 0.0) >= 2.0 and (samples[i][0] - samples[a][0]) / 1000.0 <= 3.0
        if ok:
            dt = (samples[k][0] - samples[a][0]) / 1000.0
            luft = m(a, k) / dt if dt > 0 else 0.0
            if luft >= FROST_MIN_LUFTLINIE:
                if out is None:
                    out = [list(x) for x in samples]
                pa, pk = samples[a], samples[k]
                for q in range(a + 1, k):
                    f = (samples[q][0] - pa[0]) / (pk[0] - pa[0])
                    out[q][1] = pa[1] + f * (pk[1] - pa[1])
                    out[q][2] = pa[2] + f * (pk[2] - pa[2])
                    if len(out[q]) > 3:
                        out[q][3] = luft
                rep += 1
        i = k + 1
    return (out if out is not None else samples), rep


def eingefrorene_ortung(samples: list) -> tuple[float, bool]:
    """Anteil der Fixes, deren Position EXAKT die des vorigen ist — und ob das nach einer
    eingefrorenen Ortung aussieht.

    Warum das ein eigener Befund ist: eine echte GNSS-Ortung misst jede Sekunde neu und zittert
    dabei um ein bis drei Meter, auch wenn man stillsteht. Wiederholt ein Geraet dagegen einen
    zwischengespeicherten Fix (Wear-Uhren tun das, wenn die eigene Ortung nicht laeuft und das
    Handy die Position liefert), kommen dieselben Koordinaten immer wieder — bei bester
    gemeldeter Genauigkeit. Dann sind Strecke, Tempo und Laeufe alle null, und dem Nutzer sieht
    es so aus, als haette die App nur seinen Puls aufgezeichnet. Genau so gemeldet am 03.09.

    Schwelle 60 %, gemessen an 225 Sessions (Wear + Handy, > 5 min): sie trifft 4 Sessions von
    3 Nutzern, ALLE mit null erkannten Laeufen — kein einziger Treffer auf eine Session mit
    Laeufen. Zum Vergleich: eine gesunde Wear-Session hat 1306 verschiedene Positionen auf 2702
    Fixes, eine eingefrorene 71 auf 2491, davon eine 625-mal hintereinander.
    """
    if len(samples) < 120:
        return 0.0, False
    gleich = sum(1 for i in range(1, len(samples))
                 if samples[i][1] == samples[i - 1][1] and samples[i][2] == samples[i - 1][2])
    anteil = gleich / (len(samples) - 1)
    return round(anteil, 3), anteil >= 0.60


# Ab so vielen exakt gleichen Genauigkeitswerten IN FOLGE gilt die Angabe als Platzhalter.
HACC_PLATZHALTER_MIN = 60


def hacc_platzhalter_weg(hacc: np.ndarray) -> np.ndarray:
    """Abschnitte, in denen die Genauigkeit ueber HACC_PLATZHALTER_MIN Fixes EXAKT gleich bleibt,
    auf NaN (= keine Angabe) setzen — das ist ein Platzhalter, keine Messung.

    Die Regel „konstant ueber die GANZE Aufnahme" reicht nicht mehr, seit Wear OS 1.2.40 die
    Quelle mitten in der Aufnahme wechseln kann. Belegt an Session A (OnePlus OPWWE251, (Fall 2026-10-14-d)
    14.10.2026): 15 min GPS aus Health Services mit echten 1-20 m, dann Rueckfall auf den
    LocationManager, der auf dieser Uhr fest 125,0 m meldet. Weil die Spalte als Ganzes schwankte,
    galt das 15-m-Gate fuer alle 2868 Platzhalter-Punkte -> 1 statt 11 Laeufe, obwohl die Uhr in
    jedem Lauf fast jede Sekunde einen glatten Punkt hatte.

    Warum 60 und nicht 20 wie live auf der Uhr: am Server stehen auch Handys mit kurz
    stehengebliebenen echten Werten (22,07 m x 24, 34,18 m x 30 — eine eingefrorene Ortung, die
    weiter ausgesiebt werden soll). Im ganzen Bestand (15.10.2026) haben nur zwei Sessions Folgen
    >= 60 ueber der Schwelle, beide mit 125,0 (Session A, B). Werte unter MAX_HACC aendern nichts.
    """
    out = np.array(hacc, dtype=float, copy=True)
    n = out.size
    i = 0
    while i < n:
        j = i
        while j + 1 < n and out[j + 1] == out[i]:
            j += 1
        if j - i + 1 >= HACC_PLATZHALTER_MIN and np.isfinite(out[i]):
            out[i:j + 1] = np.nan
        i = j + 1
    return out


def clean_speed_series(speed: np.ndarray, gps_hz: int, despike_roh: bool = False) -> np.ndarray:
    """Alle gemessenen GPS-Glitch-Regeln in EINER Funktion — die einzige Stelle, an der die
    Geschwindigkeit von Doppler-Muell befreit wird. v1 (analyze_gps) und v2 (detect_v2) rufen
    beide hier herein.

    **Warum eine gemeinsame Funktion:** v2 hatte die Kette nachgebaut und dabei zwei der vier
    Regeln vergessen (isolierter Despike + Endpunkt-Clamp), obwohl der Docstring dort
    „dieselben Regeln wie v1" behauptete. Da seit 01.08. ALLES ueber v2 laeuft, wirkte nur die
    schwaechere Kette. Gefunden am 03.09. an einer Polar-Session (Session A, Meldung des Nutzers (Fall 2026-08-01-u)
    „mein Import ist fehlgeschlagen"): das TCX enthielt Sekunden wie 0,0 / 42,9 / 15,8 km/h,
    v2 kam damit auf 31,5 km/h Max, die Session lag damit ueber dem 30-km/h-Tor der
    gps_only-Klassifikation und wurde als „kein Pumpfoil" aussortiert. Mit der vollen Kette
    sind es 22,2 km/h — passend zum 5-s-Max von 20,9 km/h der uebrigen Session.

    Reihenfolge ist bewusst genau die alte von v1 (Aendern verschiebt die Lauf-Erkennung):
      1. unmoegliche Werte (> GLITCH_SPEED) gegen den 15-s-Median,
      2. mehrsekuendige Doppler-Bursts (relativ UND absolut) gegen den 15-s-Median,
      3. isolierter Despike: Einzel-Peak ueber BEIDEN Nachbarn,
      4. Einzel-Sekunden-Ausreisser gegen den 5-s-Median, danach die beiden Endpunkte.
    Begruendung und Beispielsessions je Regel stehen am Konstanten-Block oben.
    """
    speed = np.array(speed, dtype=float)
    if speed.size == 0:
        return speed

    # 1) Unmögliche GPS-Spikes (auch mehrsekündige Bursts) gegen einen langen 15-s-Median
    # ersetzen -> echter Max-Speed bleibt erhalten (für die Pumpfoil-Klassifikation).
    over = speed > GLITCH_SPEED_MPS
    if over.any():
        med_long = _running_median(np.where(over, 0.0, speed), max(int(round(15 * gps_hz)), 1))
        speed = np.where(over, med_long, speed)

    # 2) Mehrsekündige Doppler-Bursts (unter GLITCH_SPEED) gegen den robusten 15-s-Median
    # ersetzen. Doppelbedingung (relativ + absolut) — Details/Beispiele/Regressions-Check
    # siehe Konstanten-Block oben (BURST_MARGIN_MPS / BURST_ABS_MIN_MPS, 2026-07-04).
    # Der 15-s-Median ist gegen kurze (≤ ~halbes Fenster) Bursts unempfindlich; echte
    # gehaltene Passagen heben ihn selbst mit an und werden daher NICHT beschnitten.
    med_burst = _running_median(speed, max(int(round(BURST_MEDIAN_WIN_S * gps_hz)), 1))
    burst = (speed > med_burst + BURST_MARGIN_MPS) & (speed > BURST_ABS_MIN_MPS)
    if burst.any():
        speed = np.where(burst, med_burst, speed)

    # 3) Isolierter Despike: ein einzelner Ausreißer, der ÜBER BEIDEN Nachbarn liegt
    # (>SPIKE_JUMP) und absolut hoch ist, ist ein GPS-Glitch (Beispiel #426 siehe oben).
    # Bewusst nur Einzel-Peaks — echte, gehaltene Pump-Anstiege (beide Nachbarn ebenfalls hoch)
    # bleiben unangetastet, damit sich die Lauf-Erkennung nicht verschiebt. Wirkt auch am Rand.
    n = speed.size
    if n >= 2:
        cleaned = speed.copy()
        for i in range(n):
            # despike_roh (24.10.2026, Befund „Despike-Kaskade", nur fuer den Regressions-Vergleich): linker Nachbar
            # ROH statt bereinigt — sonst zieht ein gehaltener Sprung auf > SPIKE_ABS_MIN den ganzen Abschnitt herunter.
            prev = (speed[i - 1] if despike_roh else cleaned[i - 1]) if i > 0 else speed[i + 1]
            nxt = speed[i + 1] if i < n - 1 else cleaned[i - 1]
            ref = prev if prev < nxt else nxt
            if speed[i] > ref + SPIKE_JUMP_MPS and speed[i] > SPIKE_ABS_MIN_MPS:
                cleaned[i] = ref
        speed = cleaned

    # 4) Einzel-Sekunden-Ausreißer (GPS-Doppler-Glitches) gegen lokalen Median clampen
    # -> keine Lone-Spike-Farbsegmente; saubere Basis für alle Glättungen.
    med5 = _running_median(speed, max(int(round(5 * gps_hz)), 1))
    spike = np.abs(speed - med5) > SPEED_SPIKE_MPS
    speed = np.where(spike, med5, speed)

    # Endpunkt-Spikes: der ERSTE/LETZTE Sample entgeht den Median-Filtern, weil das
    # Rand-Padding (mode="edge") den Wert in sein eigenes Fenster repliziert -> der
    # Median ist der Spike selbst, nichts wird geclamped. Ein Doppler-Spike am Track-
    # Rand setzt so fälschlich den Speed-Rekord (z.B. S555: 31,8 km/h auf dem letzten
    # Punkt, echter Lauf-Max ~20). Beide Enden explizit gegen den Median der Innen-
    # Nachbarn clampen (nur nach unten — echte gehaltene Rand-Speeds haben hohe Nachbarn).
    if speed.size >= 4:
        kk = min(max(int(round(4 * gps_hz)), 3), speed.size - 1)
        m0 = float(np.median(speed[1:1 + kk]))
        if speed[0] > m0 + SPEED_SPIKE_MPS:
            speed[0] = m0
        mN = float(np.median(speed[-1 - kk:-1]))
        if speed[-1] > mN + SPEED_SPIKE_MPS:
            speed[-1] = mN
    return speed


def analyze_gps(samples: list, gps_hz: int = 1, mask_override=None, impulse_times_ms=None,
                water_rings=None, enter_speed: float = ENTER_SPEED, exit_speed: float = EXIT_SPEED,
                min_segment_s: float = MIN_SEGMENT_S, min_seg_avg_speed: float = MIN_SEG_AVG_SPEED) -> dict:
    """samples: Liste von [t_ms, lat, lon, speed_mps, hr_bpm, h_acc_m].

    Gibt dict mit Kennzahlen, Segmenten und GeoJSON-Track zurück.

    enter_speed/exit_speed/min_segment_s/min_seg_avg_speed: per-User übersteuerbare
    Erkennungs-Limits (Default = Modul-Konstanten = Standard-Detektor). Nur für die
    PERSÖNLICHE Auswertung leichter/langsamer Fahrer gedacht (Community nutzt Default).
    """
    if len(samples) < 2:
        return {
            "algo_version": ALGO_VERSION,
            "total_distance_m": 0.0,
            "foiling_distance_m": 0.0,
            "foiling_time_s": 0.0,
            "max_speed_mps": 0.0,
            "track_geojson": _track_geojson([]),
            "segments": [],
        }

    arr = np.array([[s[0], s[1], s[2]] for s in samples], dtype=float)
    t_ms = arr[:, 0]
    lat = arr[:, 1]
    lon = arr[:, 2]
    speed_raw = np.array(
        [s[3] if len(s) > 3 and s[3] is not None else np.nan for s in samples],
        dtype=float,
    )
    hacc = np.array(
        [s[5] if len(s) > 5 and s[5] is not None else np.nan for s in samples],
        dtype=float,
    )
    hr = np.array(
        [s[4] if len(s) > 4 and s[4] is not None else np.nan for s in samples],
        dtype=float,
    )

    # GPS-Glitches reparieren (Spike raus-und-zurück), dann Schrittdistanzen + Clamp.
    # Einzelschritte über OUTLIER_STEP_M (~>90 km/h in 1 s) sind unmöglich (GPS-Catch-up
    # z. B. beim Reinfallen) -> zählen nicht zur Distanz.
    lat, lon = _fill_invalid_coords(lat, lon)   # (180,180)-Sentinels & Rand/Folge-Glitches
    lat, lon = _repair_spikes(lat, lon, t_ms)
    step, speed_from_pos = plausible_steps(lat, lon, t_ms, gps_hz)

    # Fehlende Speed aus Position/Zeit ableiten.
    dt = np.diff(t_ms, prepend=t_ms[0]) / 1000.0
    dt = np.where(dt <= 0, 1.0 / max(gps_hz, 1), dt)
    speed = np.where(np.isnan(speed_raw), speed_from_pos, speed_raw)

    speed = clean_speed_series(speed, gps_hz)

    win = max(int(round(SMOOTH_WINDOW_S * gps_hz)), 1)
    speed_s = _running_median(speed, win)
    speed5 = _running_median(speed, max(int(round(5 * gps_hz)), 1))
    cv = _running_cv(speed_s, win)
    # Aus der tatsächlichen Positionsbewegung abgeleitete Geschwindigkeit (geglättet).
    # Dient als Realitäts-Check gegen ein unzuverlässiges enhanced_speed-Feld
    # (z. B. beim Zurückschwimmen meldet die Uhr Tempo, obwohl man kaum vom Fleck kommt).
    pos_speed_s = _running_median(speed_from_pos, win)

    # Genauigkeits-Gate — aber nur, wenn die Angabe ueberhaupt eine Messung ist.
    #
    # Meldet ein Geraet ueber die GANZE Aufnahme denselben Wert, ist das kein Messwert, sondern
    # ein Platzhalter. Nachgewiesen am 19.09.2026 an Session A (Wear OS 1.2.29): 6926-mal (Fall 2026-09-19-j)
    # exakt 125,0 m, zwei Stunden lang, ohne jede Streuung — waehrend andere Wear-Uhren 3 bis
    # 25 m mit normaler Schwankung liefern. Das Gate verwarf damit 100 % der Punkte, es blieben
    # 0 Laeufe, und weil `max_speed_mps` aus den erkannten Laeufen gebildet wird, stand ueberall
    # 0,0 km/h — waehrend die Karte weiter aus den Rohpunkten einfaerbte. Genau so gemeldet
    # („no speed results, only different colors on the map").
    # Dieselben Punkte ohne das Gate: 20 Laeufe, 18,1 km/h, 1308 m Foil-Strecke.
    #
    # WARUM DAS NICHT BREIT WIRKT: ein konstanter Wert UNTER der Schwelle aendert nichts (er
    # passiert das Gate ohnehin) — und genau das sind die Garmins, die fest 4 melden. Gemessen an
    # den 800 juengsten Sessions: 451 variabel, 101 ohne Angabe, 56 konstant <= 15 m (alle
    # unveraendert), 3 konstant > 15 m. Nur diese drei aendern sich.
    #
    # Bewusst NICHT „Ausreisser ignorieren": eine Uhr, die zwischendurch ehrlich 80 m meldet,
    # soll weiterhin ausgesiebt werden. Nur die voellig unbewegte Spalte ist informationslos.
    hacc = hacc_platzhalter_weg(hacc)
    hacc_echt = hacc[~np.isnan(hacc)]
    hacc_konstant = hacc_echt.size > 0 and float(np.ptp(hacc_echt)) == 0.0
    if hacc_konstant:
        quality_ok = np.ones(len(samples), dtype=bool)
    else:
        quality_ok = np.isnan(hacc) | (hacc <= MAX_HACC)

    # Foiling-Maske: entweder vom ML-Modell (Override) oder aus der GPS-Heuristik.
    if mask_override is not None:
        mask = np.asarray(mask_override, dtype=bool)
        if mask.size != len(samples):
            m2 = np.zeros(len(samples), dtype=bool)
            nn = min(mask.size, len(samples))
            m2[:nn] = mask[:nn]
            mask = m2
        # Kurze Modell-Lücken schließen (Gleit-Pausen zerteilen keinen Lauf).
        mask = _close_gaps(mask, max(int(round(GAP_FILL_S * gps_hz)), 1))
    else:
        mask = _heuristic_mask(speed_s, cv, quality_ok, gps_hz, enter_speed, exit_speed)

    # Physischer Floor: unter EXIT_SPEED (~9 km/h) trägt kein Foil -> nie foilend,
    # auch wenn das Modell so sagt (entfernt Slow-Ränder/Near-Stops aus Läufen).
    mask = mask & (speed_s >= exit_speed)
    # GPS-Genauigkeit: bisher wurde quality_ok NUR in der Heuristik geprüft (_heuristic_mask), im
    # Modell-Pfad also nie — dabei ist eine unbrauchbare Position dort genauso wertlos. Befund
    # (Nutzer-Meldung, Session A): nach einem Sturz sprang die Position bei 20-24 m Ungenauigkeit, (Fall 2026-07-31-b)
    # ergab einen 9-Sekunden-"Lauf" mit 28,2 km/h und hielt damit den Community-Rekord. Über alle
    # 7246 Läufe betrifft die Grenze 6 Läufe in 5 Sessions, ALLE im Modell-Pfad.
    mask = mask & quality_ok
    # Echte Positionsbewegung verlangen (auch bei Accel): kein Vortrieb über Wasser =
    # nicht auf Foil. Schließt Phasen aus, in denen das Speed-Feld foilt, die GPS-Position
    # aber steht (Zurückschwimmen, Dropout, Pumpen auf der Stelle).
    mask = mask & (pos_speed_s >= MOVE_FLOOR_MPS)

    speeds = {"1": speed, "3": speed_s, "5": speed5}
    segments = _segments_from_mask(mask, t_ms, gps_hz, step, speeds, min_segment_s, min_seg_avg_speed)
    # Läufe ohne echten Stopp dazwischen zusammenführen (kein Fake-Start bei
    # kurzen Modell-Aussetzern mitten im Lauf).
    segments = _merge_no_stop(segments, speed_s, t_ms, step, speeds, gps_hz, pos_speed_s=pos_speed_s)

    # Lauf-Start exakt auf den Aufsprung-Accel-Impuls snappen (sub-sekundengenau,
    # generisch/ortsunabhängig). impulse_times_ms relativ zum Session-Start.
    if impulse_times_ms is not None and len(segments):
        segments = _snap_starts_to_impulses(segments, t_ms, step, speeds, np.asarray(impulse_times_ms, dtype=float))
    # Verpassten Aufsprung/Beschleunigung am Start nachholen (Speed schon im Foil-Band).
    segments = _extend_starts_back(segments, speed_s, t_ms, step, speeds, enter_speed)
    # Ruhiges Gleiten/Pumpen NACH dem Aufstehen nachholen: Ende vorwärts ziehen, solange
    # der Speed im Foil-Band bleibt (das Modell verliert bei langsamen/leichten Fahrern das
    # gleichmäßige On-Foil-Cruisen — Session A: 11 s erkannt, real ~40 s bei konstant ~11,5 km/h). (Fall 2026-07-28-b)
    segments = _extend_ends_forward(segments, speed_s, t_ms, step, speeds, exit_speed)
    # ZWEITER Merge-Durchgang: der erste lief VOR dem Verlängern der Ränder, da war die Lücke
    # zwischen zwei Läufen noch groß. Nach dem Verlängern stehen sie oft nur noch Sekunden
    # auseinander und sind in Wahrheit ein Lauf (Session A: 191 s + 81 s mit 4 s Aufsetzen dazwischen, (Fall 2026-07-31-c)
    # vom Fahrer und von Garmin Connect als EIN Lauf gesehen). Mergen ist idempotent, ein zweiter
    # Durchgang kann nichts kaputtmachen, was der erste schon entschieden hat.
    segments = _merge_no_stop(segments, speed_s, t_ms, step, speeds, gps_hz, pos_speed_s=pos_speed_s)
    # Dead-Reckoning-Drift am Ende verwerfen (Uhr untergetaucht) -> echtes Ende.
    segments = _repair_deadreckoning(segments, lat, lon, t_ms, step, speeds, gps_hz)
    segments = _trim_fall_tail(segments, lat, lon, t_ms, step, speeds, gps_hz)
    # Ground Truth: End-/Start-Marker müssen im Wasser liegen (OSM-Wasserfläche). Fängt
    # Drift ab, die der ortsunabhängige Prior nicht erwischt (Drift schräg zur Start-Achse).
    if water_rings:
        segments = _clip_ends_to_water(segments, lat, lon, water_rings, t_ms, step, speeds)

    # Physik-Gate: Läufe schneller als Pumpfoilen physikalisch hergibt, sind keine
    # (Motor/Auto/Kite/GPS-Sprung) — schnellster je gemessener echter Lauf: 28,6 km/h,
    # Grenze 40 mit Sicherheitsabstand (schnelle Mini-Foil-Experimente bleiben drin).
    # Bewusst NUR je Lauf, nie je Session (vergessene Stopp-Taste: echtes Foilen +
    # Auto-Heimfahrt -> nur die Heimfahrt-Läufe fallen weg). Verlieren ALLE Läufe das
    # Gate, kippt n_runs auf 0 und die Session sortiert sich regulär aus.
    segments, n_gated = _gate_implausible_runs(segments)

    # Maske aus den FINALEN Segmenten neu aufbauen -> Distanz/Metriken nur echte Läufe.
    mask = np.zeros(len(samples), dtype=bool)
    for seg in segments:
        mask[seg["i_start"] : seg["i_end"] + 1] = True

    # Lauf-Ende klassifizieren: Sturz vs. kontrollierter Stopp (GPS-Speed danach).
    for seg in segments:
        seg["end_type"], seg["end_decel_mps2"] = _classify_end(seg["i_end"], speed_s, _ende_step(step), gps_hz)

    # Start-/Ende-Punkt für die Karten-Marker. Start wird auf den exakten Aufsprung-
    # Zeitpunkt zwischen den GPS-Samples interpoliert (sonst auf das nächste Sample).
    for seg in segments:
        st = seg.pop("_start_t_exact", None)
        if st is None:
            st = float(t_ms[seg["i_start"]])
        seg["start_pt"] = _interp_lonlat(t_ms, lat, lon, st)
        ie = seg["i_end"]
        seg["end_pt"] = [round(float(lon[ie]), 6), round(float(lat[ie]), 6)]

    total_distance = float(step.sum())
    # Ohne den Schritt VOR dem ersten Punkt jedes Laufs (wie _seg_fields, 25.10.2026) — sonst zaehlte er je Lauf mit.
    _schritte = mask.copy()
    for _sg in segments:
        _schritte[_sg["i_start"]] = False
    foiling_distance = float(step[_schritte].sum())
    foiling_time = float(sum(seg["t_end_ms"] - seg["t_start_ms"] for seg in segments) / 1000.0)
    # Hoechstgeschwindigkeit der Session ohne Samples mit unbrauchbarer GPS-Genauigkeit — sonst
    # setzt ein Positionssprung den Wert (Nutzer-Meldung, Session A aus Fall 2026-07-31-b: 33,8 km/h nach einem Sturz, waehrend
    # der beste echte Lauf 22 km/h hatte). Gleiche Grenze wie fuer die Laufe-Maske; fehlt hAcc,
    # gilt der Punkt wie bisher als brauchbar.
    # Hoechstgeschwindigkeit NUR aus den erkannten LAEUFEN: der 3-s-Wert je Lauf, der ohnehin
    # schon berechnet und in der Lauf-Liste angezeigt wird. Vorher war es das schnellste
    # Einzel-Sample im ganzen Trim-Fenster — damit standen Autofahrt-Reste in der Bestenliste
    # (gemessen 07.08.: Session A mit 73 km/h und Session B mit 61,6, waehrend der schnellste ECHTE Lauf (Fall 2026-08-07-b)
    # im gesamten Bestand bei 28,9 km/h liegt). Die Kennzahl bedeutet jetzt „schnellste drei
    # Sekunden auf dem Foil": robust gegen Einzel-Spitzen und immun gegen alles ausserhalb der
    # Laeufe. Die Segmente sind hier bereits durch _gate_implausible_runs gelaufen — ein
    # verworfener Lauf kann das Maximum also nicht mehr setzen.
    max_speed = max((float(s.get("max_speed_mps") or 0.0) for s in segments), default=0.0)

    # speed5 (5-s-geglättet) wurde oben bereits berechnet (für Segment- + Metrik-Stats).
    def _stat(arr, fn, scale=1.0, nd=2):
        a = arr[mask]
        a = a[~np.isnan(a)]
        return round(float(fn(a)) * scale, nd) if a.size else None

    hr_valid = hr[~np.isnan(hr)]
    longest_s = max((s["duration_s"] for s in segments), default=0.0)
    farthest_m = max((s["distance_m"] for s in segments), default=0.0)

    metrics = {
        "num_segments": len(segments),
        # Vom Physik-Gate verworfene Läufe (Doppler-max > 40 km/h) — >0 landet in der
        # Admin-Verdachtsliste.
        "gated_runs": n_gated,
        "avg_hr": int(round(float(hr_valid.mean()))) if hr_valid.size else None,
        "max_hr": int(np.nanmax(hr)) if hr_valid.size else None,
        "avg_speed_mps": _stat(speed_s, np.mean),
        "max_speed_5s_mps": _stat(speed5, np.max),
        "min_speed_5s_mps": _stat(speed5, np.min),
        "longest_segment_s": round(longest_s, 1),
        "farthest_segment_m": round(farthest_m, 1),
    }

    coords = [[float(lo), float(la)] for la, lo in zip(lat, lon)]
    speeds_by_win = {  # m/s je Trackpunkt, je Glättung
        "1": [round(float(v), 2) for v in np.nan_to_num(speed)],
        "3": [round(float(v), 2) for v in np.nan_to_num(speed_s)],
        "5": [round(float(v), 2) for v in np.nan_to_num(speed5)],
    }
    hrs = [int(v) if not np.isnan(v) else None for v in hr]        # Puls je Trackpunkt
    return {
        "algo_version": ALGO_VERSION,
        "total_distance_m": round(total_distance, 1),
        "foiling_distance_m": round(foiling_distance, 1),
        "foiling_time_s": round(foiling_time, 1),
        "max_speed_mps": round(max_speed, 2),
        "track_geojson": _track_geojson(coords, speeds_by_win, hrs),
        "segments": segments,
        "metrics": metrics,
    }


def _interp_lonlat(t_ms: np.ndarray, lat: np.ndarray, lon: np.ndarray, t: float) -> list:
    """Position [lon, lat] zur Zeit t, linear zwischen den umgebenden GPS-Samples."""
    n = t_ms.size
    j = int(np.searchsorted(t_ms, t))
    if j <= 0:
        return [round(float(lon[0]), 6), round(float(lat[0]), 6)]
    if j >= n:
        return [round(float(lon[n - 1]), 6), round(float(lat[n - 1]), 6)]
    t0, t1 = float(t_ms[j - 1]), float(t_ms[j])
    f = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
    f = min(max(f, 0.0), 1.0)
    return [
        round(float(lon[j - 1] + f * (lon[j] - lon[j - 1])), 6),
        round(float(lat[j - 1] + f * (lat[j] - lat[j - 1])), 6),
    ]


def _ende_step(step: np.ndarray) -> np.ndarray:
    """Schritte fuer _classify_end wie vor plausible_steps (26.10.2026): ueber OUTLIER_STEP_M = 0. Damit
    bleibt die Lauf-Ende-Einstufung unveraendert (ihr Zweig „GPS-Aussetzer nach dem Lauf" griff so nie);
    ob er kuenftig greifen soll, ist eine eigene Entscheidung."""
    return np.where(step > OUTLIER_STEP_M, 0.0, step)


def _classify_end(i_end: int, speed_s: np.ndarray, step: np.ndarray, gps_hz: int) -> tuple[str, float]:
    """Klassifiziert das Lauf-Ende: 'fall' (Sturz) vs 'stop' (kontrolliertes Auslaufen).
    Ein GPS-Aussetzer (Teleport-Sprung) kurz nach dem Lauf ist auf dem freien See ein
    eindeutiges 'Uhr unter Wasser' -> sicherer Sturz. Sonst anhand des Speed-Einbruchs."""
    n = speed_s.size
    v_end = float(speed_s[i_end]) if 0 <= i_end < n else 0.0
    look = max(int(round(FALL_LOOKAHEAD_S * gps_hz)), 1)
    tail = speed_s[i_end + 1 : min(i_end + 1 + look, n)]
    if tail.size == 0:
        return "stop", 0.0
    v_after = float(np.nanmin(tail))
    decel = (v_end - v_after) / (FALL_LOOKAHEAD_S if FALL_LOOKAHEAD_S > 0 else 1)
    # GPS-Aussetzer direkt nach dem Lauf = Sturz (Uhr unter Wasser).
    tail_steps = step[i_end + 1 : min(i_end + 1 + look + 1, step.size)]
    if tail_steps.size and float(np.nanmax(tail_steps)) > OUTLIER_STEP_M:
        return "fall", round(max(decel, 0.0), 2)
    if v_end >= FALL_ONFOIL_MPS and v_after <= FALL_WATER_MPS:
        return "fall", round(decel, 2)
    return "stop", round(decel, 2)


# Physik-Gate-Grenze: kein echter Pumpfoil-Lauf erreicht 40 km/h (DB-Maximum: 28,6).
# 07.08.: von 40 auf 32 gesenkt. Gemessen ueber 6941 sichtbare Laeufe liegt GENAU EINER
# darueber — die Autofahrt in Session A (39,1 km/h), die in einen erkannten Lauf hineinragte. (Fall 2026-08-07-c)
# Der schnellste ECHTE Lauf im Bestand hat 28,9 km/h, es bleiben also ~3 km/h Luft.
RUN_MAX_PLAUSIBLE_KMH = 32.0

# Grenzen JE SPORTART (04.10.2026, Befund Fahrer A): Band und Lauf-Grenze oben sind Pumpfoil-Werte. Ein (Fall 2026-10-04-g)
# Wing- oder Kite-Lauf faehrt typisch 25-40 km/h und wurde ueberall dort zerschnitten, wo er
# schneller als 25 war. Gemessen ueber den Bestand (scripts/autofahrt-regression.py, schnellste
# 5-s-Werte ausserhalb erkannter Autofahrten): Wing bis 52, Kite bis 60 km/h. Fuer alle anderen
# Sportarten bleibt es bei den Pumpfoil-Werten.
#   Sportart -> (Bandgrenze m/s, Lauf-Spitze km/h)
# Seit 25.10.2026 aus der EINEN Liste (data/sportarten.json, Feld `grenzen`).
from ..sportarten import GRENZEN as SPORT_GRENZEN  # noqa: E402


def grenzen_fuer(sport_class: str | None) -> tuple[float, float]:
    """(Bandgrenze m/s, Lauf-Spitze km/h) der Sportart; Pumpfoil-Werte fuer alles andere."""
    return SPORT_GRENZEN.get(sport_class or "pumpfoil", (MAX_FOIL_SPEED, RUN_MAX_PLAUSIBLE_KMH))


def _gate_implausible_runs(segments: list[dict], run_max_kmh: float = RUN_MAX_PLAUSIBLE_KMH,
                           max_foil: float = MAX_FOIL_SPEED) -> tuple[list[dict], int]:
    """Verwirft Läufe, die als ECHTE On-Foil-Läufe physikalisch unmöglich sind:
    Doppler-max-Speed über RUN_MAX_PLAUSIBLE_KMH (Motor/Auto/Kite). NUR der
    Doppler-Speed zählt — er ist robust gegen korrupte GPS-Positionen; Distanz-/
    Ø-Kriterien sind es nicht (#367: 5.000-km-Positions-Sprung blähte die Distanz
    eines ECHTEN Laufs auf -> so etwas darf das Gate nie treffen)."""
    def plausible(seg: dict) -> bool:
        if (seg.get("max_speed_mps") or 0.0) * 3.6 > run_max_kmh:
            return False
        # Obergrenze fuer den DURCHSCHNITT (2026-07-30). MAX_FOIL_SPEED ist die Bandgrenze, unter
        # der ein Sample ueberhaupt als Foil-Kandidat zugelassen wird (25 km/h). Ein Lauf, dessen
        # MITTEL darueber liegt, widerspricht damit seiner eigenen Zulassungsbedingung — er lebt nur,
        # weil die Austritts-Hysterese (EXIT_DWELL_S) ueber die Tempo-Dips hinweghaelt. Das ist
        # Motor/Auto/Schleppen, kein Pumpen. Gegenstueck zur bereits vorhandenen UNTERgrenze
        # MIN_SEG_AVG_SPEED (~10 km/h).
        #
        # Anlass: eine vergessene Stopp-Taste. Drei Minuten Autofahrt MITTEN in einer Session
        # (26 km/h Ø, 9,6 s "Gleiten", roh bis 45 km/h) hielten Top-Speed- und Gleit-Rekord der
        # Community, weil sie mit 36 km/h Spitze unter dem 40er-Gate blieben. Trimmen half nicht:
        # es kennt nur EIN Fenster, die Fahrt lag in der Mitte.
        #
        # Warum der Ø hier erlaubt ist, obwohl der Docstring Ø-Kriterien ausschliesst: dieser Wert
        # kommt aus dem geglaetteten DOPPLER-Speed (speeds["3"], gps.py:344), NICHT aus der
        # Positions-Distanz. Fall #367 (Positions-Sprung blaeht die Distanz eines echten Laufs auf)
        # trifft ihn also nicht — nachgeprueft, nicht angenommen.
        #
        # Messung vor der Einfuehrung, ueber ALLE 6474 gespeicherten Laeufe: 75 Treffer (1,16 %),
        # davon nur 2 rekord-relevant (genau die Autosegmente). Die 14 Laeufe mit Spitzen >= 30 km/h
        # bei Ø < 20 km/h bleiben erhalten — Spitzen um 30 km/h sind echt (Jan), ein MITTEL von 26
        # ueber Minuten ist es nicht. Deshalb Ø und nicht die Spitze.
        return (seg.get("avg_speed_mps") or 0.0) <= max_foil

    kept = [s for s in segments if plausible(s)]
    return kept, len(segments) - len(kept)


def gate_mit_verworfenen(segments: list[dict], run_max_kmh: float = RUN_MAX_PLAUSIBLE_KMH,
                         max_foil: float = MAX_FOIL_SPEED) -> tuple[list[dict], list[dict]]:
    """Wie _gate_implausible_runs, liefert aber die verworfenen Laeufe selbst statt nur ihrer Zahl (25.10.2026: sie
    sollen in die Liste „automatisch aussortiert" und per Tipp zurueckholbar sein, s. detect_v2)."""
    kept, _n = _gate_implausible_runs(segments, run_max_kmh, max_foil)
    behalten = {id(s) for s in kept}
    return kept, [s for s in segments if id(s) not in behalten]


def _seg_fields(i: int, j: int, t_ms: np.ndarray, step: np.ndarray, speeds: dict) -> dict:
    """Berechnet die Felder eines Segments [i, j) (Dauer, Distanz, Ø/Max/Min je 1/3/5 s)."""
    seg = {
        "type": "foiling",
        "i_start": int(i),
        "i_end": int(j - 1),
        "t_start_ms": int(t_ms[i]),
        "t_end_ms": int(t_ms[j - 1]),
        "duration_s": round((t_ms[j - 1] - t_ms[i]) / 1000.0, 1),
        # step[k] ist der Weg VON Punkt k-1 ZU Punkt k -> der Lauf [i, j) hat die Schritte i+1 .. j-1, genau wie die Dauer
        # t[j-1]-t[i]. Bis 25.10.2026 stand hier step[i:j]: der Schritt VOR dem ersten Laufpunkt zaehlte mit (Median 4,5 m,
        # kurze Laeufe ~20 % zu lang, alle Laeufe +4,2 % gegen Doppler; scripts/laufstrecke-rauschen.py, Jans OK 25.10.).
        "distance_m": round(float(step[i + 1:j].sum()), 1),
        "avg_speed_mps": round(float(np.nanmean(speeds["3"][i:j])), 2),
        "max_speed_mps": round(float(np.nanmax(speeds["3"][i:j])), 2),
        "min_speed_mps": round(float(np.nanmin(speeds["3"][i:j])), 2),
    }
    for w in ("1", "3", "5"):
        ss = speeds[w][i:j]
        seg[f"avg_{w}s"] = round(float(np.nanmean(ss)), 2)
        seg[f"max_{w}s"] = round(float(np.nanmax(ss)), 2)
        seg[f"min_{w}s"] = round(float(np.nanmin(ss)), 2)
    return seg


def _snap_starts_to_impulses(segments, t_ms, step, speeds, impulses) -> list[dict]:
    """Snappt den Lauf-Start auf den Aufsprung-Impuls im Fenster
    [start-IMPULSE_BACK_S, start+IMPULSE_FWD_S] — nach vorne (Impuls knapp vor dem
    erkannten Start) ODER nach hinten (Anlauf/Paddeln vor dem Aufsprung abschneiden;
    der eigentliche Foil-Start ist der Aufsprung). Überschneidet nie den Vorgänger."""
    out = []
    prev_end = -1
    for seg in segments:
        i_start, i_end = seg["i_start"], seg["i_end"]
        ts = seg["t_start_ms"]
        cand = impulses[(impulses >= ts - IMPULSE_BACK_S * 1000) & (impulses <= ts + IMPULSE_FWD_S * 1000)]
        if cand.size:
            new_ts = float(cand.min())  # FRÜHESTER Jump = der Aufsprung (nicht ein späterer Bump)
            new_i = int(np.searchsorted(t_ms, new_ts))
            new_i = min(max(new_i, prev_end + 1), i_end)  # im Lauf bleiben (vor/zurück)
            if new_i != i_start:
                seg = _seg_fields(new_i, i_end + 1, t_ms, step, speeds)
            seg["_start_t_exact"] = new_ts  # exakte Aufsprung-Zeit (zwischen GPS-Samples)
        out.append(seg)
        prev_end = seg["i_end"]
    return out


# Dead-Reckoning am Lauf-Ende: taucht die Uhr unter, extrapoliert das GPS aus der
# letzten Geschwindigkeit weiter und driftet an Land. Diese Samples sind ungültig.
# Robustes, ortsunabhängiges Kriterium (Prior): das Ende ist NIE landwärtiger als der
# Start (man gleitet nur bis kurz vor den Steg, der Start ist der landnächste Punkt).
# Richtung "an Land" = vom Median des Laufs zum Startpunkt. End-Samples, die weiter
# landwärts als der Start liegen, sind Drift -> wegtrimmen.
DRIFT_LAND_MARGIN_M = 8   # Toleranz über den Start hinaus, bevor getrimmt wird
# Das Land-Kriterium allein trifft auch ECHTE Läufe: wer zum Steg zurückkommt (Dock-Start, hin und
# zurück), liegt am Ende zwangsläufig landwärtiger als beim Start. Deshalb wird nur noch gekappt,
# wenn das Schwanzstück auch wie eine EXTRAPOLATION aussieht — das ist Dead Reckoning ja:
# geradlinige Fortschreibung der letzten Geschwindigkeit. Gemessen über alle 7288 Läufe (747 Enden,
# an denen die Regel etwas abschneiden würde): Fälle mit Speed-Streuung < 0,5 km/h haben Geradheit
# 1,00 und dauern im Median 4 s (= Drift), alle übrigen Gruppen haben Geradheit 0,20-0,51 bei 20-106 s
# Dauer (= echtes Fahren, gekrümmte Spur, schwankendes Tempo). hAcc taugt NICHT als Kriterium:
# 506 der 747 Fälle haben gar keinen Wert. Befund: Nutzer-Meldung zu Session A, letzter Lauf (Fall 2026-07-31-d)
# 16 s zu früh beendet bei 12-17 km/h und hAcc 4 m.
DRIFT_MIN_STRAIGHTNESS = 0.97   # Luftlinie/Weg des Schwanzstücks (1,0 = perfekt gerade)
DRIFT_MAX_SPEED_STD_MPS = 0.25  # ~0,9 km/h: darüber schwankt das Tempo -> keine Extrapolation
# Lange Schwanzstücke (Nutzer-Meldung 29.11.2026: Lauf um 36 s zu kurz, gerade Rückfahrt zum Steg bei gleichmäßigen
# 13-14 km/h). Gerade + gleichmäßig trennt Drift NICHT von einer ruhigen Rückfahrt. Gemessen über alle 3102 Kappungen:
# 91 % <= 10 s; ab 15 s war echte Drift die Ausnahme (11 von 141). Drift erkennt man an einer GPS-Lücke im Schwanz,
# an Positionen, die dem Doppler-Tempo nicht folgen, oder daran, dass die Spur danach zurückspringt.
# Deshalb: bis DRIFT_KURZ_S wie bisher kappen, länger nur mit einer dieser Signaturen (_drift_signatur).
DRIFT_KURZ_S = 10.0
DRIFT_LUECKE_S = 3.0            # Lücke im Schwanz: > 3 s UND > 2,5x mittlerer Punktabstand
DRIFT_POS_DOPPLER = 0.6         # Positions-Tempo < 0,6x Doppler-Tempo -> Position steht, Doppler läuft weiter
DRIFT_RUECKSPRUNG = 0.5         # erste Fixe danach liegen > 50 % der Schwanzlänge zurück


def _drift_signatur(X, Y, t_ms, v, ni: int, i1: int) -> bool:
    """Hat das Schwanzstück ni..i1 eine Drift-Signatur (Lücke, Position folgt dem Doppler nicht, Rücksprung)?"""
    t = t_ms[ni:i1 + 1].astype(float)
    dt = np.diff(t) / 1000.0
    if dt.size and float(dt.max()) > max(DRIFT_LUECKE_S, 2.5 * float(np.median(dt))):
        return True
    weg = float(np.sum(np.hypot(np.diff(X[ni:i1 + 1]), np.diff(Y[ni:i1 + 1]))))
    dauer = (t[-1] - t[0]) / 1000.0
    with np.errstate(invalid="ignore"):
        dop = float(np.nanmean(v[ni + 1:i1 + 1])) if i1 > ni else float("nan")
    if dauer > 0 and np.isfinite(dop) and dop > 1.0 and weg / dauer < DRIFT_POS_DOPPLER * dop:
        return True
    ux, uy = X[i1] - X[ni], Y[i1] - Y[ni]
    L = float(np.hypot(ux, uy))
    if L > 1.0:
        nach = np.where((t_ms > t_ms[i1]) & (t_ms <= t_ms[i1] + 60000))[0][:3]
        if nach.size:
            rueck = -float(np.median(((X[nach] - X[i1]) * ux + (Y[nach] - Y[i1]) * uy) / L)) / L
            if rueck > DRIFT_RUECKSPRUNG:
                return True
    return False


def _looks_extrapolated(x: np.ndarray, y: np.ndarray, v: np.ndarray) -> bool:
    """Sieht dieses Schwanzstück nach GPS-Extrapolation aus (gerade Linie, konstantes Tempo)?
    Unter 3 Punkten nicht beurteilbar -> wie früher behandeln (kappen)."""
    if x.size < 3:
        return True
    weg = float(np.sum(np.hypot(np.diff(x), np.diff(y))))
    if weg <= 0:
        return True
    gerade = float(np.hypot(x[-1] - x[0], y[-1] - y[0])) / weg
    with np.errstate(invalid="ignore"):
        streuung = float(np.nanstd(v)) if v.size else 0.0
    return gerade >= DRIFT_MIN_STRAIGHTNESS and streuung <= DRIFT_MAX_SPEED_STD_MPS


def _repair_deadreckoning(segments, lat, lon, t_ms, step, speeds, gps_hz) -> list[dict]:
    out = []
    for seg in segments:
        i0, i1 = seg["i_start"], seg["i_end"]
        if i1 - i0 < 3:
            out.append(seg)
            continue
        lat0 = float(np.median(lat[i0:i1 + 1]))
        mx = 111320.0 * np.cos(np.radians(lat0))
        X = lon * mx
        Y = lat * 111320.0
        cx = float(np.median(X[i0:i1 + 1]))
        cy = float(np.median(Y[i0:i1 + 1]))
        sx, sy = X[i0] - cx, Y[i0] - cy            # Median -> Start = Richtung "an Land"
        norm = float(np.hypot(sx, sy))
        if norm < 3.0:
            out.append(seg)
            continue
        ux, uy = sx / norm, sy / norm
        proj_start = norm                           # (Start-Median) · u
        ni = i1
        while ni > i0 and ((X[ni] - cx) * ux + (Y[ni] - cy) * uy) > proj_start + DRIFT_LAND_MARGIN_M:
            ni -= 1
        # Nur kappen, wenn das Schwanzstück wie Extrapolation aussieht (s. Konstanten oben) —
        # sonst ist es die Rückfahrt zum Steg und gehört zum Lauf.
        if ni < i1 and _looks_extrapolated(X[ni + 1:i1 + 1], Y[ni + 1:i1 + 1], speeds["1"][ni + 1:i1 + 1]) and (
                float(t_ms[i1] - t_ms[ni]) / 1000.0 <= DRIFT_KURZ_S
                or _drift_signatur(X, Y, t_ms, speeds["1"], ni, i1)):
            seg = _seg_fields(i0, ni + 1, t_ms, step, speeds)
            seg["drift_cut_s"] = round(float(t_ms[i1] - t_ms[ni]) / 1000.0, 1)   # mitschreiben, nicht still verwerfen
        out.append(seg)
    return out


# Sturz-Kehrtwende am Lauf-Ende. Befund eines Nutzers, Session A Lauf 9 (03.08.): nach dem Sturz dreht die (Fall 2026-08-03-a)
# Spur in ~2 s um ~170 Grad und laeuft mit 8-11 km/h zurueck Richtung Start (Brett-Paddeln) —
# das liegt UEBER der Exit-Schwelle (2,5 m/s), also verlaengerte _extend_ends_forward den Lauf
# sechs Sekunden in den Rueckweg hinein und malte einen Haken ("der haerteste Carve aller
# Zeiten", Jan). Die Signatur, gemessen ueber 4855 Laeufe des Bestands:
#   - die 4-s-Fenster-Richtung dreht um > 135 Grad (FALL_FLIP_DEG), UND
#   - der Doppler-Schnitt danach faellt auf <= 0,65x davor (FALL_SPEED_COLLAPSE)
#   - innerhalb der letzten 8 s des Laufs (FALL_TAIL_MAX_S)
# trifft 59 Laeufe in 51 Sessions (1,2 %) — inkl. dieses Falls (exakt die 6 s) — und KEINEN der
# echten engen Turns (Gegenprobe Session B/1: 180-Grad-Carve bei konstant 17 km/h, bleibt dran,
# weil das Tempo dort NICHT kollabiert). Eine reine Kurs-Regel ohne die Kollaps-Bedingung
# haette 268 Laeufe getroffen, darunter echte Carves.
FALL_FLIP_DEG = 135.0
FALL_SPEED_COLLAPSE = 0.65
FALL_TAIL_MAX_S = 8
FALL_HEAD_WIN_S = 4


def _trim_fall_tail(segments, lat, lon, t_ms, step, speeds, gps_hz) -> list[dict]:
    """Kappt den Rueckweg-Schwanz nach einem Sturz (s. Konstanten oben). Laeuft NACH den
    Verlaengerern/Merges — genau die haben den Schwanz hereingeholt. Kappt nur, wenn der
    Lauf danach noch MIN_SEGMENT_S traegt; die Kappung steht als fall_cut_s im Segment."""
    lat0 = float(np.median(lat[np.isfinite(lat)])) if np.isfinite(lat).any() else 0.0
    mx = 111320.0 * np.cos(np.radians(lat0))
    X = lon * mx
    Y = lat * 111320.0
    win = max(int(round(FALL_HEAD_WIN_S * gps_hz)), 2)
    v = speeds["1"]

    def kurs(a: int, b: int):
        if b - a < 2:
            return None
        dx, dy = float(X[b] - X[a]), float(Y[b] - Y[a])
        if (dx * dx + dy * dy) ** 0.5 < 3.0:
            return None
        return np.degrees(np.arctan2(dy, dx))

    out = []
    for seg in segments:
        i0, i1 = seg["i_start"], seg["i_end"]
        cut = None
        lo_k = max(i0 + win, i1 - int(round(FALL_TAIL_MAX_S * gps_hz)))
        for k in range(lo_k, i1):
            h1 = kurs(max(i0, k - win), k)
            h2 = kurs(k, min(i1, k + win))
            if h1 is None or h2 is None:
                continue
            if abs((h2 - h1 + 180.0) % 360.0 - 180.0) < FALL_FLIP_DEG:
                continue
            v_vor = float(np.mean(v[max(i0, k - win):k])) if k > max(i0, k - win) else 0.0
            v_nach = float(np.mean(v[k:min(i1, k + win) + 1]))
            if v_vor > EXIT_SPEED and v_nach <= FALL_SPEED_COLLAPSE * v_vor:
                cut = k
                break
        if cut is not None and (t_ms[cut] - t_ms[i0]) >= MIN_SEGMENT_S * 1000:
            neu = _seg_fields(i0, cut, t_ms, step, speeds)
            neu["fall_cut_s"] = round(float(t_ms[i1] - t_ms[cut]) / 1000.0, 1)
            out.append(neu)
        else:
            out.append(seg)
    return out


def _in_water(la: float, lo: float, rings: list) -> bool:
    """Point-in-Polygon (Ray-Casting) gegen die OSM-Wasserfläche. Mehrere Ringe
    werden ge-XOR-t (Inseln als Löcher)."""
    inside = False
    for ring in rings:
        n = len(ring)
        if n < 3:
            continue
        c = False
        j = n - 1
        for i in range(n):
            yi, xi = ring[i]
            yj, xj = ring[j]
            if ((yi > la) != (yj > la)) and (lo < (xj - xi) * (la - yi) / (yj - yi + 1e-12) + xi):
                c = not c
            j = i
        inside ^= c
    return inside


def _clip_ends_to_water(segments, lat, lon, rings, t_ms, step, speeds) -> list[dict]:
    """Ground-Truth-Korrektur (kein Heuristik-Faken): ein Foil-Lauf endet/startet im
    Wasser. Dead-Reckoning-Drift an Land wird auf das letzte echte Wasser-Sample
    zurückgesetzt; ein an Land gedrifteter Start auf das erste Wasser-Sample. Liegt der
    GANZE Lauf außerhalb (Polygon versetzt/zu klein), wird NICHT angefasst."""
    if not rings:
        return segments
    out = []
    for seg in segments:
        i0, i1 = seg["i_start"], seg["i_end"]
        ie = i1
        while ie > i0 and not _in_water(lat[ie], lon[ie], rings):
            ie -= 1
        if ie == i0 and not _in_water(lat[i0], lon[i0], rings):
            out.append(seg)            # kein Sample im Wasser -> Polygon misaligned, nicht clippen
            continue
        i_s = i0
        while i_s < ie and not _in_water(lat[i_s], lon[i_s], rings):
            i_s += 1
        if i_s != i0 or ie != i1:
            exact = seg.get("_start_t_exact")
            seg = _seg_fields(i_s, ie + 1, t_ms, step, speeds)
            if i_s == i0 and exact is not None:
                seg["_start_t_exact"] = exact   # Start unverändert -> exakte Aufsprung-Zeit behalten
        out.append(seg)
    return out


def _extend_starts_back(segments, speed_s, t_ms, step, speeds, enter_speed: float = ENTER_SPEED) -> list[dict]:
    """Zieht den Lauf-Start rückwärts über die Beschleunigung bis zum letzten Quasi-
    Stopp, falls das Modell/der Jump den Aufsprung verpasst hat (Speed war schon im
    Foil-Band, blieb aber grau). Stoppt unter ENTER_SPEED und nie im Vorgänger."""
    out = []
    prev_end = -1
    gap_ms = GAP_SPLIT_S * 1000
    for seg in segments:
        i = seg["i_start"]
        # nicht über eine GPS-Zeitlücke (Dropout/Sturz davor) zurückziehen.
        while i - 1 > prev_end and speed_s[i - 1] >= enter_speed and (t_ms[i] - t_ms[i - 1]) <= gap_ms:
            i -= 1
        if i != seg["i_start"]:
            seg = _seg_fields(i, seg["i_end"] + 1, t_ms, step, speeds)
        out.append(seg)
        prev_end = seg["i_end"]
    return out


def _extend_ends_forward(segments, speed_s, t_ms, step, speeds, exit_speed: float = EXIT_SPEED,
                         max_foil: float = MAX_FOIL_SPEED) -> list[dict]:
    """Zieht das Lauf-Ende VORWÄRTS, solange der geglättete Speed im Foil-Band bleibt
    (EXIT_SPEED <= v <= MAX_FOIL_SPEED) und keine GPS-Zeitlücke (Dropout/Sturz) auftritt.
    Spiegelbild zu _extend_starts_back: fängt das ruhige On-Foil-Gleiten/-Pumpen NACH dem
    Aufstehen, das das ML-Modell bei langsamen/leichten Fahrern verliert. Stoppt vor dem
    nächsten Lauf (kein Überlappen). Konstanter Speed über EXIT ist On-Foil — Verdrängung
    hält 9+ km/h nicht gleichmäßig; ein echter Sturz/Stopp fällt unter EXIT und beendet hier."""
    n = speed_s.size
    gap_ms = GAP_SPLIT_S * 1000
    out = []
    for k, seg in enumerate(segments):
        j = seg["i_end"]
        next_start = segments[k + 1]["i_start"] if k + 1 < len(segments) else n
        while (j + 1 < next_start and exit_speed <= speed_s[j + 1] <= max_foil
               and (t_ms[j + 1] - t_ms[j]) <= gap_ms):
            j += 1
        if j != seg["i_end"]:
            seg = _seg_fields(seg["i_start"], j + 1, t_ms, step, speeds)
        out.append(seg)
    return out


# Ein Einbruch der UHR-Geschwindigkeit ist kein Stopp, wenn die POSITION widerspricht: bewegt sich
# der Fahrer laut GPS-Spur weiter mit Foil-Tempo, war der Einbruch Messrauschen (Doppler-Glitch).
# Befund Session A: drei Samples 3,3/16,8/4,9 km/h in drei Sekunden, Position durchgehend 6-14 km/h -> (Fall 2026-07-31-e)
# aus einem 17-Minuten-Stück wurden 129 s + 907 s. Zweiter Fall (Session B, Nutzer-Meldung): 3 s
# Touchdown, Position nie unter 6 km/h -> unser erster Lauf endete 85 s zu früh, Garmin Connect
# zeigt durchgehend Tempo. Deshalb zwei Wege, beide eng:
NOSTOP_POS_SPEED = EXIT_SPEED   # Position bleibt im Foil-Band (>=9 km/h) -> sicher kein Stopp
NOSTOP_TOUCHDOWN_S = 5          # ... oder: kurzer Einbruch, Position bleibt über NOSTOP_SPEED.
# 5 s, weil die POSITION die eigentliche Arbeit macht: nach einem echten Sturz steht man, statt
# sich weiter mit >5,4 km/h zu bewegen, und ein Wasserstart dauert deutlich länger als 5 s. Ein
# Aufsetzen mit sofortigem Weiterpumpen dauert 1-4 s (Session B: 4 s, Position 6,7-9,5 km/h).


def _merge_no_stop(segments, speed_s, t_ms, step, speeds, gps_hz, pos_speed_s=None) -> list[dict]:
    """Führt aufeinanderfolgende Läufe zusammen, zwischen denen NIE ein echter Stopp
    lag (Speed fiel nie unter NOSTOP_SPEED). Ein Start setzt voraus, dass man davor
    langsam/stehend war — sonst ist es derselbe Lauf (z. B. Modell-Aussetzer)."""
    if len(segments) < 2:
        return segments
    out = [segments[0]]
    for seg in segments[1:]:
        prev = out[-1]
        i_a, i_b = prev["i_end"] + 1, seg["i_start"]
        gap = speed_s[i_a:i_b]
        no_stop = gap.size == 0 or float(np.nanmin(gap)) >= NOSTOP_SPEED
        if not no_stop and pos_speed_s is not None and gap.size:
            pg = pos_speed_s[i_a:i_b]
            if pg.size:
                pos_min = float(np.nanmin(pg))
                luecke_s = float(t_ms[i_b] - t_ms[i_a - 1]) / 1000.0 if i_b < t_ms.size else 0.0
                # (a) Position bleibt im Foil-Band -> der Einbruch war Messrauschen.
                # (b) sehr kurzer Einbruch UND Position nie im Stillstand -> Touchdown, ein Lauf.
                if pos_min >= NOSTOP_POS_SPEED or (luecke_s <= NOSTOP_TOUCHDOWN_S and pos_min >= NOSTOP_SPEED):
                    no_stop = True
                    seg = {**seg, "merged_dip_s": round(luecke_s, 1)}   # Grund mitschreiben
        # Ein echter GPS-Dropout (Uhr unter Wasser/Sturz) trennt -> nicht drüber mergen.
        # Dropout = eine große SAMPLE-Lücke (>GAP_SPLIT_S zwischen zwei Punkten), NICHT
        # die Wanduhr-Dauer: ein durchgehender Cruise, den das Accel-Modell kurz verliert
        # oder bei spärlichem GPS-Log, ergibt viele Samples mit weiter hohem Speed (kein
        # Dropout) -> derselbe Lauf. Sonst zerschneidet langes Cruisen einen Lauf künstlich.
        # KEINE Dauer-Kappe: blieb der Speed die GANZE Lücke über >= NOSTOP_SPEED und lag
        # kein Sample-Dropout vor, ist es derselbe Lauf — egal wie lang (Session A: (Fall 2026-07-04-c)
        # 17-36 s ruhiges Gleiten, das das Modell verliert, wurde sonst künstlich zerhackt).
        seg_t = t_ms[prev["i_end"] : seg["i_start"] + 1]
        max_sample_dt_s = float(np.max(np.diff(seg_t))) / 1000.0 if seg_t.size >= 2 else 0.0
        if no_stop and max_sample_dt_s <= GAP_SPLIT_S:
            out[-1] = _seg_fields(prev["i_start"], seg["i_end"] + 1, t_ms, step, speeds)
        else:
            out.append(seg)
    return out


def _segments_from_mask(
    mask: np.ndarray, t_ms: np.ndarray, gps_hz: int, step: np.ndarray, speeds: dict,
    min_segment_s: float = MIN_SEGMENT_S, min_seg_avg_speed: float = MIN_SEG_AVG_SPEED,
) -> list[dict]:
    """Zusammenhängende Foiling-Läufe -> Segmente mit Ø/Max/Min-Speed je Glättung (1/3/5 s)."""
    segs: list[dict] = []
    min_len = max(int(round(min_segment_s * gps_hz)), 1)
    gap_ms = GAP_SPLIT_S * 1000

    def _add(a: int, b: int) -> None:  # Sub-Lauf [a, b) prüfen + anhängen
        if (b - a) >= min_len and float(np.nanmean(speeds["3"][a:b])) >= min_seg_avg_speed:
            segs.append(_seg_fields(a, b, t_ms, step, speeds))

    i = 0
    n = len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            # Zusammenhängende Maske [i, j) an großen GPS-Zeitlücken (Dropout/Sturz)
            # weiter aufteilen -> die Lückenzeit zählt nicht in die Lauf-Dauer.
            a = i
            for k in range(i + 1, j):
                if t_ms[k] - t_ms[k - 1] > gap_ms:
                    _add(a, k)
                    a = k
            _add(a, j)
            i = j
        else:
            i += 1
    return segs


def _track_geojson(coords: list, speeds_by_win: dict | None = None, hrs: list | None = None) -> dict:
    sw = speeds_by_win or {}
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": {
            "speeds": sw,                 # {"1":[...],"3":[...],"5":[...]}
            "speeds_mps": sw.get("3", []),  # Rückwärtskompatibilität (3 s)
            "hr": hrs or [],
        },
    }
