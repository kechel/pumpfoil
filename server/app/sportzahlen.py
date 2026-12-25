"""Zusatzzahlen je Sportart (19.10.2026, Stand-Buch Stufe 2 + „Fahrten").

NUR ANZEIGE, beim Ausliefern der Session aus den vorhandenen Laeufen und der Spur berechnet —
die Erkennung bleibt unangetastet, keine Neuberechnung noetig, gilt sofort fuer alle Sessions.

- **Fahrten** (Wind): aufeinanderfolgende Laeufe gehoeren zu EINER Fahrt, solange die Pause
  dazwischen hoechstens FAHRT_PAUSE_S dauert. Jan, 19.10.2026: „mach die pause auf 5min, in 5min
  geht man nicht an Land und wieder raus, dann hat es nur etwas laenger gedauert." Kurze Stuerze,
  Wenden und Wasserstarts zerlegen eine Wing-Ausfahrt sonst in Dutzende Laeufe (Session A: 57). (Fall 2026-10-19-q)
  845 Wing-Sessions: bei 5 min im Median 1 Fahrt je Session.
- **Fahrzeit in Bewegung**: Sekunden mit Tempo >= BEWEGT_KMH. Mit `zeiten_ms` (Zeit je Spurpunkt) die echte Zeit je
  Schritt, hoechstens LUECKE_S — die Spur ist NICHT immer 1 Hz (Garmin „Speicher sparen", Dropouts; Session B: 1061
  Punkte in 82 min, Punkte als Sekunden gezaehlt gab 42,7 km/h Schnitt bei 22,4 km/h Hoechsttempo). Ohne Zeiten
  (aeltere Aufrufer) ein Punkt = eine Sekunde.
- **Tempo ueber die ganze Fahrt**: Strecke IN Bewegung / Fahrzeit in Bewegung. Bis 24.10.2026 stand hier die
  Gesamtstrecke im Zaehler — bei Session C (iPhone 7,4 h, meist liegend) summierte das GPS-Zittern im Stand 20,6 km
  gegen 1698 s Bewegung: 43,6 km/h Schnitt bei 24,3 km/h Maximum (Meldung eines Nutzers). Jetzt 4,4 km -> 9,3 km/h.
- **On-Foil-Anteil**: Foiling-Zeit / Fahrzeit in Bewegung.

Nur fuer Wind, Motor und Welle (sportprofil.GRUPPE) — beim Pumpen sind Laeufe die richtige Einheit.
Ausnahme SUP-Foil (`sup_paddle`, Gruppe pump, 07.12.2026, Jans OK): nur das Tempo ueber die ganze Fahrt (Paddle-up —
lospaddeln, dann aufs Foil; das Paddeln zwischen den Laeufen gehoert zur Fahrt). Bewegt ab 2 km/h wie beim Paddeln.
Anlass: Session ohne erkannten Lauf zeigte nur „0" Foil-Strecke, obwohl 2,15 km in 1:50 h gefahren.

Welle (19.10.2026, Stand-Buch wellen / welle_paddeln / downwind_strecke / downwind_verbunden):
- **Wave**: jeder Lauf ist eine Welle -> Zahl der Wellen, laengste Welle (Zeit + Strecke), Zeit auf
  der Welle gegen die uebrige Fahrzeit in Bewegung (= Rauspaddeln/Zurueck).
- **Downwind**: Fahrten wie bei Wind, je Fahrt zusaetzlich die Luftlinie von A nach B, das Tempo
  darauf und der Anteil der Strecke auf dem Foil (wie gut die Wellen verbunden wurden); seit 12.12.2026 auch schnellster
  Kilometer und schnellste 10 km je Fahrt und der Session (`_schnellste`).
"""
from __future__ import annotations

import math

FAHRT_PAUSE_S = 300.0
BEWEGT_KMH = 4.0
LUECKE_S = 10.0     # laengere Schritte sind Luecken (Pause, Dropout) und zaehlen nicht als Fahrzeit
GRUPPEN = ("wind", "motor", "welle", "paddel", "schnee")   # schnee: Ski/Snowboard alpin (01.12.2026), nur Tracken
NUR_TEMPO = ("sup_paddle",)   # Pump-Gruppe, aber Tempo der ganzen Fahrt (SUP-Foil, 07.12.2026)
# Skitour (25.12.2026): Fahrzeit und Tempo „in Bewegung" ab 4 km/h liessen den Aufstieg (3-4 km/h) weg und waren kuerzer als die
# Gehzeit in metrics.aufstieg -> beides entfaellt; jede Abfahrt ist ihre eigene Fahrt, dazwischen wird aufgestiegen.
TOUR = ("ski_touring",)
BEWEGT_KMH_PADDEL = 2.0   # Paddeln ohne Foil (SUP, 25.10.2026): 4 km/h waere langsames Touren schon „Pause"


def _schritt(a, b) -> float:
    x = (b[0] - a[0]) * 111320.0 * math.cos(math.radians(a[1]))
    y = (b[1] - a[1]) * 111320.0
    d = math.hypot(x, y)
    return d if d <= 200.0 else 0.0   # Spruenge (GPS-Luecke) nicht mitzaehlen, wie die Karte


def _luftlinie(a, b) -> float:
    x = (b[0] - a[0]) * 111320.0 * math.cos(math.radians(a[1]))
    y = (b[1] - a[1]) * 111320.0
    return math.hypot(x, y)


def _vmax_kmh(speeds: list, zeiten_ms: list[float] | None, sport: str | None) -> float | None:
    """Hoechsttempo der GANZEN Fahrt (SUP, Nutzer-Wunsch 08.12.2026: neben dem On-Foil-Hoechsttempo auch das der Session):
    gleitender 3-Punkt-Median gegen Einzelausreisser, nur Punkte ohne Zeit-Luecke davor, nichts ueber der Sportgrenze."""
    from .analysis.gps import grenzen_fuer
    grenze = grenzen_fuer(sport)[1] / 3.6
    best = None
    for i in range(1, len(speeds) - 1):
        if zeiten_ms is not None and not (0 < zeiten_ms[i] - zeiten_ms[i - 1] <= LUECKE_S * 1000.0
                                          and 0 < zeiten_ms[i + 1] - zeiten_ms[i] <= LUECKE_S * 1000.0):
            continue
        w = [speeds[i - 1], speeds[i], speeds[i + 1]]
        if any(v is None for v in w):
            continue
        m = sorted(w)[1]
        if m <= grenze and (best is None or m > best):
            best = m
    return None if best is None else round(best * 3.6, 1)


# Schnellster Kilometer / schnellste 10 km je Downwind-Fahrt (12.12.2026, Jans OK; Rueckmeldung eines Downwind-Fahrers:
# „Downwinders love to know their fastest km and fastest 10 km"). Ueber die ganze FAHRT (Laeufe mit Pausen <= 5 min),
# nicht je Lauf: beim Downwind verbindet man Welle um Welle, ein kurzes Abwassern mit neuem Paddle-up gehoert zur Zeit
# dazu (wie die Stoppuhr eines Downwind-Laufs). Strecke je Schritt wie die Sprints (analysis/sprint.py, VERSION 7): halb
# Uhr-Tempo x Zeit, halb Positionsschritt — Positionen allein werden durch Rauschen zu lang. Ueber eine Luecke (Uhr unter
# Wasser) zaehlt nur der Positionsschritt, die Zeit laeuft weiter. Kein Schritt und kein Fenster schneller als die
# Lauf-Spitze der Sportart (GPS-Sprung, Motor).
SCHNELLSTE_M = (1000, 10000)


def _schnellste(coords: list, speeds: list, zeiten_ms: list[float] | None, i0: int, i1: int,
                vmax_mps: float) -> dict[int, dict]:
    """-> {Strecke m: {"s": Sekunden, "kmh": Schnitt, "i0", "i1"}} fuer die Strecken aus SCHNELLSTE_M in [i0, i1]."""
    n = min(len(coords), i1 + 1)
    if n - i0 < 3:
        return {}
    t = [(zeiten_ms[i] / 1000.0 if zeiten_ms is not None else float(i)) for i in range(i0, n)]
    cum = [0.0]
    for k in range(1, len(t)):
        i = i0 + k
        dt = t[k] - t[k - 1]
        if dt <= 0:
            cum.append(cum[-1])
            continue
        pos = _luftlinie(coords[i - 1], coords[i])
        va = speeds[i - 1] if i - 1 < len(speeds) else None
        vb = speeds[i] if i < len(speeds) else None
        if dt <= LUECKE_S and va is not None and vb is not None:
            d = 0.5 * pos + 0.5 * (va + vb) / 2.0 * dt
        else:
            d = pos
        cum.append(cum[-1] + (d if d <= vmax_mps * dt else 0.0))
    out: dict[int, dict] = {}
    for ziel in SCHNELLSTE_M:
        if cum[-1] < ziel:
            continue
        best = None
        k = 0
        for j in range(len(t)):
            if k < j:
                k = j
            while k < len(t) and cum[k] - cum[j] < ziel:
                k += 1
            if k >= len(t):
                break
            # Ende zwischen k-1 und k interpolieren
            seg = cum[k] - cum[k - 1]
            f = (ziel - (cum[k - 1] - cum[j])) / seg if seg > 0 else 1.0
            dauer = (t[k - 1] + f * (t[k] - t[k - 1])) - t[j]
            if dauer > 0 and (best is None or dauer < best[0]):
                best = (dauer, j, k)
        if best is not None and ziel / best[0] <= vmax_mps:
            out[ziel] = {"s": round(best[0], 1), "kmh": round(ziel / best[0] * 3.6, 1),
                         "i0": i0 + best[1], "i1": i0 + best[2]}
    return out


def berechnen(gruppe: str, segments: list[dict] | None, track: dict | None,
              total_m: float | None, foil_s: float | None, sport: str | None = None,
              zeiten_ms: list[float] | None = None) -> dict | None:
    nur_tempo = sport in NUR_TEMPO
    if (gruppe not in GRUPPEN and not nur_tempo) or not track:
        return None
    coords = (track.get("geometry") or {}).get("coordinates") or []
    props = track.get("properties") or {}
    speeds = props.get("speeds_mps") or (props.get("speeds") or {}).get("1") or []
    if len(coords) < 2:
        return None
    if zeiten_ms is not None and len(zeiten_ms) != len(coords):
        zeiten_ms = None
    schwelle = BEWEGT_KMH_PADDEL if gruppe == "paddel" or nur_tempo else BEWEGT_KMH
    bewegt = lambda v: v is not None and v * 3.6 >= schwelle
    if not speeds or sport in TOUR:
        fahrzeit = None
    elif zeiten_ms is None:
        fahrzeit = sum(1 for v in speeds if bewegt(v))
    else:
        # Schritt i -> i+1 zaehlt mit seiner echten Dauer, wenn das Tempo am Ziel bewegt ist (wie die Kartenfarbe)
        fahrzeit = sum(min(dt, LUECKE_S) for dt, v in
                       (((zeiten_ms[i + 1] - zeiten_ms[i]) / 1000.0, speeds[i + 1])
                        for i in range(min(len(coords), len(speeds)) - 1))
                       if bewegt(v) and 0 < dt <= LUECKE_S)
    out: dict = {}
    if fahrzeit:
        out["fahrzeit_s"] = int(fahrzeit)
        # Zaehler und Nenner aus denselben Schritten (ohne Luecken, wenn Zeiten da sind)
        def zaehlt(i):
            if not bewegt(speeds[i + 1]):
                return False
            return zeiten_ms is None or 0 < zeiten_ms[i + 1] - zeiten_ms[i] <= LUECKE_S * 1000.0
        bewegt_m = sum(_schritt(coords[i], coords[i + 1]) for i in range(min(len(coords), len(speeds)) - 1) if zaehlt(i))
        if bewegt_m and fahrzeit >= 60:     # unter einer Minute ist der Schnitt GPS-Rauschen (Session A: 2 s) (Fall 2026-10-24-l)
            out["tempo_kmh"] = round(bewegt_m / fahrzeit * 3.6, 1)
        if (nur_tempo or gruppe == "paddel") and fahrzeit >= 60:   # wie der Schnitt: kuerzer ist GPS-Rauschen
            vmax = _vmax_kmh(speeds, zeiten_ms, sport)
            if vmax is not None:
                out["tempo_max_kmh"] = vmax
        if nur_tempo:
            return {k: out[k] for k in ("tempo_kmh", "tempo_max_kmh") if k in out} or None
        if foil_s is not None:
            out["foil_anteil"] = round(min(1.0, foil_s / fahrzeit), 3)
    if sport == "surf_wave" and segments:
        dauer = [float(g.get("duration_s") or 0) for g in segments]
        strecke = [float(g.get("distance_m") or 0) for g in segments]
        i = max(range(len(dauer)), key=lambda k: dauer[k])
        reiten = sum(dauer)
        out["wellen"] = {"anzahl": len(segments), "laengste_s": round(dauer[i]), "laengste_m": round(strecke[i]),
                         "reiten_s": round(reiten),
                         "paddeln_s": round(max(0.0, fahrzeit - reiten)) if fahrzeit else None}
    if (gruppe in ("wind", "paddel", "schnee") or sport in ("surf_downwind", "efoil", "foildrive")) and segments:
        segs = sorted(segments, key=lambda g: g.get("t_start_ms") or 0)
        fahrten: list[list[dict]] = []
        for g in segs:
            if fahrten:
                v = fahrten[-1][-1]
                ende = (v.get("t_start_ms") or 0) + 1000.0 * (v.get("duration_s") or 0)
                if sport not in TOUR and (g.get("t_start_ms") or 0) - ende <= FAHRT_PAUSE_S * 1000.0:
                    fahrten[-1].append(g)
                    continue
            fahrten.append([g])
        liste = []
        for f in fahrten:
            a, z = f[0], f[-1]
            i0 = max(0, int(a.get("i_start") or 0))
            i1 = min(len(coords) - 1, int(z.get("i_end") or 0))
            strecke = sum(_schritt(coords[i], coords[i + 1]) for i in range(i0, i1))
            start = a.get("t_start_ms") or 0
            ende = (z.get("t_start_ms") or 0) + 1000.0 * (z.get("duration_s") or 0)
            liste.append({
                "laeufe": len(f), "lauf_von": segs.index(a), "lauf_bis": segs.index(z),
                "t_start_ms": int(start), "dauer_s": round((ende - start) / 1000.0),
                "strecke_m": round(strecke), "foil_m": round(sum(x.get("distance_m") or 0 for x in f)),
                "foil_s": round(sum(x.get("duration_s") or 0 for x in f)),
            })
            if sport == "surf_downwind":
                ab = _luftlinie(coords[i0], coords[i1])
                d = liste[-1]
                d["ab_m"] = round(ab)
                d["ab_kmh"] = round(ab / d["dauer_s"] * 3.6, 1) if d["dauer_s"] > 0 else None
                d["foil_anteil"] = round(min(1.0, d["foil_m"] / strecke), 3) if strecke > 0 else None
                from .analysis.gps import grenzen_fuer
                for ziel, w in _schnellste(coords, speeds, zeiten_ms, i0, i1, grenzen_fuer(sport)[1] / 3.6).items():
                    d[f"schnellste_{ziel}"] = w
        if sport == "surf_downwind":
            best = {}
            for d in liste:
                for ziel in SCHNELLSTE_M:
                    w = d.get(f"schnellste_{ziel}")
                    if w and (ziel not in best or w["s"] < best[ziel]["s"]):
                        best[ziel] = w
            if best:
                out["schnellste"] = {str(z): w for z, w in best.items()}
        out["fahrten"] = liste
        out["fahrt_pause_s"] = int(FAHRT_PAUSE_S)
    return out or None
