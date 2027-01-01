"""Analyse-Pipeline: GPS-Foile-Erkennung (MVP) + Accel-Pump-Analyse (Phase 2)."""
from __future__ import annotations

from .skala import fuer_session as _skala  # Einheit fuer die Analyse (ACCEL_NORM, skala.py), 13.11.2026
import json
from datetime import datetime, timezone

import logging
import threading

import numpy as np
from sqlalchemy.orm import Session as DbSession

from .. import models, storage
from ..ml.features import magnitude_g, bandpass_fft, vertical_against_gravity, FILTER_BAND
from ..ml.pumps import analyze_accel, find_pumps_cadence
from .gps import analyze_gps
from .rechenwege import modul  # Modul je Rechenweg (Sportart), Fassung 001 = analysis/ selbst

# Eine Pump-Frequenz (max/min) ist erst ab genügend Pumps aussagekräftig. Sehr kurze
# Läufe (z. B. 4 s / 2 Pumps nach einem Sturz) würden sonst Müll-Extrema wie 0,29 Hz
# in die Session-Statistik schreiben. Solche Läufe liefern keine Hz-Extrema.
MIN_PUMPS_FOR_HZ = 4


# Sportarten, bei denen ohne Beschleunigung eine grobe GPS-only-Foil-Erkennung
# versucht wird (Wassersport). Radfahren/Laufen/Ski bewusst NICHT (würden über-erkennen).
GPS_ONLY_SPORTS = {
    "surfing", "windsurfing", "kitesurfing", "wakeboarding", "wakesurfing",
    "sailing", "stand_up_paddleboarding", "paddling", "rowing", "kayaking",
    "open_water", "water_skiing", "generic", "pumpfoil", "foiling",
    # Strava schreibt die Kurzformen (api/strava.py), bis 25.10.2026 fielen solche Importe ohne Accel hier durch.
    "kitesurf", "windsurf",
}


# Untergrenze für die Accel-Auswertung, GEMESSEN (nicht geschätzt). Darunter: gps_only.
#
# Die Schwelle stand bis 13.08. bei 15 Hz — gesetzt wegen der FR55, die 25 Hz meldet und real
# 2,5 Hz liefert. Sie traf damit aber auch SAUBERE 10-Hz-Aufnahmen: der Sparsam-Modus („lite",
# 10 Hz) verlor stillschweigend Pump-Zähler, Kadenz, Gleitphasen und das On-Foil-Modell. Ein
# Nutzer hat genau das gemeldet ("no pump count or the other derived data").
#
# Nachgemessen an 20 Sessions mit >50 Pumps, auf niedrigere Raten heruntergerechnet und durch
# DIESELBE Code-Strecke geschickt (Pumps je Lauf über find_pumps_cadence, On-Foil-Maske über
# predict_foiling_mask):
#     10,0 Hz -> Pumps -0,4 % (schlechteste Session 5 %), Maske 99,9 % identisch
#      8,0 Hz -> Pumps +2,5 % (schlechteste 13 %),        Maske 99,9 %
#      5,0 Hz -> Pumps +9,1 % (schlechteste 25 %),        Maske 99,6 %
#      2,5 Hz -> Pumps -14,3 % (schlechteste 36 %),       Maske 99,5 %
# Bei 2,5 Hz liegt Nyquist bei 1,25 Hz und damit MITTEN im Pump-Band (0,8-2,0 Hz) — dort ist die
# Kadenz physikalisch nicht mehr rekonstruierbar. Bei 8-10 Hz ist sie es. Gegenprobe an echten
# 10-Hz-Daten (nicht simuliert): 9,68 Hz gemessen -> 83 Pumps/min, genau im üblichen Band 80-100.
#
# Die Schwelle arbeitet auf der GEMESSENEN Rate (aus timebase), nicht auf der getaggten. Deshalb
# bleiben die FR55-Sessions mit real 2,5 Hz weiter draußen, obwohl sie 10 oder 25 Hz melden.
MODEL_MIN_ACCEL_HZ = 8.0
# Obergrenze fuer eine Gleitphase (Luecke zwischen zwei erkannten Pumps), s. Pump-Schleife.
MAX_GLIDE_S = 15.0
# Gleitphasen zum EINBLENDEN auf der Karte (nur Anzeige, keine Kennzahl; Jan, 03.10.2026): Luecke
# zwischen zwei Pumps bzw. letzter Pump -> Laufende, 1,5-10 s. Gegen das Brett geprueft
# (scripts/v3/gleiten_versatz.py): ab 1 s pumpte das Brett in ~90 % der Uhr-„Gleitphasen" weiter,
# echtes Gleiten liegt vor allem am Laufende (Median 3,4 s); ueber 10 s ist es fast immer ein
# Erkennungsfehler (verpasste Pumps, Beine pumpen bei ruhigem Arm). Obergrenze seit 10.10.2026 15 s
# statt 10 (Jan: „es gibt auch Gleits bis 15 Sekunden"), gleich MAX_GLIDE_S und den Brett-Regeln;
# wirkt auf jede neue Analyse, gespeicherte Laeufe behalten ihre Gleitphasen bis zur Reanalyse.
GLIDE_SHOW_MIN_S = 1.5
GLIDE_SHOW_MAX_S = 15.0


def _accel_spans_session(accel, scale) -> bool:
    """Deckt die Accel-Spur die ganze Session ab (bis zum GPS-Ende)? Streckt die Accel auf 20
    Zeit-Bins und vergleicht die Aktivität (|mag−median|-RMS) im letzten Abschnitt mit der Mitte.
    Aktiv am Ende -> spannt die Session (niedrige-aber-volle Rate). Still -> abgebrochen.
    Trennt Raten-Fehltag (samples/GPS-Dauer = wahre Rate) von echtem Aufzeichnungs-Abbruch."""
    if accel.shape[0] < 400:
        return True   # zu kurz für die Statistik -> nicht als Abbruch werten
    act = np.abs(magnitude_g(accel, scale) - 1.0)
    nb, bs = 20, accel.shape[0] // 20
    b = np.array([np.sqrt(np.mean(act[i * bs:(i + 1) * bs] ** 2)) for i in range(nb)])
    mid = float(np.median(b[5:15]))
    if mid <= 1e-9:
        return True   # praktisch keine Aktivität -> nicht als Abbruch interpretieren
    return float(np.median(b[-3:])) / mid > 0.4


def _gps_only_ok(sport, sport_class: str | None = None) -> bool:
    """GPS-only-Erkennung erlaubt? Ja bei einem Wassersport in der Datei — und bei Wind-Sportarten OHNE Foil
    (Kitesurfen, Snowkite, Kitebuggy …, 25.10.2026): dort sind die Fahrten Bewegung ueber einer Tempo-Schwelle, und die
    Datei nennt oft etwas Unpassendes (Snowkite als „snowboarding", Buggy als „generic"). Ebenso SUP ohne Foil (Gruppe
    paddel, 25.10.2026)."""
    from ..sportarten import FOIL, GRUPPE
    # Schnee (Ski/Snowboard alpin, 01.12.2026): nur Tracken, Fahrten aus dem GPS wie beim Paddeln
    if sport_class and GRUPPE.get(sport_class) in ("wind", "paddel", "schnee") and FOIL.get(sport_class) is False:
        return True
    return (sport or "").lower() in GPS_ONLY_SPORTS


def _mensch_sagt_pumpfoil(session) -> bool:
    """Hat ein MENSCH diese Session ausdruecklich als Pumpfoil eingestuft?

    Dann darf die GPS-only-Erkennung laufen, egal was die Datei als Sportart nennt. Der Grund ist
    ein gemeldeter Fall (Fahrer A, 07.09.2026): er zeichnet Pumpfoilen auf seiner Suunto im (Fall 2026-09-07-b)
    LAUF-Modus auf. Bis zum 05.09. las der Import die Sportart nicht aus der Datei, jede
    Suunto-Aufnahme galt als `pumpfoil` — und damit lief die GPS-only-Erkennung. Seit dem
    (richtigen!) Fix `4f3426ce` steht korrekt `running` in der Session, `running` ist hier
    absichtlich ausgeschlossen, und seine Laeufe wurden hart auf 0 gesetzt. In unseren eigenen
    gespeicherten Zahlen standen sie weiter drin: Session A hatte `longest_segment_s=894` und
    `farthest_segment_m=3610` — ein Lauf von 14:54 ueber 3,6 km, erkannt und verworfen. Er hatte
    die Sessions selbst auf Pumpfoil gestellt; das half nicht, weil die Schranke nur die
    DATEI-Sportart ansah.

    Absichtlich eng: NUR `owner`/`admin` (`sport_source`), nicht `sport_class` allgemein. Gemessen
    am 07.09.: 33 Sessions haben `sport_class='pumpfoil'` und `detection='none'`, aber nur 2 davon
    hat ein Mensch eingestuft. Die uebrigen 31 sind Voreinstellung — darunter 24 eines Nutzers mit
    Lauf-Aufnahmen von bis zu 2991 s / 9,2 km, eine davon auf einer Eisbahn. Genau davor schuetzt
    die Schranke, und genau die soll sie weiter aussortieren. Ueber Wasserflaechen zu gehen traegt
    hier nicht: nur 4 der 33 haben ueberhaupt ein Gewaesser, eines davon ist die Eisbahn.

    Dasselbe Prinzip wendet die Pipeline beim Fremdkraft-Urteil schon an (s. `judge_fremdkraft`):
    eine vom Menschen eingestufte Session hat die Frage beantwortet.
    """
    return ((getattr(session, "sport_source", None) or "") in ("owner", "admin")
            and (getattr(session, "sport_class", None) or "") == "pumpfoil")


# Bis zu diesem Zeitpunkt wurde ein FEHLGESCHLAGENER Overpass-Abruf als rings_json="" gecacht und
# hiess damit dauerhaft „hier ist kein Wasser" (Fix in 8b6e38f, 2026-08-01 08:34 +02). Solche
# Zeilen sind keine Aussage, sondern Narben einer Stoerung — sie werden EINMAL neu nachgeschlagen
# und dann ueberschrieben. Nichts wird geloescht: die Zeile wird aktualisiert und traegt danach ein
# frisches Datum, wird also nicht wieder angefasst. Stand 11.08.: 384 solche Zeilen, dazu 28 echte
# „kein Wasser" von nach dem Fix und 120 mit Ringen.
_CACHE_NARBEN_BIS = datetime(2026, 8, 1, 6, 34, tzinfo=timezone.utc)

# Nachschlagepunkt: nur Samples in Foil-/Paddel-Geschwindigkeit zaehlen. Darunter steht die Uhr
# (Pause, Auto-Parkplatz, Zuhause), darueber faehrt sie (Auto/Zug auf dem Heimweg).
WATER_POINT_SPEED_MPS = (1.0, 8.0)
WATER_POINT_MIN_SAMPLES = 20
WATER_POINT_AUTO_PUFFER_MS = 300_000   # 5 min um jede erkannte Autofahrt gehoeren nicht zum Suchpunkt (17.11.2026)


def ds_ueber_laeufe(segments: list) -> float | None:
    """Ø Speed (m/s) ueber die Punkte der fertigen Laeufe: Lauf-Schnitt (`avg_speed_mps` = Mittel der 3-s-Werte
    ueber track-Index i_start..i_end) gewichtet mit der Punktzahl — dasselbe Mittel wie frueher ueber die Maske,
    nur auf die Laeufe beschraenkt, die stehen bleiben. Ohne Indizes zaehlt die Dauer. Keine Laeufe -> None."""
    summe = gewicht = 0.0
    for s in segments:
        v = s.get("avg_speed_mps")
        if v is None:
            continue
        i0, i1 = s.get("i_start"), s.get("i_end")
        w = float(i1 - i0) if isinstance(i0, int) and isinstance(i1, int) and i1 > i0 else float(s.get("duration_s") or 0)
        if w <= 0:
            continue
        summe += w * float(v)
        gewicht += w
    return round(summe / gewicht, 2) if gewicht else None


def _water_lookup_point(gps_samples: list) -> tuple[float, float] | None:
    """Ort fuer die Wasser-Abfrage. Median NUR der bewegten Samples statt aller.

    Warum: der Median ALLER Punkte wandert dorthin, wo die Uhr am laengsten lag — nach der Session
    also nach Hause oder auf den Parkplatz. Befund Session A: Polygon bei 47.531,9.743 abgefragt, der (Fall 2026-08-11-d)
    Spot lag bei 47.510,9.752 -> 0 % Wasseranteil fuer ALLE sechs Laeufe, auch die echten. Die
    Korrektur `_clip_ends_to_water` lief damit ins Leere, ohne Schaden anzurichten, aber auch ohne
    Wirkung. Ein Geschwindigkeitsband trifft den Ort, an dem wirklich gefoilt/gepaddelt wurde, und
    braucht die Segmente noch nicht (die entstehen erst spaeter — Henne-Ei).
    """
    if not gps_samples:
        return None
    lo, hi = WATER_POINT_SPEED_MPS
    bewegt = [g for g in gps_samples
              if len(g) > 3 and g[3] is not None and lo <= float(g[3]) <= hi]
    quelle = bewegt if len(bewegt) >= WATER_POINT_MIN_SAMPLES else gps_samples
    return (float(np.median([g[1] for g in quelle])),
            float(np.median([g[2] for g in quelle])))


# Uferlinie ASYNCHRON (Jan, 19.11.2026: „es sollte halt nachgeliefert werden, aber nicht den ganzen prozess ausbremsen
# wenn die wasserlinie nicht bekannt ist, also async halt per update spaeter"). Anlass: Knoten ohne Overpass-Zugang warteten
# bis ~90 s je Upload auf die Abfrage (alle Instanzen x Wiederholungen); auch hier hing die iOS-App schon daran (14.10.).
# Die Uferlinie korrigiert nur Start/Ende der Laeufe (_clip_ends_to_water) — ohne sie ist die Auswertung gueltig, nur ohne
# diese Feinkorrektur. Deshalb: nicht im Cache -> sofort ohne rechnen, im Hintergrund holen, bei gefundenem Wasser die
# Session(s) einmal neu rechnen. Fehlschlag/kein Wasser -> nichts neu zu rechnen.
_WASSER_LOCK = threading.Lock()
_WASSER_OFFEN: dict[str, set[int]] = {}     # Raster-Schluessel -> Sessions, die nach dem Abruf neu gerechnet werden


def _water_lookup_key(gps_samples: list) -> tuple[str, float, float] | None:
    punkt = _water_lookup_point(gps_samples)
    if punkt is None:
        return None
    lat, lon = punkt
    return f"{round(lat, 3)},{round(lon, 3)}", lat, lon


def _water_cache_lesen(db: DbSession, key: str) -> tuple[bool, list | None]:
    """(Treffer?, Ringe). Treffer = es gibt eine gueltige Aussage im Cache (auch „kein Wasser")."""
    row = db.query(models.WaterPolygon).filter_by(grid_key=key).first()
    if row is None:
        return False, None
    if row.rings_json:
        return True, json.loads(row.rings_json)
    erstellt = row.created_at
    if erstellt is not None and erstellt.tzinfo is None:
        erstellt = erstellt.replace(tzinfo=timezone.utc)
    if erstellt is None or erstellt >= _CACHE_NARBEN_BIS:
        return True, None          # echtes „nachgeschaut, kein Wasser"
    return False, None             # Narbe aus der Stoerungszeit -> neu nachschlagen (s. _CACHE_NARBEN_BIS)


def _water_abfrage(lat: float, lon: float):
    """Nur die Netzabfrage (OHNE DB-Verbindung — Lauf 10). -> Ringe, [] (kein Wasser) oder None (fehlgeschlagen)."""
    from ..places import OverpassUnavailable, lookup_water_rings
    try:
        return lookup_water_rings(lat, lon) or []
    except OverpassUnavailable:
        return None


def _water_speichern(db: DbSession, key: str, rings: list) -> None:
    row = db.query(models.WaterPolygon).filter_by(grid_key=key).first()
    if row is not None:
        row.rings_json = json.dumps(rings) if rings else ""
        row.created_at = datetime.now(timezone.utc)   # frisches Datum -> gilt ab jetzt als Aussage
        db.commit()
    else:
        # ON CONFLICT DO NOTHING statt db.add (25.11.2026, oeffentlich): gleichzeitige Auswertungen am selben, noch nicht
        # gecachten Ort scheiterten sonst am Unique-Index. Hier (Knoten) schreibt nur der Wasser-Arbeiter, trotzdem gleich.
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        t = models.WaterPolygon.__table__
        db.execute(pg_insert(t).values(grid_key=key, rings_json=json.dumps(rings) if rings else "",
                                       created_at=datetime.now(timezone.utc))
                   .on_conflict_do_nothing(index_elements=["grid_key"]))
        db.commit()


def _water_nachholen(key: str, lat: float, lon: float) -> None:
    """Hintergrund: Uferlinie holen (ohne DB), dann cachen und bei Wasser die wartenden Sessions neu rechnen."""
    from ..db import SessionLocal
    try:
        rings = _water_abfrage(lat, lon)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Uferlinie abfragen %s", key)
        rings = None
    with _WASSER_LOCK:
        sids = _WASSER_OFFEN.pop(key, set())
    if rings is None:
        return                     # NICHT cachen: ein fehlgeschlagener Abruf ist keine Aussage ueber Wasser
    db = SessionLocal()
    try:
        _water_speichern(db, key, rings)
        if not rings:
            return
        for sid in sorted(sids):
            s = db.get(models.Session, sid)
            if s is None or s.deleted:
                continue
            try:
                run_analysis(db, s, final=True)
            except Exception:  # noqa: BLE001 - die Nachlieferung darf nichts kaputt machen
                logging.getLogger(__name__).exception("Uferlinie nachgeliefert, Neuberechnung Session %s", sid)
                db.rollback()
    finally:
        db.close()


_WASSER_ARBEITER = None


def _wasser_arbeiter():
    """EIN Arbeiter fuer alle Uferlinien-Abrufe (Lauf 10: keine Faden-Flut). Arbeiter-Faeden des Executors werden beim
    Prozessende abgewartet — Skripte verlieren die Korrektur nicht."""
    global _WASSER_ARBEITER
    if _WASSER_ARBEITER is None:
        from concurrent.futures import ThreadPoolExecutor
        _WASSER_ARBEITER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wasser")
    return _WASSER_ARBEITER


def _water_rings_cached(db: DbSession, gps_samples: list, session_id: int | None = None):
    """OSM-Wasserfläche (Polygon-Ringe) am Ort der Session, gecacht je ~111-m-Raster.
    Nicht im Cache: None zurueck und im Hintergrund holen (s. oben); `session_id` wird danach neu gerechnet, wenn Wasser
    gefunden wurde. Ohne `session_id` (Aufrufer ohne Session) wird nur der Cache gefuellt."""
    k = _water_lookup_key(gps_samples)
    if k is None:
        return None
    key, lat, lon = k
    treffer, rings = _water_cache_lesen(db, key)
    if treffer:
        return rings
    if db.info.get("nur_rechnen"):
        return None                # schatten.rechnen: das Nachholen rechnet mit eigener Sitzung neu und SCHRIEBE (31.12.2026)
    with _WASSER_LOCK:
        neu = key not in _WASSER_OFFEN
        _WASSER_OFFEN.setdefault(key, set())
        if session_id is not None:
            _WASSER_OFFEN[key].add(session_id)
    if neu:
        _wasser_arbeiter().submit(_water_nachholen, key, lat, lon)
    return None


def _foiling_mask_for_accel(segments: list[dict], n_samples: int, accel_hz: int) -> np.ndarray:
    """Bool-Maske über die Accel-Samples: True, wenn die Sample-Zeit in ein
    Foiling-Segment (GPS) fällt. So werden Pumps nur während des Foilens gezählt."""
    mask = np.zeros(n_samples, dtype=bool)
    if n_samples == 0:
        return mask
    t_ms = np.arange(n_samples) / float(accel_hz) * 1000.0
    for seg in segments:
        mask |= (t_ms >= seg["t_start_ms"]) & (t_ms <= seg["t_end_ms"])
    return mask


def _fill_pump_hz(
    pump_hz: list,
    gps_t: np.ndarray,
    pts: np.ndarray,
    t_start_ms: float,
    t_end_ms: float,
    window_s: float = 5.0,
) -> None:
    """Trägt für jeden Trackpunkt innerhalb [t_start_ms, t_end_ms] die lokale
    Pump-Frequenz (Hz) in pump_hz ein. Frequenz = Pump-Peaks in einem ±window_s/2-
    Fenster, normiert auf die tatsächlich abgedeckte Zeit (Rand-robust). Gefenstert
    statt 1/Intervall -> einzelne Fehl-Peaks sprengen die Skala nicht."""
    if gps_t.size == 0:
        return
    pts = np.sort(np.asarray(pts, dtype=float))
    half = window_s * 1000.0 / 2.0
    i0 = int(np.searchsorted(gps_t, t_start_ms))
    i1 = int(np.searchsorted(gps_t, t_end_ms, side="right"))
    for idx in range(i0, min(i1, gps_t.size)):
        t = gps_t[idx]
        lo = max(t - half, t_start_ms)
        hi = min(t + half, t_end_ms)
        span_s = (hi - lo) / 1000.0
        if span_s <= 0:
            continue
        cnt = int(np.count_nonzero((pts >= lo) & (pts <= hi)))
        pump_hz[idx] = round(cnt / span_s, 3)


# --- Aussortierte Läufe: Zeitfenster statt Lauf-Index ---------------------------------
# Ein Lauf-Index taugt nicht als Anker: jede Neuanalyse nummeriert die Läufe neu (Detektor-
# Update -> „Lauf 18" ist plötzlich ein anderer). Gespeichert wird deshalb das ZEITFENSTER
# des Laufs (ms ab Session-Start, gleiche Basis wie trim_*).
EXCLUDE_MARGIN_MS = 1000  # Sicherheitsrand je Seite: Rand-Samples des Laufs sicher mit raus


def excluded_windows(session: "models.Session") -> list[tuple[int, int]]:
    """Aussortierte Zeitfenster der Session als [(start_ms, end_ms), …] (ms ab Session-Start).
    Kaputtes/leeres JSON -> keine Fenster (die Analyse darf daran nie scheitern)."""
    raw = getattr(session, "excluded_ranges", None)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    out: list[tuple[int, int]] = []
    for item in data if isinstance(data, list) else []:
        try:
            a, b = int(item[0]), int(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if b > a:
            out.append((max(a, 0), b))
    return sorted(out)


def auto_fahrt_fenster(session: "models.Session") -> list[tuple[int, int, float]]:
    """Automatisch erkannte Autofahrten, die NICHT zurueckgeholt wurden: [(start_ms, end_ms, kmh)]."""
    try:
        f = json.loads(getattr(session, "auto_fahrten", None) or "[]")
        keep = [(int(x[0]), int(x[1])) for x in json.loads(getattr(session, "fremdkraft_keep", None) or "[]")]
    except (ValueError, TypeError, IndexError):
        return []
    out = []
    for x in f if isinstance(f, list) else []:
        try:
            a, b, p = int(x[0]), int(x[1]), float(x[2])
        except (TypeError, ValueError, IndexError):
            continue
        if b > a and not any(ka < b and kb > a for ka, kb in keep):
            out.append((a, b, p))
    return out


def analyse_ausschluss(session: "models.Session") -> list[tuple[int, int]]:
    """Alles, was die ANALYSE weglaesst: die vom Nutzer aussortierten Fenster plus die aktiven
    Autofahrten. Fuer jede Rechnung, die Zeit und Track-Index ineinander umrechnet — alle muessen
    dieselbe Menge nehmen, sonst sitzen Marker daneben. Die Liste mit den Knoepfen „wieder
    aufnehmen" bleibt bei `excluded_windows` (nur die eigenen)."""
    alle = sorted(excluded_windows(session) + [(a, b) for a, b, _ in auto_fahrt_fenster(session)])
    out: list[tuple[int, int]] = []
    for a, b in alle:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def dump_excluded_windows(wins: list[tuple[int, int]]) -> str | None:
    """Fensterliste -> JSON-Text für sessions.excluded_ranges (leer -> NULL)."""
    return json.dumps([[int(a), int(b)] for a, b in sorted(wins)]) if wins else None


AUTO_TRIM_MARGIN_MS = 15000  # 15 s Puffer vor erstem Start / nach letztem Ende
# UNTERGRENZEN, unter denen lieber GAR NICHT zugeschnitten wird (Jans OK, 21.09.2026).
#
# Der Zuschnitt setzt auf „erster erkannter Lauf − 15 s bis letzter + 15 s". Findet die Erkennung
# nur EINEN kurzen Lauf, schneidet er alles andere weg — auch echte Fahrt. Im Bestand gemessen:
# 81 Sessions von 48 Nutzern behielten unter 2 Minuten aus einer Aufnahme ueber 10 Minuten, und
# ALLE 81 hatten genau einen erkannten Lauf. Bei 59 davon liegen mindestens 20 s echte Fahrt
# (>2 m/s) ausserhalb des Fensters, zusammen 188 Minuten bei 38 Nutzern; Extremfall Session A mit (Fall 2026-09-21-m)
# 22 Minuten draussen gegen 89 Sekunden drin. Sichtbar wird es als absurde Gesamtstrecke — Session B
# stand mit 70 m fuer eine 100-Minuten-Aufnahme da.
#
# Die Abwaegung ist einseitig: ein FEHLENDER Zuschnitt kostet etwas Autofahrt im Bild, ein
# FALSCHER die halbe Session. Also im Zweifel nicht zuschneiden.
AUTO_TRIM_MIN_ANTEIL = 0.10     # weniger als 10 % der Aufnahme uebrig -> nicht zuschneiden
AUTO_TRIM_MIN_FENSTER_MS = 120000   # ... oder weniger als 2 Minuten absolut


def maybe_auto_trim(db: DbSession, session: "models.Session") -> bool:
    """Setzt den Zuschnitt automatisch auf [erster Lauf-Start, letztes Lauf-Ende]
    (+ Puffer), wenn noch kein (manueller) Trim gesetzt ist. So fällt z. B. die
    Auto-Heimfahrt vor/nach der Foil-Session raus (auch fürs Veröffentlichen).
    Gibt True zurück, wenn ein Trim gesetzt wurde (-> neu analysieren)."""
    if session.trim_start_ms is not None or session.trim_end_ms is not None:
        return False
    # NUR Pumpfoil-Sessions zuschneiden (Jan, 10.09.2026: „wenn wir kein Pumpfoil erkennen, dann
    # sollte die Erkennung auch gar nix trimmen … bei seinen Sessions hat er ja selber als Wingfoil
    # eingestuft und dann soll auch nichts getrimmt werden anhand irgendeiner Pumpfoilerkennung.
    # Das ist doch völlig fehl am Platz dann.").
    #
    # Der Zuschnitt setzt auf „erster Lauf minus 15 s" — und „Lauf" heisst hier: was die
    # PUMPFOIL-Erkennung findet. Bei einer anderen Sportart findet sie zu wenig, und dann schneidet
    # sie echte Fahrzeit weg. Belegt an Session A (sport_class=wingfoil, Feedback 08.09.): seine (Fall 2026-09-10-h)
    # ersten 9 Minuten / 2,3 km wurden nicht als Lauf erkannt, der Zuschnitt begann bei 792 s, und
    # die Fahrt tauchte danach nur noch als „langer Startversuch" auf der Karte auf — genau das hat
    # er gemeldet. Im Bestand traf es 94 Sessions, im Extremfall (Session B) drei Stunden.
    #
    # NULL = Pumpfoil (Vorgabe), s. lib/sportClass.ts und community.py. Die zweite Haelfte von Jans
    # Regel — ohne erkannte Laeufe gar nicht trimmen — steht schon unten (`if not segs`).
    if (session.sport_class or "pumpfoil") != "pumpfoil":
        return False
    res = db.query(models.AnalysisResult).filter_by(session_id=session.id).first()
    segs = json.loads(res.segments_json) if res and res.segments_json else []
    if not segs:
        return False
    first = min(int(s["t_start_ms"]) for s in segs)
    last = max(int(s["t_end_ms"]) for s in segs)
    # STARTVERSUCHE MITZAEHLEN. Sie liegen typisch VOR dem ersten geglueckten Start — genau in
    # dem Bereich, den der Zuschnitt sonst wegnimmt. Sie werden ohnehin auf dem ungetrimmten Satz
    # gerechnet (`attempt_distances`, Jans Fix vom 02.09.), es ist also nur eine Frage der
    # Verwendung. Ohne das bleibt der Zuschnitt bei „21-mal angeschoben, beim 22. gestanden"
    # hinter allen 21 Versuchen zurueck.
    try:
        from .gps import SENSITIVITY_PRESETS, analyze_gps
        _roh = storage.load_gps(session.session_uuid)
        if _roh:
            _v = analyze_gps(_roh, gps_hz=session.gps_hz or 1,
                             **(SENSITIVITY_PRESETS.get("attempts") or {}))
            for _sg in (_v.get("segments") or []):
                _a, _b = int(_sg["t_start_ms"]), int(_sg["t_end_ms"])
                if _b > _a:
                    first = min(first, _a)
                    last = max(last, _b)
    except Exception:
        pass        # Ein Fehler hier darf den Zuschnitt nie kippen — dann eben nur die Laeufe.
    new_start = max(0, first - AUTO_TRIM_MARGIN_MS)
    new_end = last + AUTO_TRIM_MARGIN_MS
    # Nur trimmen, wenn dadurch wirklich nennenswert etwas wegfällt (>30 s).
    gps = storage.load_gps(session.session_uuid)
    total_end = int(gps[-1][0]) if gps else new_end
    if new_start < 30000 and new_end > total_end - 30000:
        return False
    # ... und NICHT, wenn davon zu wenig uebrig bliebe (s. AUTO_TRIM_MIN_*). Beide Schranken
    # zusammen: der Anteil faengt die langen Aufnahmen, die absolute Zahl die kurzen.
    fenster = new_end - new_start
    if total_end > 0 and (fenster < AUTO_TRIM_MIN_FENSTER_MS
                          or fenster < AUTO_TRIM_MIN_ANTEIL * total_end):
        return False
    session.trim_start_ms = new_start
    session.trim_end_ms = new_end
    session.trim_auto = True        # von der Automatik, nicht vom Nutzer (s. models.trim_auto)
    db.commit()
    return True


def abschliessend_auswerten(db: DbSession, session: "models.Session") -> None:
    """Die ABSCHLIESSENDE Auswertung samt Zuschnitt — an jeder Stelle, die final auswertet.

    Ein AUTOMATISCH gesetzter Zuschnitt (`trim_auto`) wird dabei jedes Mal neu bestimmt: erst
    verwerfen, dann auf der ganzen Aufnahme rechnen, dann neu zuschneiden. Ein vom Nutzer gesetzter
    bleibt, wie er ist.

    WARUM (27.09.2026, Session A): der Upload einer Apple Watch stockte nach 131 von 2041 (Fall 2026-09-27-i)
    Chunks. Nachts schloss der Aufraeum-Timer die Session mit diesen ersten 22 Minuten ab, der
    Zuschnitt landete auf 3,9–21,9 min. Am Morgen kam der Rest, die Uhr schloss sauber ab — aber
    `maybe_auto_trim` sah „schon zugeschnitten" und rechnete nicht neu. Zwei Stunden Fahrt lagen
    ausserhalb, seine laengsten Laeufe (180, 145, 126 m) standen nur als Startversuche da. Jan:
    „dann muss ja nach weiteren uploads nochmal korrigiert werden, da fehlt der automatismus".
    """
    if session.trim_auto and (session.trim_start_ms is not None or session.trim_end_ms is not None):
        session.trim_start_ms = None
        session.trim_end_ms = None
        session.trim_auto = False
        db.commit()
    run_analysis(db, session, final=True)
    if maybe_auto_trim(db, session):
        run_analysis(db, session, final=True)
    if brett_automatik(db, session):
        run_analysis(db, session, final=True)


def brett_automatik(db: DbSession, session: "models.Session") -> bool:
    """Handy-Aufnahme nach der abschliessenden Analyse selbst auf „am Brett" stellen, wenn Lage UND
    Starrheit es eindeutig sagen (Regel + Messung bei `brett_auto_urteil` in api/sessions.py).
    True = umgestellt, der Aufrufer rechnet dann mit den Brett-Regeln neu.

    Nur solange niemand entschieden hat: `placement == "phone"` (so meldet sich jeder
    Handy-Recorder) und `placement_quelle` leer. Wer „am Brett" herausnimmt oder „phone"
    bestaetigt, setzt `placement_quelle = "nutzer"` — danach nie wieder automatisch."""
    if session.placement != "phone" or session.placement_quelle is not None:
        return False
    try:
        from ..api.sessions import brett_auto_urteil, brett_merkmale
        db.refresh(session)
        m = brett_merkmale(session)
        if not brett_auto_urteil(m):
            return False
        session.placement = "board"
        session.placement_quelle = "auto"
        db.commit()
        logging.getLogger(__name__).info(
            "Brett-Automatik: Session %s auf board (Achse %s°, Streuung %s° ueber %s Laeufe, Hub %s)",
            session.id, m.get("achse_deg"), m.get("streu_deg"), m.get("streu_laeufe"), m.get("hub_anteil"))
        return True
    except Exception:  # noqa: BLE001 - die Automatik darf die Auswertung nie brechen
        db.rollback()
        logging.getLogger(__name__).exception("Brett-Automatik fuer Session %s", session.id)
        return False


def attempt_distances(gps_samples, gps_hz) -> list:
    """Lauf-Distanzen unter dem 'attempts'-Preset (lockere Startversuch-Erkennung, ab ~8 km/h →
    keine Landgänge) — NUR für die Start-Erfolgsquote-Anzeige. Reine GPS-Segmentierung, erfasst
    auch kurze Fehlstartversuche, die die kanonische On-Foil-Erkennung nicht als Lauf zählt.
    Beeinflusst KEINE anderen Stats/Rekorde/Community.

    ERWARTET die GANZE Aufnahme (ohne Zuschnitt, aber ohne aussortierte Bereiche) — s. den
    Aufrufer. Wer hier den getrimmten Satz uebergibt, zaehlt genau die Fehlversuche NICHT, um
    die es geht: der Auto-Zuschnitt beginnt beim ersten GEGLUECKTEN Start."""
    from .gps import SENSITIVITY_PRESETS
    if not gps_samples:
        return []
    try:
        kw = SENSITIVITY_PRESETS.get("attempts") or {}
        r = analyze_gps(gps_samples, gps_hz=gps_hz or 1, **kw)
        return [round(float(s["distance_m"]), 1) for s in (r.get("segments") or [])
                if s.get("distance_m") is not None]
    except Exception:
        return []


def gleit_anzeige(ps, ohne_luecke, ende_ms: float, gps_t, versatz_ms: float = 0.0) -> list:
    """Gleitphasen eines Laufs zum Einblenden: [[Start-Index, End-Index, Dauer s, Start Session-ms], ...].

    `ps` sortierte Pump-Zeiten (ms, Zuschnitt-Basis), `ohne_luecke[k]` = zwischen Pump k und k+1 lagen
    durchgehend echte Messwerte, `ende_ms` = Laufende (bzw. Ende der Beschleunigungsdaten), `gps_t`
    Zeit je Track-Punkt, `versatz_ms` = Zuschnitt (Zuschnitt-Basis -> Session-ms, fuer die Uhrzeit
    unter der Karte; Wanduhr daraus wie bei den Laeufen ueber die Pausen). Zwischen zwei Pumps und vom letzten Pump bis zum Ende, je
    GLIDE_SHOW_MIN_S..GLIDE_SHOW_MAX_S. Der Anlauf vor dem ersten Pump ist der Start, kein Gleiten."""
    if len(ps) == 0 or len(gps_t) == 0:
        return []
    zeige = []
    for k in range(len(ps) - 1):
        d = float(ps[k + 1] - ps[k]) / 1000.0
        if GLIDE_SHOW_MIN_S <= d <= GLIDE_SHOW_MAX_S and ohne_luecke[k]:
            zeige.append((float(ps[k]), float(ps[k + 1]), d))
    d = (float(ende_ms) - float(ps[-1])) / 1000.0
    if GLIDE_SHOW_MIN_S <= d <= GLIDE_SHOW_MAX_S:
        zeige.append((float(ps[-1]), float(ende_ms), d))
    n = len(gps_t)
    return [[int(np.clip(np.searchsorted(gps_t, a), 0, n - 1)), int(np.clip(np.searchsorted(gps_t, b), 0, n - 1)),
             round(d, 1), int(round(a + versatz_ms))] for a, b, d in zeige]


# PUMPFOIL JA/NEIN UNABHAENGIG VON DER EMPFINDLICHKEIT (Jan, 12.10.2026: „zur erkennung ob eine session
# aussortiert wird sollten wir immer die light-methode verwenden … fuer die lauf vs. Startversuch-
# erkennung die Profileinstellung"). Findet die Einstellung des Besitzers KEINEN Lauf, rechnet die
# Analyse zusaetzlich mit der EMPFINDLICHSTEN Stufe („attempts", ab ~8 km/h, 2 s); findet die etwas,
# gilt die Session als Pumpfoil — mit 0 Laeufen und ihren Startversuchen. Zuerst war es „light" mit
# „mind. 2 Laeufe oder einer >= 8 s"; Jan am selben Abend: „auch sessions mit nur Startversuchen,
# insbesondere anfaenger freuen sich doch darueber … lieber zuviele als zu wenige, aussortieren oder
# loeschen kann jeder selber". Trockenlauf dazu: 44 Sessions von 28 Fahrern zusaetzlich.
# Einzige Bremse: OHNE Accel kein „Lauf" ueber 10 min unter 12 km/h (Paddeln/SUP, nicht Pumpen) —
# mit Accel entscheidet das Modell.
ERKENNUNG_STUFE = "attempts"
LIGHT_MIN_LAEUFE = 1
LIGHT_MIN_EINZEL_S = 0.0
PADDEL_MAX_S = 600.0
PADDEL_UNTER_KMH = 12.0


def pumpfoil_per_light(segmente: list[dict], detection: str) -> tuple[bool, str]:
    """Reicht das Ergebnis der empfindlichsten Stufe, um die Session als Pumpfoil zu zaehlen? -> (ja, Grund).
    Rein, getestet in tests/test_pumpfoil_light.py."""
    if detection not in ("model", "gps_only") or not segmente:
        return False, "keine Laeufe"
    dauern = [float(g.get("duration_s") or 0.0) for g in segmente]
    if not (len(segmente) >= LIGHT_MIN_LAEUFE or max(dauern) >= LIGHT_MIN_EINZEL_S):
        return False, "nur ein kurzer Lauf"
    if detection == "gps_only":
        for g, d in zip(segmente, dauern):
            if d > PADDEL_MAX_S and float(g.get("avg_speed_mps") or 0.0) * 3.6 < PADDEL_UNTER_KMH:
                return False, "Paddeln (langer langsamer Lauf ohne Accel)"
    return True, f"{len(segmente)} Startversuch(e) mit der empfindlichsten Stufe"


def _brett_regeln_schreiben(db: DbSession, session, result, sens: str) -> None:
    """Brett-Regeln auf die gespeicherten Laeufe anwenden und Summen/Bestwerte nachziehen."""
    from .brett_anwenden import anwenden
    from .brett_regeln import REGEL_VERSION
    from .preview import build_track_preview
    segs = json.loads(result.segments_json or "[]")
    coords = (json.loads(result.track_geojson or "{}").get("geometry") or {}).get("coordinates") or []
    erg = anwenden(db, session, segs, len(coords))
    if erg is None:
        return
    segs = erg["segments"]
    result.segments_json = json.dumps(segs)
    result.low_end_json = None   # Laeufe koennen sich geaendert haben -> Low End neu rechnen lassen
    result.hr_foil_json = None   # Ø Puls auf dem Foil ebenso (api/sessions.py _hr_foil)
    result.foiling_time_s = erg["foiling_time_s"]
    if result.pump_count is not None:
        result.pump_count = erg["pump_count"]
        result.avg_cadence_hz = erg["avg_cadence_hz"]
    metrics = json.loads(result.metrics_json or "{}")
    metrics.update({"avg_pump_hz": erg["avg_cadence_hz"], "brett_regel": REGEL_VERSION, "gleit_s": erg["gleit_s"]})
    result.metrics_json = json.dumps(metrics)
    for k, sk in (("duration", "duration_s"), ("glide", "longest_glide_s")):
        best = (0.0, None)
        for j, seg in enumerate(segs):
            v = seg.get(sk) or 0.0
            if v > best[0]:
                best = (v, j)
        setattr(result, f"best_{k}_s", best[0])
        setattr(result, f"best_{k}_idx", best[1])
    result.track_preview = build_track_preview(coords, segs)
    # Preset-Cache der aktiven Stufe mitziehen — die Detailansicht liest bei „nicht normal" von dort.
    if result.sensitivity_json:
        cache = json.loads(result.sensitivity_json) or {}
        if sens in cache:
            cache[sens].update({"foiling_time_s": erg["foiling_time_s"], "segments": segs})
            result.sensitivity_json = json.dumps(cache)
    db.commit()


def gps_only_max_mps(sport_class: str | None) -> float:
    """Tempogrenze fuer „ist Foilen" OHNE Bewegungsdaten (geglaetteter Max der Session). Pumpfoil 30 km/h (darueber =
    angetrieben). Sportarten mit eigenen Grenzen (sportarten.json: Wing, Kite, Parawing …) nehmen ihre Lauf-Spitze, nie
    weniger als 30 km/h — vorher galt 30 km/h fuer alle, und Wing-/Kitefoil-Sessions ohne Accel fielen aus Spot-Listen
    und Bestenlisten (Jan 19.11.2026: „die sind ja schneller als 30km/h", Wingfoil-Session A). (Fall 2026-11-19-b) """
    from .gps import PUMPFOIL_GPS_MAX_MPS, SPORT_GRENZEN
    g = SPORT_GRENZEN.get(sport_class or "pumpfoil")
    return max(PUMPFOIL_GPS_MAX_MPS, g[1] / 3.6) if g else PUMPFOIL_GPS_MAX_MPS


def run_analysis(db: DbSession, session: "models.Session", final: bool = True,
                 erzwingen: bool = False) -> "models.AnalysisResult":
    """Auswertung ueber den Rechenweg der Sportart (analysis/rechenwege): setzt ihn fuer den ganzen Lauf und rechnet mit
    dem Kern dieses Rechenwegs — Fassung 001 ist `_run_analysis_001` unten. Siehe dort fuer Einzelheiten."""
    from .rechenwege import aktiv
    with aktiv(session):
        kern = modul("kern") if _hat_kern(session) else None
        if kern is not None:
            return kern.run_analysis(db, session, final=final, erzwingen=erzwingen)
        return _run_analysis_001(db, session, final=final, erzwingen=erzwingen)


def _hat_kern(session) -> bool:
    """Ersetzt der Rechenweg dieser Session den Kern selbst (`bausteine/kern_<NNN>.py`)?"""
    from .rechenwege import _AKTIV, datei_fuer
    a = _AKTIV.get()
    return bool(a and datei_fuer(a[0], "kern", a[1]))


def _run_analysis_001(db: DbSession, session: "models.Session", final: bool = True,
                      erzwingen: bool = False) -> "models.AnalysisResult":
    """Kern Fassung 001. Lädt die Rohdaten der Session, rechnet die Analyse und persistiert das Ergebnis.

    final=False: Zwischenanalyse während noch laufender Aufnahme -> Status 'live'
    (Session wächst noch, kann mehrfach neu gerechnet werden). final=True: abgeschlossen.

    `session.auswertung_fest` (von Hand gesetzter Sonderfall, Jan 11.11.2026): vorhandene Auswertung bleibt, es wird
    NICHTS neu gerechnet — ausser `erzwingen=True` (Admin). Anlass: zurueckgeholte Laeufe eines Kindes (alte Erkennung),
    die jede Neuauswertung, z. B. nach einer Umstellung der Empfindlichkeit, wieder entfernt haette.
    """
    if getattr(session, "auswertung_fest", False) and not erzwingen:
        vorhanden = db.query(models.AnalysisResult).filter_by(session_id=session.id).first()
        if vorhanden is not None:
            logging.getLogger(__name__).info("Session %s: Auswertung festgehalten — nicht neu gerechnet", session.id)
            return vorhanden
    gps_samples = storage.load_gps(session.session_uuid)
    gps_roh = gps_samples   # ungeschnitten, Session-ms — fuer die Sportart-Regel (sportregel.py)
    accel = storage.load_accel(session.session_uuid)
    # OHNE ROH-DATEN NIE UEBERSCHREIBEN (Jan, 11.11.2026: „wichtiger ist das es nicht ausversehen oder ungewollt passiert"):
    # Fehlt der Roh-Daten-Ordner (verschwunden, geloescht, nie angekommen), haette eine Neuauswertung eine vorhandene
    # Auswertung mit „keine Position" ersetzt — so geschehen bei 8 Sessions in der Neuauswertung vom 11.11. Eine NEUE
    # Session ohne Daten (noch kein Chunk da) rechnet weiter wie bisher, weil es dort nichts zu verlieren gibt.
    if not gps_samples and getattr(accel, "shape", (0,))[0] == 0:
        vorhanden = db.query(models.AnalysisResult).filter_by(session_id=session.id).first()
        if vorhanden is not None and (vorhanden.track_geojson or vorhanden.num_runs):
            logging.getLogger(__name__).warning(
                "Session %s: keine Roh-Daten — vorhandene Auswertung bleibt (nicht neu gerechnet)", session.id)
            return vorhanden
    accel_roh = accel   # ungeschnitten, vor dem Raster — fuer die Startversuche (startversuche.py)

    # Autofahrten aus den ROHEN Punkten (ganze Aufnahme), bevor irgendetwas zugeschnitten wird —
    # sie wirken danach wie aussortierte Fenster (analyse_ausschluss). Je Sportart eigene Schwelle,
    # bei „other" (Rad, Laufen) gar nicht. Eine Rechnung, die hier scheitert, darf die Analyse nie
    # kosten.
    try:
        _m_autofahrt = modul("autofahrt")
        _fahrten, _spitze_fuer = _m_autofahrt.fahrten, _m_autofahrt.spitze_fuer
        _sp = _spitze_fuer(session.sport_class)
        _f = _fahrten(gps_samples, _sp) if _sp is not None else []
        session.auto_fahrten = json.dumps([[int(a), int(b), float(p)] for a, b, p in _f]) if _f else None
    except Exception:
        logging.getLogger(__name__).exception("Autofahrt-Erkennung fehlgeschlagen fuer Session %s", session.id)

    # Effektive Accel-Rate GENERISCH aus den Daten bestimmen (quellen-unabhängig): die Accel läuft
    # während der Aufnahme mit dem GPS mit (beide ab Start-Druck), also ist samples/GPS-Dauer die
    # WAHRE Rate — und ihre Verwendung synchronisiert Accel↔GPS exakt (Accel-Ende = GPS-Ende), damit
    # die Pump-Positionen an den richtigen GPS-Zeitpunkten sitzen. Wichtig: das gilt nur, wenn die
    # Accel-Spur die ganze Session abdeckt. Ist sie deutlich zu kurz bei EIGENTLICH modellfähiger
    # Rate (abgebrochene Aufzeichnung), NICHT strecken -> getaggte Rate behalten, Accel deckt nur
    # den Anfang ab (Rest via Accel-Abdeckungs-Cap bei den Gleitphasen).
    # --- EINE Accel-Zeitachse, dann auf ein GLEICHMÄSSIGES Raster ---------------------------
    # Alles Nachgelagerte rechnet `index = t * accel_hz`: die Foiling-Maske
    # (_foiling_mask_for_accel), die Pump-Fenster je Lauf (unten), die ML-Features
    # (foil_model.extract_features) und die Impuls-Erkennung (detect_jumps). Diese Annahme war
    # FALSCH, sobald die echte Rate von einer Durchschnittsrate abweicht — und sie tut das, sobald
    # die Uhr ihre Rate wechselt. Belegt an Session A (Wear, docs/DATA-PIPELINE.md §9.1/§9.2): echte (Fall 2026-08-10-ae)
    # 50,19 Hz gegen eine Durchschnittsrate von 49,041 Hz ergaben mitten in der Session **124 s**
    # Versatz -> der Detektor las Stillstand zwischen zwei Läufen, dadurch „die Pumps hören mitten
    # im Lauf auf" und eine 45-s-Gleitphase, die es nie gab.
    #
    # Statt die vier Umrechnungsstellen einzeln zu flicken, wird die Annahme hier WAHR gemacht:
    # timebase.py liefert die belastbarste Achse (t0_ms je Chunk > gemessene Rate > getaggte), und
    # der Accel wird auf ein exakt gleichmäßiges Raster dieser Rate gelegt. Wo die Achse schon
    # gleichmäßig war (measured_rate/uncertain — arange(n)/hz), ist das Raster identisch und die
    # Umsetzung ein No-Op; Zahlen ändern sich nur dort, wo die Wahrheit vorher verfehlt wurde.
    #
    # Der Ausschluss (excluded_ranges) wird hier bewusst NICHT an die Achse gegeben: er wirkt
    # weiter nur auf die GPS-Punkte (s. unten), damit der Accel das Trim-Fenster lückenlos
    # abdeckt und `index = t * accel_hz` gilt. Das ist die bisherige Semantik.
    _m_timebase = modul("timebase")
    _accel_chunk_counts, accel_t0, accel_t1, build_timebase, garmin_achse_versatz_ms = _m_timebase._accel_chunk_counts, _m_timebase.accel_t0, _m_timebase.accel_t1, _m_timebase.build_timebase, _m_timebase.garmin_achse_versatz_ms

    ts0, ts1 = session.trim_start_ms, session.trim_end_ms
    lo = ts0 if ts0 is not None else 0
    hi = ts1 if ts1 is not None else (gps_samples[-1][0] if gps_samples else 0)

    accel_hz = float(session.accel_hz or 0.0)
    timebase_source = "none"
    accel_echt = None   # je Rasterpunkt: echter Messwert in der Naehe? (s. unten)
    accel_pausen = None  # Sensor-Pausen (timebase.PAUSE_*): Fenster mit echten Messwerten, Session-ms; None = keine
    if accel.shape[0] > 0 and gps_samples:
        _tb = build_timebase(
            gps_samples, accel, session.accel_scale, session.accel_hz,
            chunk_counts=_accel_chunk_counts(session.session_uuid),
            t0_by_index=accel_t0(session),
            trim_start_ms=lo, trim_end_ms=hi, excluded_ranges=None,
            accel_luecken=storage.accel_luecken(session.session_uuid),
            t1_by_index=accel_t1(session),
            uuid=session.session_uuid,
        )
        timebase_source = _tb.source
        accel_pausen = getattr(_tb, "abdeckung", None)
        if _tb.has_accel and _tb.accel_hz and _tb.accel_hz > 0:
            accel_hz = round(float(_tb.accel_hz), 3)
            # Raster ab dem Trim-Beginn (= re-basierte Zeit 0), Schritt 1/accel_hz.
            src_ms = _tb.t_accel_ms - float(lo)
            n_grid = int(max(hi - lo, 0) / 1000.0 * accel_hz) + 1
            grid_ms = np.arange(n_grid) / accel_hz * 1000.0
            pick = np.clip(np.searchsorted(src_ms, grid_ms), 0, src_ms.size - 1)
            accel = _tb.accel[pick]
            # WO GIBT ES WIRKLICH MESSWERTE? (30.09.2026, Session A: 22,8 s „Gleitphase" in (Fall 2026-09-30-aa)
            # einem Lauf ganz OHNE Beschleunigung.) Das Raster reicht immer ueber das ganze
            # Zeitfenster; wo Accel fehlt (Upload unvollstaendig, Luecke zwischen Bloecken),
            # wiederholt `pick` den naechsten Messwert. Der Bandpass macht daraus Nachschwinger,
            # `find_pumps_cadence` zaehlt ein paar davon als Pumps, und die Luecken dazwischen
            # wurden zu Rekord-Gleitphasen. `accel_echt` markiert je Rasterpunkt, ob ein echter
            # Messwert naeher als zwei Abtastschritte liegt — Pumps und Gleitphasen zaehlen nur dort.
            links = src_ms[np.clip(pick - 1, 0, src_ms.size - 1)]
            abstand = np.minimum(np.abs(src_ms[pick] - grid_ms), np.abs(links - grid_ms))
            accel_echt = abstand <= max(2000.0 / accel_hz, 250.0)
        else:
            accel = accel[0:0]

    # Startversuche werden ueber die GANZE Aufnahme gezaehlt — VOR dem Zuschnitt (Jans
    # Entscheidung 02.09.). Grund: `maybe_auto_trim` setzt den Zuschnitt automatisch auf
    # „erster Lauf − 15 s", und genau davor liegen die Fehlversuche, bis der erste Start sass.
    # Wer 20-mal anschiebt und beim 21. steht, hat 1/21 und nicht 1/1. Gemessen ueber die 40
    # neuesten zugeschnittenen Sessions: +7 % Versuche, im Extremfall Session A 1/1 -> 1/44. (Fall 2026-09-02-h)
    #
    # ABER NUR beim AUTO-Zuschnitt (Jan, 04.09.). Hat der NUTZER zugeschnitten, bleibt es beim
    # gewaehlten Fenster: dort liegen ausserhalb Autofahrten, vergessene Stopps und Wege zum
    # Spot, die er ausdruecklich weggeschnitten hat — die als „Startversuche" zu zaehlen waere
    # genau der Fehler in der anderen Richtung. `trim_auto` unterscheidet die beiden Faelle;
    # ist es unbekannt (NULL) und ein Zuschnitt gesetzt, gilt der Zuschnitt (vorsichtiger Weg).
    manuell_zugeschnitten = ((session.trim_start_ms is not None or session.trim_end_ms is not None)
                             and session.trim_auto is not True)
    gps_fuer_versuche = [list(x) for x in gps_samples]

    # GPS aufs Fenster filtern + auf 0 re-basen -> alle nachfolgenden Berechnungen sehen nur den Teil.
    if (ts0 is not None or ts1 is not None) and gps_samples:
        gps_samples = [[s[0] - lo] + list(s[1:]) for s in gps_samples if lo <= s[0] <= hi]
        # Beim MANUELLEN Zuschnitt zaehlen die Versuche nur innerhalb (s. oben).
        if manuell_zugeschnitten:
            gps_fuer_versuche = [list(x) for x in gps_samples]

    # Aussortierte Läufe (excluded_ranges): dieselbe Mechanik wie der Trim, nur mehrere
    # Fenster — und auch MITTEN in der Session (vergessene Stopp-Taste: Autofahrt zwischen
    # zwei Spots, Schleppen durch ein Boot, Kind auf dem Board). Die GPS-Punkte im Fenster
    # fallen weg; die entstehende Zeitlücke wirkt wie ein GPS-Dropout, deshalb trennt sie
    # (GAP_SPLIT_S) die Läufe davor/danach sauber, statt sie zu verbinden. Accel bleibt
    # unangetastet: ihr Index IST die Zeit (index = t * accel_hz), sie bleibt also zu den
    # verbleibenden GPS-Punkten synchron. Kein Detektor-Parameter wird angefasst.
    _excl = analyse_ausschluss(session)
    if _excl and gps_fuer_versuche:
        # Die Kopie ist NICHT re-based -> die Fenster gelten hier unveraendert (Session-ms). Ausnahme: beim MANUELLEN
        # Zuschnitt ist sie es doch (s. oben) — dann um den Zuschnitt verschieben (bis 25.10. fehlte das, die Fenster
        # lagen dort um trim_start_ms daneben; betraf nur die Zahl der Startversuche).
        _vo = float(lo) if (manuell_zugeschnitten and (ts0 is not None or ts1 is not None)) else 0.0
        gps_fuer_versuche = [x for x in gps_fuer_versuche
                             if not any(a <= x[0] + _vo <= b for a, b in _excl)]
    if _excl and gps_samples:
        _off = (ts0 or 0) if (ts0 is not None or ts1 is not None) else 0  # GPS ist beim Trim auf 0 re-based
        _wins = [(a - _off, b - _off) for a, b in _excl]
        gps_samples = [s for s in gps_samples
                       if not any(a <= s[0] <= b for a, b in _wins)]

    # AM BRETT MONTIERT -> das Handgelenk-Modell NICHT benutzen (Jans OK, 21.09.2026).
    # `foil_rf.pkl` ist ausschliesslich auf Handgelenk-Aufnahmen trainiert, und drei seiner 14
    # Merkmale sind Amplituden (`accel_rms`, `pump_rms`, `hf_rms`). Am Brett kommt davon nur ein
    # Bruchteil an: im gemeinsamen Zeitfenster von #9484 (Handy am Brett) und #9485 (fenix am
    # Arm), gemessen in den Sekunden mit echter Bewegung, 0,26x / 0,29x / 0,40x. Das Modell liegt
    # dort also ausserhalb seines Gueltigkeitsbereichs und verwarf an #9484 JEDEN Lauf — 2 von
    # 568 GPS-Sekunden hielt es fuer Foiling, das reine GPS fand sehr wohl einen Lauf (29 m,
    # 3,8 m/s). Ergebnis war `is_pumpfoil = False`, die Session verschwand aus der normalen Liste.
    # Die Abtastrate ist NICHT das Problem: `extract_features` normiert die RMS-Werte ueber
    # 1-s-Fenster mit der echten `accel_hz`.
    # SPAETER: ein eigenes Modell fuer „am Brett", sobald genug solcher Aufnahmen da sind — dann
    # faellt diese Abzweigung wieder weg (Jan, 21.09.).
    # UND die Aufnahme muss wirklich von einem Handy stammen. `placement` beschreibt, wo das
    # HANDY lag — an einer Aufnahme ohne Handy-Sensorik ist der Wert bedeutungslos. Ohne diese
    # zweite Bedingung haette die Umstellung eine falsch markierte GARMIN-Session (#8546, App
    # 1.0.86, kein `device_model`) mitgerissen: der Trockenlauf zeigte 118 Pumps -> 0, weil der
    # GPS-Weg keine Pumps zaehlt. Ein verirrtes Kennzeichen darf keine gueltigen Daten kosten.
    # Kriterium ist der Kreisel — den liefern nur die Handy-Recorder, und genau daran haengt
    # auch der Schalter in der Oberflaeche (eine Bedeutung, eine Pruefung).
    am_brett = (getattr(session, "placement", None) == "board"
                and bool(storage.chunk_laengen(session.session_uuid, "gyro")))
    # Accel nur nutzen, wenn die (effektive) Rate hoch genug fürs Modell ist — sonst wie gps_only.
    accel_usable = accel.shape[0] > 0 and accel_hz >= MODEL_MIN_ACCEL_HZ and not am_brett

    # Foiling-Maske: ML-Modell (GPS+Accel), Fallback = GPS-Heuristik in analyze_gps.
    _m_foil_model = modul("foil_model")
    detect_jumps, predict_foiling_mask = _m_foil_model.detect_jumps, _m_foil_model.predict_foiling_mask

    if accel_usable:
        mask_override = predict_foiling_mask(
            gps_samples, accel, accel_hz, _skala(session, accel)
        )
        # Präziser Start: nur starke Aufsprung-Impulse (Jump) zum Snappen verwenden.
        impulses = detect_jumps(accel, accel_hz, _skala(session, accel))
        detection = "model"
    elif am_brett or _gps_only_ok(session.sport, session.sport_class) or _mensch_sagt_pumpfoil(session):
        # Wassersport-FIT ohne Beschleunigung (z. B. Surf-Modus): nur grobe GPS-
        # Heuristik (Speed-Band + Glätte). Über-/Untererkennung möglich -> Warnung.
        # Zweiter Weg hierher: ein Mensch hat die Session als Pumpfoil eingestuft, dann zaehlt
        # seine Aussage mehr als der Modus, den die Uhr in die Datei geschrieben hat
        # (s. `_mensch_sagt_pumpfoil`).
        mask_override = None  # -> analyze_gps nutzt die GPS-State-Machine
        impulses = None
        detection = "gps_only"
    else:
        # Ohne Beschleunigung lässt sich Foilen NICHT von Radfahren/Ski/Laufen trennen
        # (reines GPS über-erkennt) -> kein Foiling.
        import numpy as _np

        mask_override = _np.zeros(len(gps_samples), dtype=bool)
        impulses = None
        detection = "none"
    # OSM-Wasserfläche (gecacht je Ort) für die End-/Start-Marker-Korrektur. Nur in der
    # finalen Analyse (kein Netz im Live-Pfad); Fehler/kein Treffer -> None (keine Korrektur).
    # Land-Sportarten (Snowkite, Kite-ATB, Kitebuggy; sportarten.LAND, 25.10.2026): kein Wasser zu suchen.
    from ..sportarten import LAND as _LAND
    # Suchpunkt mit PUFFER um die erkannten Autofahrten (17.11.2026, Befund Session A): die Fahrten selbst sind oben schon (Fall 2026-11-17-i)
    # raus (analyse_ausschluss), aber die Erkennung findet nur den schnellen Teil — der Stadtverkehr davor/danach liegt im
    # Tempo-Band des Suchpunkts (1-8 m/s) und zog ihn auf die Strasse (gemessen: 11 von 166 Sessions mit Autofahrt, bis
    # 28 km). Nur fuer den Suchpunkt; gps_samples ist hier ggf. auf den Zuschnitt re-based (_off wie oben).
    _fahrt = auto_fahrt_fenster(session)
    _woff = (ts0 or 0) if (ts0 is not None or ts1 is not None) else 0
    _wasser_gps = ([g for g in gps_samples
                    if not any(a - WATER_POINT_AUTO_PUFFER_MS <= g[0] + _woff <= b + WATER_POINT_AUTO_PUFFER_MS
                               for a, b, _ in _fahrt)] or gps_samples) if _fahrt else gps_samples
    water_rings = (_water_rings_cached(db, _wasser_gps, session.id)
                   if final and (session.sport_class or "pumpfoil") not in _LAND else None)

    # Die vom Besitzer gewählte Empfindlichkeit IST seine maßgebliche Analyse — überall gleich,
    # öffentlich wie privat (Community/Rekorde/Bestenlisten/Listen inklusive). normal =
    # Standardlimits; light/attempts = gelockert (kurze/langsame Startversuche zählen mit).
    _m_gps = modul("gps")
    SENSITIVITY_PRESETS = _m_gps.SENSITIVITY_PRESETS
    _owner = db.get(models.User, session.user_id)
    _sens = (getattr(_owner, "foil_sensitivity", None) or "normal")
    _preset_kw = SENSITIVITY_PRESETS.get(_sens) if _sens != "normal" else None
    # --- Schalter Erkennung v2 (docs/detector-v2.md) ---------------------------------------
    # ADDITIV: ohne DETECTOR_V2 laeuft exakt der bisherige Pfad. v2 baut Zeitachse, Zuschnitt und
    # Ausschluss selbst (Session-Koordinaten) und liefert das Ergebnis in der v1-Konvention
    # zurueck, damit alles Nachgelagerte unveraendert bleibt.
    _m_detect_v2 = modul("detect_v2")
    detector_v2_enabled = _m_detect_v2.detector_v2_enabled

    if detector_v2_enabled():
        _m_detect_v2 = modul("detect_v2")
        analyze_session_v2 = _m_detect_v2.analyze_session_v2

        # Fremdkraft nur beurteilen, wo PUMPFOIL behauptet wird. Eine vom Menschen als Wingfoil/
        # Efoil/Wake klassifizierte Session hat die Frage schon beantwortet — ihre Laeufe sind
        # gueltige Laeufe IHRER Sportart und gehoeren in die eigenen Statistiken. Befund bei der
        # v2-Einfuehrung: Session A (owner-klassifiziert wingfoil) verlor sonst alle 4 Laeufe. (Fall 2026-08-01-m)
        _judge = (session.sport_class or "pumpfoil") == "pumpfoil"
        # `detection` allein reicht NICHT: v2 holt sich die Modellmaske selbst
        # (`model_mask_on_timebase`) und haette am Brett weiter mit dem Handgelenk-Modell
        # gerechnet. Der Schalter muss durchgereicht werden — dann faellt v2 auf die
        # GPS-Heuristik zurueck (Tempoband + Glaette + Verweildauer), genau wie bei gps_only.
        _v2_kw = dict(_preset_kw or {})
        if am_brett:
            _v2_kw["use_model"] = False
        # WIND-SPORTARTEN (Jans OK 19.10.2026, analysis/windlauf.py): KEIN Handgelenk-Modell (auf
        # Pumpbewegungen trainiert), keine v3-Nachbearbeitung, keine Pumpfoil-Empfindlichkeit —
        # GPS-Zustandsmaschine mit Schwellen je Session aus der Tempo-Luecke zwischen „Brett im
        # Wasser" und on-foil. Alle anderen Sportarten laufen unveraendert.
        from ..sportprofil import GRUPPE as _GRUPPE
        _wind = _GRUPPE.get(session.sport_class or "pumpfoil") == "wind"
        _wind_sw = None
        if _wind:
            _m_windlauf = modul("windlauf")
            _wind_schwellen, _wind_param = _m_windlauf.schwellen, _m_windlauf.v2_parameter
            _wind_sw = _wind_schwellen(gps_samples)
            _v2_kw = _wind_param(_wind_sw)
        # PADDELN OHNE FOIL (SUP, 25.10.2026, Jan: „das ist wie Rudern"): eine Fahrt ist Paddeln in Bewegung — dieselbe
        # GPS-Zustandsmaschine ohne Modell mit festen, langsamen Schwellen (analysis/paddellauf.py).
        # SCHNEE (Ski/Snowboard alpin, 01.12.2026, Jan: „ohne pumperkennung, ohne wind-features … einfach nur zum
        # tracken"): derselbe Weg wie Paddeln — Fahrten = Bewegung auf der Spur, Liftfahrten zaehlen vorerst mit.
        _paddel = _GRUPPE.get(session.sport_class or "pumpfoil") in ("paddel", "schnee")
        if _paddel:
            _m_paddellauf = modul("paddellauf")
            _paddel_sw, _paddel_param = _m_paddellauf.SCHWELLEN, _m_paddellauf.v2_parameter
            _wind_sw = dict(_paddel_sw)
            _v2_kw = _paddel_param()
        # Erkennung v3 (Jans OK 30.09.2026, docs/DETECTION-V3.md): Nachbearbeitung der Laeufe mit
        # dem Erkennungsmodell — nur in der FINALEN Analyse, nur fuer Modell-Sessions am
        # Handgelenk, hinter dem Schalter DETECTOR_V3. Vom Nutzer Aussortiertes/Zurueckgeholtes
        # gewinnt immer; was v3 wegnimmt, steht mit Grund in metrics.fremdkraft_laeufe (quelle v3)
        # und laesst sich dort zurueckholen. Faellt bei jedem Fehler auf das v2-Ergebnis zurueck.
        _m_v3_nachbearbeitung = modul("v3.nachbearbeitung")
        _v3_anwenden, detector_v3_enabled = _m_v3_nachbearbeitung.anwenden, _m_v3_nachbearbeitung.detector_v3_enabled
        _v3_an = final and accel_usable and detector_v3_enabled() and not _wind and not _paddel
        if _preset_kw and not _wind and not _paddel:
            # EMPFINDLICHKEIT OHNE EINFLUSS AUF DIE LAUFLAENGE (Jan 11.11.2026, analysis/empfindlichkeit.py): Grenzen
            # aus der Standard-Erkennung, die Empfindlichkeit fuegt nur Laeufe hinzu, die Standard gar nicht findet.
            _m_empfindlichkeit = modul("empfindlichkeit")
            _zusammen = _m_empfindlichkeit.zusammenfuehren
            _std_kw = {k: v for k, v in _v2_kw.items() if k not in _preset_kw}
            res = analyze_session_v2(session, judge_fremdkraft=_judge, **_std_kw)
            res_e = analyze_session_v2(session, judge_fremdkraft=_judge, **_v2_kw)
            if _v3_an:
                res = _v3_anwenden(res, session, _judge, "normal")
                res_e = _v3_anwenden(res_e, session, _judge, _sens)
            res = _zusammen(res, res_e)
        else:
            res = analyze_session_v2(session, judge_fremdkraft=_judge, **_v2_kw)
            if _v3_an:
                res = _v3_anwenden(res, session, _judge, _sens)
        # Laufstart bis zum Losfahren zurueckziehen (laufstart.py, Jans OK 28.11.2026) — NACH v2/v3/Empfindlichkeit, damit
        # v3 die Verlaengerung nicht wieder abschneidet; nur bei Pump-Erkennung (Wind/Paddeln haben eigene Fahrten).
        if not _wind and not _paddel and not am_brett:
            _m_laufstart = modul("laufstart")
            _laufstart = _m_laufstart.verlaengern
            res = _laufstart(res, session)
        # GPS VERLOREN, Geraet rechnet weiter (31.12.2026, analysis/gpsverlust.py): solche Punkte setzen kein Hoechsttempo,
        # und ein Lauf, der so im Wasser endet, endet am letzten gemessenen Punkt. Alle Sportarten; als Letztes, damit
        # keine Stufe das Stueck wieder anhaengt.
        res = modul("gpsverlust").anwenden(res, session, gps_samples, accel, accel_hz, accel_echt)
        if _wind_sw is not None:
            res.setdefault("metrics", {})["paddel_erkennung" if _paddel else "wind_erkennung"] = _wind_sw
        res.pop("windows", None)
        res.pop("timebase", None)
        if detection == "none":
            # Gleiche Schranke wie v1: ohne Accel laesst sich Foilen nicht von Rad/Ski/Laufen
            # trennen -> keine Laeufe, egal was die Fenster sagen.
            res["segments"] = []
            res["foiling_time_s"] = 0.0
            res["foiling_distance_m"] = 0.0
            res["metrics"]["num_segments"] = 0
    else:
        res = analyze_gps(
            gps_samples, gps_hz=session.gps_hz,
            mask_override=mask_override, impulse_times_ms=impulses,
            water_rings=water_rings, **(_preset_kw or {}),
        )
    # ACCEL JE LAUF statt je Session (06.12.2026, Jans OK; Anlass: Wear-Uhr, die den Sensor minutenlang pausiert).
    # Nur bei Aufnahmen mit Sensor-Pausen (timebase.PAUSE_*): ein Lauf zaehlt als „mit Beschleunigung", wenn mindestens
    # LAUF_ACCEL_MIN seiner Dauer echte Messwerte hat. Die Laeufe selbst sind schon so entstanden (detect_v2: in Pausen
    # GPS-Heuristik, v3 nur auf gesehenen Laeufen); hier fallen Pumps/Gleiten fuer die anderen weg (Pump-Schleife unten,
    # `accel_fehlt`). Hat KEIN Lauf genug Messwerte, ist die Session wie bisher gps_only (Pumps None, Tempo-Grenze).
    # `detection` bleibt bei den drei bekannten Werten (Clients, Rekorde, pg-1 lesen nur diese): model, sobald
    # mindestens ein Lauf mit Beschleunigung ausgewertet wurde.
    accel_je_lauf = None
    if accel_pausen is not None and accel_usable and detection == "model":
        from .timebase import LAUF_ACCEL_MIN, abdeckung_anteil
        _segs = res.get("segments") or []
        _off_lauf = float(lo) if (ts0 is not None or ts1 is not None) else 0.0
        _ant = [abdeckung_anteil(accel_pausen, float(g.get("t_start_session_ms", g["t_start_ms"] + _off_lauf)),
                                 float(g.get("t_end_session_ms", g["t_end_ms"] + _off_lauf))) or 0.0 for g in _segs]
        for g, a in zip(_segs, _ant):
            g["accel_anteil"] = round(a, 3)
        _mit = sum(1 for a in _ant if a >= LAUF_ACCEL_MIN)
        accel_je_lauf = {"mit": _mit, "ohne": len(_ant) - _mit, "min_anteil": LAUF_ACCEL_MIN,
                         "abgedeckt_s": round(sum(b - a for a, b in accel_pausen) / 1000.0, 1)}
        if _segs and _mit == 0:
            accel_usable = False
            detection = "gps_only"
    # Cache der aktiven Preset-Auswertung unter ihrem Schlüssel (für Detail-Overlay/Settings-
    # Vorschau); identisch zu den kanonischen Spalten oben.
    res_personal = res if _sens != "normal" else None
    res.setdefault("metrics", {})["detection"] = detection
    if accel_je_lauf is not None:
        res["metrics"]["accel_je_lauf"] = accel_je_lauf
    # Autofahrten in dieselbe Liste wie die Fremdkraft-Vorschlaege: dort steht der Grund, und ein
    # Tipp holt sie zurueck (`fremdkraft_keep`). Session-ms wie die anderen Eintraege.
    _fahrt_eintraege = [{
        "t_start_ms": a, "t_end_ms": b, "dauer_s": round((b - a) / 1000.0, 1), "kmh": round(p, 1),
        "quelle": "fahrt", "grund": f"Autofahrt bis {p:.0f} km/h",
    } for a, b, p in auto_fahrt_fenster(session)]
    if _fahrt_eintraege:
        m = res["metrics"]
        m["fremdkraft_laeufe"] = list(m.get("fremdkraft_laeufe") or []) + _fahrt_eintraege
    # WARUM das Modell uebersprungen wurde. Ohne das laege der Grund nur an der Rate, und die
    # Oberflaeche wuerde bei einer Brett-Aufnahme „Accel-Rate zu niedrig" behaupten — bei 61 Hz
    # schlicht falsch.
    if am_brett:
        res["metrics"]["model_skipped"] = "board"
    if accel.shape[0] > 0:
        res["metrics"]["accel_hz_effective"] = round(accel_hz, 2)   # tatsächliche Rate (kann != getaggt)
        # Herkunft der Achse, auf der Pumps/Gleitphasen WIRKLICH gerechnet wurden. Vorher log das
        # `time_base` aus dem v2-Block hier daneben (docs/DATA-PIPELINE.md §9.2) — jetzt ist es
        # dieselbe Achse, und dieses Feld belegt es je Session.
        res["metrics"]["accel_axis"] = timebase_source
        _ga = garmin_achse_versatz_ms(session)
        if _ga:
            res["metrics"]["garmin_achse_ms"] = _ga   # Accel-Achse korrigiert (Garmin 1.0.71-1.0.105, timebase.py)
    # Pumpfoil-Klassifikation:
    #  - mit Accel (model): der Pump/On-Foil-Erkennung vertrauen -> Foil-Läufe genügen.
    #  - ohne Accel (gps_only): zusätzlich Speed-Gate (<=30 km/h), da GPS allein unsicherer;
    #    alles schneller = angetrieben (Kite/Wind/Wake) -> kein Pumpfoil.
    _m_gps = modul("gps")
    PUMPFOIL_GPS_MAX_MPS = _m_gps.PUMPFOIL_GPS_MAX_MPS
    n_runs = len(res.get("segments") or [])
    max_sp = res.get("max_speed_mps") or 0.0
    if detection == "model":
        is_pumpfoil = n_runs > 0
    elif detection == "gps_only":
        is_pumpfoil = n_runs > 0 and max_sp <= gps_only_max_mps(session.sport_class)
    else:
        is_pumpfoil = False
    # Keine Laeufe mit der Einstellung des Besitzers? Dann mit „light" pruefen, ob es trotzdem Pumpfoil
    # ist (s. `pumpfoil_per_light`). Nur bei Pumpfoil-Sessions; Laeufe und Zahlen bleiben die der
    # Profil-Einstellung (also 0 Laeufe, die Startversuche zaehlen).
    if (not is_pumpfoil and n_runs == 0 and _sens != ERKENNUNG_STUFE
            and detection in ("model", "gps_only")
            and (session.sport_class or "pumpfoil") == "pumpfoil"
            and session.pumpfoil_override is None):
        try:
            _light_kw = dict(SENSITIVITY_PRESETS[ERKENNUNG_STUFE])
            if detector_v2_enabled():
                if am_brett:
                    _light_kw["use_model"] = False
                res_l = analyze_session_v2(session, judge_fremdkraft=True, **_light_kw)
                if final and accel_usable and detector_v3_enabled():
                    res_l = _v3_anwenden(res_l, session, True, ERKENNUNG_STUFE)
            else:
                res_l = analyze_gps(gps_samples, gps_hz=session.gps_hz, mask_override=mask_override,
                                    impulse_times_ms=impulses, water_rings=water_rings, **_light_kw)
            ok_l, grund_l = pumpfoil_per_light(res_l.get("segments") or [], detection)
            if detection == "gps_only" and (res_l.get("max_speed_mps") or 0.0) > PUMPFOIL_GPS_MAX_MPS:
                ok_l, grund_l = False, "zu schnell fuer Pumpfoil"
            res["metrics"]["pumpfoil_per_light"] = {"ja": bool(ok_l), "grund": grund_l,
                                                    "laeufe": len(res_l.get("segments") or [])}
            if ok_l:
                is_pumpfoil = True
        except Exception:  # noqa: BLE001 - die Zusatzpruefung darf die Analyse nie brechen
            logging.getLogger(__name__).exception("light-Pruefung fuer Session %s", session.id)
    # Immer noch kein Pumpfoil und kein Lauf? Dann zaehlen die durch einen ANLAUF belegten Startversuche (Jan,
    # 25.10.2026, Front-Start Session A: ~20 Starts, alle nach 1-3 s im Wasser, vom Modell nie als Foilen erkannt). (Fall 2026-10-25-g)
    # Mindestzahl und Gruende in startversuche.py (PUMPFOIL_MIN_VERSUCHE). Nur mit Beschleunigung.
    if (not is_pumpfoil and n_runs == 0 and detection == "model"
            and (session.sport_class or "pumpfoil") == "pumpfoil"
            and session.pumpfoil_override is None):
        try:
            _m_startversuche = modul("startversuche")
            belegte_versuche, pumpfoil_per_versuche = _m_startversuche.belegte_versuche, _m_startversuche.pumpfoil_per_versuche
            _bv_off = float(lo) if manuell_zugeschnitten else 0.0
            ok_v, n_v = pumpfoil_per_versuche(
                belegte_versuche(session, gps_roh, accel_roh, gps_fuer_versuche, _bv_off))
            res["metrics"]["pumpfoil_per_versuche"] = {"ja": bool(ok_v), "versuche": n_v}
            if ok_v:
                is_pumpfoil = True
        except Exception:  # noqa: BLE001 - die Zusatzpruefung darf die Analyse nie brechen
            logging.getLogger(__name__).exception("Versuchs-Pruefung fuer Session %s", session.id)
    # Admin-Override (z. B. „Aussortieren" aus der Verdachtsliste) schlägt den Detektor —
    # und überlebt so auch jede Reanalyse. NULL = automatisch.
    if session.pumpfoil_override is not None:
        is_pumpfoil = bool(session.pumpfoil_override)
    # Eingefrorene Ortung (Geraet wiederholt einen zwischengespeicherten Fix): als Befund
    # mitschreiben, damit die Anzeige „keine Strecke, keine Laeufe" erklaeren kann, statt den
    # Nutzer im Dunkeln zu lassen. Bewusst NICHT in `data_quality` — das ist die Moderations-
    # Spalte (test/false_data) und haengt an der Sport-Klassifizierung.
    _m_gps = modul("gps")
    eingefrorene_ortung = _m_gps.eingefrorene_ortung
    frozen_share, frozen = eingefrorene_ortung(gps_samples)
    # Nicht bei Handy-Aufnahmen (`placement` gesetzt, das melden nur die Handy-Recorder): ein
    # ruhig liegendes Handy meldet ebenfalls dieselben Koordinaten, und der Hinweis („Handy nicht
    # mit ans Wasser nehmen, damit die Uhr ihr eigenes GPS benutzt") ergibt dort keinen Sinn.
    # Jan, 15.10.2026, an seinem iPhone-Test #16777 (24 min auf dem Tisch).
    if session.placement is not None:
        frozen = False
    res["metrics"]["gps_frozen_share"] = frozen_share
    res["metrics"]["gps_frozen"] = bool(frozen)
    res["metrics"]["is_pumpfoil"] = bool(is_pumpfoil)
    session.is_pumpfoil = bool(is_pumpfoil)  # als Spalte persistieren (Listen-Filter)

    # Accel-Analyse (Pump-Count nur innerhalb der Foiling-Segmente).
    # AM BRETT ebenfalls (Jan, 03.10.2026): die Laeufe kommen dort aus dem GPS, aber derselbe
    # Pump-Zaehler passt auf das Brett-Handy — gegen die Uhr am Handgelenk und die Nick-Gipfel des
    # Bretts gemessen: 1069 / 1057 / 1036 Pumps in 22 Laeufen (10 Paare, ±3 %).
    accel_res = None
    if accel_usable or (am_brett and accel.shape[0] > 0 and accel_hz >= MODEL_MIN_ACCEL_HZ):
        fs = accel_hz
        mask = _foiling_mask_for_accel(res["segments"], accel.shape[0], accel_hz)
        accel_res = analyze_accel(accel, _skala(session, accel), fs, foiling_mask=mask)
        # Pumps + Gleitphasen pro Segment (Glide = Lücke zwischen zwei Pump-Impulsen).
        # v3: Pump-Peaks auf dem VERTIKALEN Signal gegen die Schwerkraft, KADENZ-geführt
        # (find_pumps_cadence): pro lokaler Pump-Periode ein echter Peak. Gegen echte
        # Wahrheit (App-run_pumps + Jans Video-Taps) kalibriert; die alte Amplituden-
        # Schwelle (find_pumps_local) unter-erkannte ~2x (verschluckte kleine Pumps).
        mag = magnitude_g(accel, _skala(session, accel))
        vsig = bandpass_fft(vertical_against_gravity(accel, _skala(session, accel), fs), fs, *FILTER_BAND)
        t_ms = np.arange(mag.size) / fs * 1000.0
        gps_t = np.array([g[0] for g in gps_samples], dtype=float)  # gps-Zeit je Track-Punkt
        # Pro Trackpunkt eine lokale Pump-Frequenz (Hz) für die Karten-Einfärbung;
        # None außerhalb der Foiling-Läufe (dort gibt es keine Pump-Kadenz).
        pump_hz = [None] * int(gps_t.size)
        echt = accel_echt if accel_echt is not None and accel_echt.size == vsig.size else np.ones(vsig.size, bool)
        for seg in res["segments"]:
            a_lo = max(int(round(seg["t_start_ms"] / 1000.0 * fs)), 0)
            a_hi = min(int(round(seg["t_end_ms"] / 1000.0 * fs)), vsig.size)
            abgedeckt = echt[a_lo:a_hi] if a_hi > a_lo else np.zeros(0, bool)
            # Mit Sensor-Pausen entscheidet die Abdeckung des Laufs (s. accel_je_lauf oben), sonst wie seit 30.09.: 50 %.
            ohne_accel = (seg.get("accel_anteil", 0.0) < accel_je_lauf["min_anteil"] if accel_je_lauf is not None
                          else (abgedeckt.size == 0 or abgedeckt.mean() < 0.5))
            if ohne_accel or abgedeckt.size == 0 or not abgedeckt.any():
                # Lauf (fast) ohne Beschleunigung: KEINE Pumps und KEINE Gleitphase erfinden.
                # Die Clients zeigen „–" (Web/iOS) bzw. 0 (Android); Rekorde sehen 0.
                seg.update({"pumps": None, "pump_idx": [], "avg_pump_hz": None, "max_pump_hz": None,
                            "min_pump_hz": None, "t_to_first_pump_s": None, "dist_per_pump_m": None,
                            "pumps_per_min": None, "num_glides": 0, "avg_glide_s": None,
                            "longest_glide_s": None, "accel_fehlt": True, "glides": []})
                continue
            local_idx = find_pumps_cadence(vsig[a_lo:a_hi], fs) if a_hi > a_lo else np.empty(0, dtype=int)
            # Nur Pumps an Stellen mit echten Messwerten (Nachschwinger im Luecken-Raster fallen weg)
            local_idx = local_idx[abgedeckt[local_idx]] if local_idx.size else local_idx
            pts = (a_lo + local_idx) / fs * 1000.0
            seg["pumps"] = int(pts.size)
            # Pump-Positionen als Track-Index (für ein-/ausblendbare Marker auf der Karte).
            if pts.size and gps_t.size:
                idx = np.clip(np.searchsorted(gps_t, pts), 0, gps_t.size - 1)
                seg["pump_idx"] = [int(i) for i in idx]
            else:
                seg["pump_idx"] = []
            _fill_pump_hz(pump_hz, gps_t, pts, seg["t_start_ms"], seg["t_end_ms"])
            # Pump-Frequenz-Kennzahlen des Laufs: Ø (Gesamtschnitt = Pumps/Dauer)
            # sowie max/min aus dem 5s-gefensterten Verlauf.
            dur = seg.get("duration_s") or 0.0
            seg["avg_pump_hz"] = round(seg["pumps"] / dur, 3) if dur > 0 and seg["pumps"] >= 2 else None
            # max/min nur bei genügend Pumps (sonst statistisch sinnlos -> None).
            if seg["pumps"] >= MIN_PUMPS_FOR_HZ:
                seg_vals = [
                    pump_hz[k] for k in range(seg["i_start"], seg["i_end"] + 1)
                    if 0 <= k < len(pump_hz) and pump_hz[k] is not None
                ]
            else:
                seg_vals = []
            seg["max_pump_hz"] = round(max(seg_vals), 3) if seg_vals else None
            seg["min_pump_hz"] = round(min(seg_vals), 3) if seg_vals else None
            # Weitere Pro-Lauf-Insights.
            seg["t_to_first_pump_s"] = (
                round((float(pts.min()) - seg["t_start_ms"]) / 1000.0, 1) if pts.size else None
            )
            seg["dist_per_pump_m"] = (
                round(seg["distance_m"] / seg["pumps"], 1) if seg["pumps"] > 0 else None
            )
            seg["pumps_per_min"] = (
                round(seg["pumps"] / (dur / 60.0), 1) if dur > 0 and seg["pumps"] > 0 else None
            )
            if pts.size >= 1:
                ps = np.sort(pts)
                # Zwischen zwei Pumps nur dann eine Gleitphase, wenn dazwischen durchgehend echte
                # Messwerte liegen — eine Accel-Luecke ist kein Gleiten (30.09.2026, Session A). (Fall 2026-09-30-ab)
                pi = np.round(ps / 1000.0 * fs).astype(int)
                luecke = np.concatenate([[0], np.cumsum(~echt)])
                gaps = [float(ps[k + 1] - ps[k]) / 1000.0 for k in range(ps.size - 1)
                        if luecke[min(pi[k + 1], echt.size)] - luecke[min(pi[k], echt.size)] == 0]
                # Gleitphasen NUR über den accel-abgedeckten Bereich: bricht die Accel-Spur vor dem
                # GPS-Lauf ab (verkürzte/abgebrochene Aufzeichnung), darf der accel-lose Schwanz
                # NICHT als riesige Gleitphase zählen (Befund Session A). Seit 30.09.2026 gegen (Fall 2026-09-30-ac)
                # die ECHTEN Messwerte, nicht gegen das aufgefuellte Raster.
                drin = np.flatnonzero(abgedeckt)
                acc_start_ms = (a_lo + int(drin[0])) / fs * 1000.0
                acc_end_ms = (a_lo + int(drin[-1]) + 1) / fs * 1000.0
                # Anlauf vor dem urspruenglichen Start (laufstart.py, 28.11.2026) ist kein Gleiten: ab dort zaehlen
                lead_ab = max(acc_start_ms, float(seg["t_start_ms"]) + 1000.0 * float(seg.get("laufstart_s") or 0))
                lead = (float(ps[0]) - lead_ab) / 1000.0   # Accel-Start -> 1. Pump
                tail = (acc_end_ms - float(ps[-1])) / 1000.0    # letzter Pump -> Accel-Ende
                # Laenger als MAX_GLIDE_S gleitet niemand (Jan, 30.09.2026: „Gleitphasen > 15 s
                # kategorisch ausschliessen") — so eine Luecke ist ein Erkennungsfehler (verpasste
                # Pumps, Accel-Luecke), keine Gleitphase. Sie faellt ganz weg, sie wird nicht gekappt.
                glides = [g for g in ([lead] + gaps + [tail]) if 0 < g <= MAX_GLIDE_S]
                # Zum Einblenden auf der Karte (s. gleit_anzeige).
                ohne_luecke = [luecke[min(pi[k + 1], echt.size)] - luecke[min(pi[k], echt.size)] == 0
                               for k in range(ps.size - 1)]
                seg["glides"] = gleit_anzeige(ps, ohne_luecke, min(acc_end_ms, float(seg["t_end_ms"])), gps_t,
                                              float(lo))
                seg["num_glides"] = len(glides)
                seg["avg_glide_s"] = round(float(np.mean(glides)), 2) if glides else 0.0
                seg["longest_glide_s"] = round(float(max(glides)), 2) if glides else 0.0
            else:
                seg["num_glides"] = 0
                seg["avg_glide_s"] = 0.0
                seg["longest_glide_s"] = 0.0
                seg["glides"] = []
        # Pump-Frequenz je Trackpunkt für den Karten-Farbmodus mitgeben.
        res["track_geojson"]["properties"]["pump_hz"] = pump_hz
        # Session-weite Pump-Frequenz-Kennzahlen (Ø = Gesamt-Pumps/Foiling-Zeit,
        # max/min aus den Lauf-Extrema — nur Läufe mit genügend Pumps zählen, damit
        # Mikro-Läufe keine Müll-Werte wie 0,29 Hz in die Session-Stats schreiben).
        seg_max = [s["max_pump_hz"] for s in res["segments"] if s.get("max_pump_hz") is not None]
        seg_min = [s["min_pump_hz"] for s in res["segments"] if s.get("min_pump_hz") is not None]
        total_pumps = sum(int(s.get("pumps", 0) or 0) for s in res["segments"])
        ft = res.get("foiling_time_s") or 0.0
        res.setdefault("metrics", {})
        res["metrics"]["avg_pump_hz"] = round(total_pumps / ft, 3) if ft > 0 else None
        res["metrics"]["max_pump_hz"] = round(max(seg_max), 3) if seg_max else None
        res["metrics"]["min_pump_hz"] = round(min(seg_min), 3) if seg_min else None

    # Die Ergebniszeile ATOMAR reservieren, statt erst zu schauen und dann einzufuegen.
    #
    # Bis 15.09.2026 stand hier `first()` und, wenn nichts da war, ein `db.add(...)`. Zwischen
    # dem Lesen und dem Commit am Ende dieser Funktion vergehen aber Sekunden bis Minuten — und
    # in dieser Zeit kann eine ZWEITE Analyse derselben Session die Zeile anlegen. Dann bricht
    # der Commit mit „duplicate key value violates unique constraint
    # analysis_results_session_id_key" ab, und weil das die FINALE Analyse treffen kann, bleibt
    # die Session fuer immer auf „complete" stehen: in der Liste als „wird verarbeitet", ohne
    # Benachrichtigung, ohne Auto-Zuschnitt.
    #
    # Belegt an Jans Session #8517 (15.09.): `/complete` um 14:55:32 mit 200 OK, eine Sekunde
    # spaeter starb die finale Analyse genau daran. Die Gelegenheiten dafuer sind zahlreich —
    # Chunk-Upload, Oeffnen der Detailseite und `/complete` stossen jeweils eine Analyse an,
    # und der Server laeuft mit vier Arbeitern.
    #
    # `ON CONFLICT DO NOTHING` macht Reservieren und Pruefen zu EINER Anweisung. Legt gerade
    # jemand anders an, wartet das Statement auf dessen Commit und ueberspringt dann — in
    # beiden Faellen gibt es hinterher genau eine Zeile, und wir arbeiten auf ihr weiter.
    # `algo_version` und `created_at` sind hier nur Platzhalter: die echten Werte setzt der
    # Block direkt darunter.
    from sqlalchemy.dialects.postgresql import insert as _pg_insert
    db.execute(
        _pg_insert(models.AnalysisResult)
        .values(session_id=session.id, algo_version=res["algo_version"],
                created_at=datetime.now(timezone.utc))
        .on_conflict_do_nothing(index_elements=["session_id"])
    )
    result = db.query(models.AnalysisResult).filter_by(session_id=session.id).one()

    result.algo_version = res["algo_version"]
    result.total_distance_m = res["total_distance_m"]
    result.foiling_distance_m = res["foiling_distance_m"]
    result.foiling_time_s = res["foiling_time_s"]
    result.max_speed_mps = res["max_speed_mps"]
    result.track_geojson = json.dumps(res["track_geojson"])
    result.segments_json = json.dumps(res["segments"])
    # Start-Erfolgsquote (nur Anzeige, ADDITIV): attempts-Preset auf der GANZEN Aufnahme
    # (`gps_fuer_versuche`, s. oben) — NICHT auf dem getrimmten Satz. Rührt keine anderen
    # Felder/Stats an.
    # Startversuche NUR bei Pumpfoil (Jan, 12.10.2026): eine aussortierte Session zaehlte bis dahin
    # weiter ihre Versuche — in die Start-Erfolgsquote, obwohl sie gar nicht als Pumpfoil gilt.
    # Seit 25.10.2026 (startversuche-1, Jan: „fuer alle so aktivieren bei pumpfoil"): „Ruhe -> schnell -> Ruhe oder
    # GPS-Abriss" aus GPS + Anlauf in der Beschleunigung, statt des attempts-Presets, das kurze Starts mit Sturz
    # verpasste (Session A Front-Start: 22 statt 0). Laeufe zaehlen immer als Versuch. Scheitert die neue Rechnung, gilt (Fall 2026-10-12-b)
    # die alte — eine Anzeige darf die Analyse nie kosten.
    if session.is_pumpfoil:
        try:
            _m_startversuche = modul("startversuche")
            _versuche = _m_startversuche.fuer_session
            _vs_off = float(lo) if manuell_zugeschnitten else 0.0
            _vs_lauf = [((g.get("t_start_ms") or 0) / 1000.0 + (float(lo) - _vs_off) / 1000.0,
                         float(g.get("distance_m") or 0.0)) for g in res["segments"]]
            _vs = _versuche(session, gps_roh, accel_roh, gps_fuer_versuche, _vs_off, _vs_lauf)
            if _vs is None:     # keine brauchbare Beschleunigung -> alte Zaehlung
                _vs = attempt_distances(gps_fuer_versuche, session.gps_hz)
        except Exception:
            logging.getLogger(__name__).exception("Startversuche fehlgeschlagen fuer Session %s", session.id)
            _vs = attempt_distances(gps_fuer_versuche, session.gps_hz)
        result.start_attempts_json = json.dumps(_vs)
    else:
        result.start_attempts_json = json.dumps([])
    # Carve-Cache verwerfen (Segmente/Trim geändert) -> /community/carve-stats rechnet lazy neu.
    result.carve_s = result.carve_m = result.carve_l = None
    result.low_end_json = None   # Low End ebenso (analysis/lowend.py, die Foil-Stats rechnen nach)
    result.tempo_hist_json = None   # Tempo-Verteilung ebenso (analysis/tempo_hist.py)
    # Puls-Anstieg ebenso verwerfen — haengt an denselben Segmenten (api/sessions.py).
    result.hr_by_min_json = None
    result.hr_foil_json = None   # Ø Puls auf dem Foil (api/sessions.py _hr_foil)
    # Preset-Cache: die kanonischen Spalten oben sind MIT dem Preset des Besitzers gerechnet (es
    # gibt nur diesen einen Lauf, s. `_preset_kw`) — hier wird dasselbe Ergebnis zusätzlich unter
    # seinem Stufen-Schlüssel abgelegt. Bereits gecachte ANDERE Stufen bleiben erhalten, damit ein
    # Umschalten die Vorschau ohne Neurechnung zeigen kann; maßgeblich ist immer die aktive Stufe.
    #   Der frühere Halbsatz „kanonisch (oben) bleibt Standard = Community" war falsch — seit dem
    #   08.07. (bbaa57c1) ist die Stufe des Besitzers überall maßgeblich, auch öffentlich.
    cache: dict = {}
    if result.sensitivity_json:
        try:
            cache = json.loads(result.sensitivity_json) or {}
        except ValueError:
            cache = {}
    if res_personal is not None:
        cache[_sens] = {
            "foiling_time_s": res_personal["foiling_time_s"],
            "foiling_distance_m": res_personal["foiling_distance_m"],
            "num_runs": int(res_personal.get("metrics", {}).get("num_segments") or len(res_personal.get("segments") or [])),
            "segments": res_personal["segments"],
        }
    result.sensitivity_json = json.dumps(cache) if cache else None
    _m_preview = modul("preview")
    build_track_preview = _m_preview.build_track_preview
    result.track_preview = build_track_preview(
        (res.get("track_geojson") or {}).get("geometry", {}).get("coordinates"), res["segments"]
    )
    metrics = res.get("metrics", {})
    # Bewegungs-Merkmale der Sportart-Regel (sportregel.py) — die Spot-Gegenprobe rechnet erst die
    # Admin-Liste, weil der Spot oft NACH der Analyse zugeordnet wird. Aendert hier nichts an der
    # Einordnung; eine kaputte Merkmalsrechnung darf die Analyse nie brechen.
    if final:
        try:
            sportregel = modul("sportregel")
            dauer = ((session.ended_at - session.started_at).total_seconds()
                     if session.ended_at and session.started_at else 0)
            metrics["sportregel"] = sportregel.merkmale(res["segments"], gps_roh, dauer)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("sportregel-Merkmale fuer Session %s", session.id)
    # Ø Speed ueber die FERTIGEN Laeufe (16.11.2026, Jans OK). Bis dahin kam er aus gps/detect_v2 ueber die Maske der
    # ersten Stufe; v3/Gates/Fremdkraft verwerfen danach Kandidaten, der Durchschnitt blieb (Session ohne Laeufe zeigte
    # 13 km/h). Jetzt: Mittel der 3-s-Geschwindigkeit ueber die Punkte der angezeigten Laeufe, ohne Laeufe kein Wert.
    # Nur wo eine Lauferkennung lief: ohne (`detection` none — Laufen, Rad, Ski …) bleibt der bisherige Ø der Strecke.
    if (metrics.get("detection") or "none") != "none":
        metrics["avg_speed_mps"] = ds_ueber_laeufe(res.get("segments") or [])
    result.metrics_json = json.dumps(metrics)

    # Denormalisierte Bestwerte je Kennzahl (Wert + Lauf-Index) für schnelle Aggregate.
    result.detection = metrics.get("detection")
    result.num_runs = int(metrics.get("num_segments") or 0)
    result.max_pump_hz = metrics.get("max_pump_hz")
    seg_key = {"distance": "distance_m", "duration": "duration_s", "speed": "max_speed_mps", "glide": "longest_glide_s"}
    best = {k: (0.0, None) for k in seg_key}
    for j, seg in enumerate(res["segments"]):
        for k, sk in seg_key.items():
            v = seg.get(sk) or 0.0
            if v > best[k][0]:
                best[k] = (v, j)
    result.best_distance_m, result.best_distance_idx = best["distance"]
    result.best_duration_s, result.best_duration_idx = best["duration"]
    result.best_speed_mps, result.best_speed_idx = best["speed"]
    result.best_glide_s, result.best_glide_idx = best["glide"]

    if accel_res is not None:
        # Headline-Pumpzahl = Summe der Segment-Pumps (gleiche v2-Erkennung wie die Marker),
        # nicht der separate analyze_accel-Wert -> Konsistenz zwischen Zahl und Karten-Markern.
        result.pump_count = int(total_pumps)
        result.avg_cadence_hz = res["metrics"].get("avg_pump_hz")
        result.accel_windows_json = json.dumps(accel_res["windows"])
    else:
        result.pump_count = None
        result.avg_cadence_hz = None
        result.accel_windows_json = None

    # --- Automatische Sportart-Einordnung (docs/sport-classification.md) -------------------------
    # NUR in der finalen Analyse und NUR, solange kein Mensch geurteilt hat. Die Maschine ist die
    # schwaechste Quelle: sie faellt kein Urteil ueber `owner`/`admin`, und wo sie unsicher ist,
    # behauptet sie keine Sportart, sondern stellt die Frage (needs_classification).
    # UND NUR, wo ueberhaupt Pumpfoil behauptet wird: der Profil-Standard (default_sport_class,
    # api/ingest.py) setzt die Klasse mit Quelle "default" — wer sein Profil auf Wingfoil/Efoil
    # gestellt hat, dessen Sessions sind schon richtig einsortiert, und ein "sieht nicht nach
    # Pumpfoil aus"-Hinweis waere dort Unsinn (Jan, 01.08.). Die Erkennung prueft die Behauptung
    # Pumpfoil, sie zweifelt keine anderslautende Einstellung an.
    if (final and (session.sport_source or "default") == "default"
            and (session.sport_class or "pumpfoil") == "pumpfoil"):
        _m_sportauto = modul("sportauto")
        einordnen = _m_sportauto.einordnen

        urteil = einordnen(res["segments"], gps_samples)
        if urteil is not None:
            session.sport_auto_json = json.dumps(urteil, ensure_ascii=False)
            session.sport_source = "auto"
            if urteil["sport_class"]:
                session.sport_class = urteil["sport_class"]
            else:
                # Keine belegbare Klasse -> in KEINER Auswertung, bis der Besitzer zuordnet.
                session.needs_classification = True

    # Einen ERREICHTEN Abschluss nie zurueckdrehen. Bis 13.09.2026 stand hier
    # `session.status = "analyzed" if final else "live"` — bedingungslos, auch in der
    # Zwischenanalyse. Die laeuft aber MINUTENLANG, waehrend die Chunks noch hochladen, und wenn
    # `/complete` in dieser Zeit ankommt, setzt es korrekt „complete" … und die noch laufende
    # Zwischenanalyse schrieb danach wieder „live". Die Uhr bekam ihr 200 OK und meldete „fertig",
    # die Session hing trotzdem fuer immer in der Upload-Karte.
    #
    # Gemessen am 13.09.: #8322 `/complete` 08:19:00, ueberschreibende Analyse 08:22:05 (+185 s);
    # #8323 08:22:02 / 08:23:19 (+77 s). Im Bestand betraf es 12 Aufnahmen von 9 echten Nutzern,
    # aelteste vom 07.09. Der Fingerabdruck ist `total_chunks` bei Status „live": diese Spalte
    # setzt AUSSCHLIESSLICH `/complete`.
    # 14.09.2026 — der Waechter von gestern greift NICHT, und die Session A hat es (Fall 2026-09-13-e)
    # bewiesen (`/complete` 18:34:00, ueberschreibende Analyse 18:36:19, +139 s). Grund:
    # `SessionLocal` laeuft mit `expire_on_commit=False`, und zwischen `db.get()` am Anfang von
    # `_analyze_in_background` und dieser Zeile steht in `run_analysis` KEIN commit/refresh.
    # `session.status` ist also noch der Wert von vor mehreren Minuten — der Waechter verglich
    # gegen „live" und schrieb „live", obwohl in der DB laengst „complete" stand. Er half nur,
    # wenn die Zwischenanalyse NACH dem Abschluss STARTET; der eigentliche Fall ist aber, dass
    # sie schon laeuft.
    #
    # Deshalb entscheidet jetzt die DATENBANK, nicht unser Speicherabbild: der Status wird fuer
    # die Zwischenanalyse gar nicht mehr ueber das ORM gesetzt (SQLAlchemy schreibt nur
    # geaenderte Felder), sondern nach dem Commit in EINER bedingten Anweisung. Bedingung und
    # Schreibvorgang stecken damit in demselben Statement — es bleibt kein Fenster, in dem ein
    # `/complete` dazwischenrutschen kann.
    if final:
        session.status = "analyzed"      # ein Abschluss gewinnt immer
    # ZUletzt-geaendert-Stempel: die Session-Detailantwort baut daraus ihr ETag, und die Clients
    # (PWA + Apps) cachen darueber. Ohne diesen Stempel liefert der Server nach einer Reanalyse
    # weiter "304 – nicht geaendert": die LISTE zeigt die neuen Werte (frisch gerechnet), das
    # DETAIL den alten Stand aus dem Cache. Genau so gemeldet (20.08.): „13 runs in der Uebersicht,
    # 12 wenn ich die Session oeffne". Nur ein Zeitstempel — an der Analyse selbst aendert er nichts.
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    # BRETT-REGELN (analysis/brett_anwenden.py, live seit 10.10.2026 mit Jans OK): am Brett misst das
    # Handy die Physik direkt — Pumps nur mit Energie, Lauf-Ende am Aufsetzen, Gleitzeit. Ersetzt in
    # der FINALEN Analyse die Zahlen des Handgelenk-Zaehlers je Lauf; Laeufe ohne Aussage behalten sie.
    # Nach dem ersten Commit, damit ein Fehler hier nie die eigentliche Analyse kostet.
    if final and am_brett:
        try:
            _brett_regeln_schreiben(db, session, result, _sens)
        except Exception:  # noqa: BLE001
            db.rollback()
            logging.getLogger(__name__).exception("Brett-Regeln fuer Session %s", session.id)
    # Brett-Lage je Lauf gleich vorrechnen (analysis/lage_cache.py) — sonst rechnet die Startseite
    # sie beim naechsten Oeffnen nach (11 s fuer 12 Sessions, 06.10.2026). Darf die Analyse nie brechen.
    if final and session.placement == "board":
        try:
            _m_lage_cache = modul("lage_cache")
            laeufe_der_session = _m_lage_cache.laeufe_der_session
            laeufe_der_session(db, session)
        except Exception:  # noqa: BLE001
            db.rollback()
            logging.getLogger(__name__).exception("Brett-Lage vorrechnen fuer Session %s", session.id)
    # Lauf-Zeitpunkte fuer Early Bird / Nachteule (03.11.2026, app/laufzeiten.py) — NACH den Brett-Regeln, die die
    # Laeufe noch aendern koennen; pg-1 danach haengt nur Felder an. Darf die Analyse nie brechen.
    try:
        from ..laufzeiten import setzen as _lz_setzen
        if _lz_setzen(session, result):
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        logging.getLogger(__name__).exception("Lauf-Zeitpunkte fuer Session %s", session.id)
    # Fliegende Sprints 100/200/300 m + 1 min (09.11.2026, analysis/sprint.py) — wie die Lauf-Zeitpunkte NACH den
    # Brett-Regeln, aus den fertigen Laeufen; auch in der Zwischenanalyse (Events laufen live). Darf nie brechen.
    try:
        _m_sprint = modul("sprint")
        _sprint_setzen = _m_sprint.setzen
        if _sprint_setzen(session, result):
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        logging.getLogger(__name__).exception("Sprints fuer Session %s", session.id)
    # SCHWUENGE / CARVES (Ski/Snowboard alpin, 02.12.2026, Jans OK, analysis/schwung.py): NUR Gruppe schnee — fuer alle
    # anderen Sportarten kehrt setzen() sofort zurueck und fasst nichts an. Aus den fertigen Laeufen, haengt `sw_*` je Lauf
    # und metrics.schwuenge an (vor pg-1, das segments_json neu liest und die Felder behaelt). Darf nie brechen.
    try:
        _m_schwung = modul("schwung")
        _sw_setzen = _m_schwung.setzen
        if _sw_setzen(session, result):
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        logging.getLogger(__name__).exception("Schwuenge fuer Session %s", session.id)
    # PUMP-/GLEIT-ERKENNUNG pg-1 (Weg B, Jans Entscheidung 23.10.2026): ZUSAETZLICH gespeichert (pg_*-Spalten,
    # pg_*-Schluessel je Lauf, metrics.pumpgleit); alle bisherigen Felder bleiben, wie sie oben geschrieben
    # wurden. Nur in der finalen Analyse gerechnet (Zwischenanalyse: pg-Felder leer). Welche Zahlen die
    # Ausgaben zeigen, entscheidet app/pumpgleit_anzeige.py. Darf die Analyse nie brechen.
    try:
        _m_pumpgleit = modul("pumpgleit")
        _pg_stufe = _m_pumpgleit.stufe
        if _pg_stufe(session, result, rechnen=final):
            db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        logging.getLogger(__name__).exception("Pump/Gleit pg-1 fuer Session %s", session.id)
    if not final:
        # „live" NUR setzen, solange kein Abschluss erreicht ist. `synchronize_session=False`
        # ist hier richtig: das ORM-Objekt traegt `status` nicht als geaenderte Spalte, es gibt
        # also nichts abzugleichen.
        db.query(models.Session).filter(
            models.Session.id == session.id,
            models.Session.status.in_(("recording", "live")),
        ).update({"status": "live"}, synchronize_session=False)
        db.commit()
    db.refresh(result)
    return result
