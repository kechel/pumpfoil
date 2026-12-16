"""Rekorde je Sportart (Jan, 20.10.2026: „die rekorde gerne alle einbauen, auch deine vorgeschlagenen … wie immer
community und per spot und je zeitfenster … und auch fuer einen selber im eigenen home und auf der eigenen
Profilseite, je sportart in einer eigenen zeile").

Die Werte stehen NICHT in der Datenbank, sondern in den Anzeige-Caches je Session, die heute entstanden sind:
  data/manoever/<id>.json      Wind: Wenden/Halsen, Hoehe/VMG, Fahrten   (sessions.manoever_gecacht)
  data/paddel/<id>.json        SUP: Paddle-up-Versuche                     (sessions.paddel_gecacht)
  data/welle_pumpen/<id>.json  Wake thief: Welle gegen gepumpt             (sessions.welle_pumpen_gecacht)
  data/welle_ozean/<id>.json   Surffoil (Welle): Wellen in den Laeufen      (sessions.welle_ozean_gecacht)
Downwind rechnet aus sport_zahlen (wenige Sessions), Ski/Snowboard alpin liest metrics_json["schwuenge"] (schwung.py). Gelesen wird die Datei ohne Schluesselpruefung: ein
veralteter Eintrag (nach Trim/Reanalyse) wird beim naechsten Ansehen der Session neu geschrieben.

Quoten zaehlen erst ab einer Mindestzahl, sonst gewinnt 1/1 = 100 %. Bei Gleichstand gewinnt die groessere
Anzahl (MEHR Halsen bei gleicher Quote), dann die fruehere Session.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Callable

from .config import get_settings

# 20.10.2026 von 20/10 angehoben (Jan: „mach das so wie du es empfiehlst"): ab 20 Halsen hatten 128 Sessions 100 %,
# ab 50 noch 50. Die Anzahl steht deshalb mit in der Kachel („100 % von 146"), Gleichstand = mehr Manoever.
MIN_HALSEN = 50
MIN_WENDEN = 20
MIN_PADDLE_UP = 5
MIN_DOWNWIND_M = 2000.0


@dataclass(frozen=True)
class Metrik:
    key: str
    cache: str                                            # manoever | paddel | welle_pumpen | downwind
    wert: Callable[[dict], tuple[float, float] | None]    # (Wert, Gleichstand-Kriterium) oder None
    quote: bool = False                                   # Anteil 0..1 -> Anzahl (`anzahl`) mit ausliefern


def _quote(durch: int, n: int, minimum: int):
    return (durch / n, n) if n >= minimum else None


def _max(liste, feld):
    v = [x.get(feld) for x in liste or [] if x.get(feld) is not None]
    return (float(max(v)), 0.0) if v else None


def _z(e, typ):
    z = (e.get("zahlen") or {}).get(typ) or {}
    return int(z.get("durch") or 0), int(z.get("durch") or 0) + int(z.get("ab") or 0)


WIND = (
    Metrik("jibe_quote", "manoever", lambda e: _quote(*_z(e, "halse"), MIN_HALSEN), quote=True),
    Metrik("tack_quote", "manoever", lambda e: _quote(*_z(e, "wende"), MIN_WENDEN), quote=True),
    Metrik("vmg_best", "manoever", lambda e: ((e.get("hoehe") or {}).get("vmg_max_kmh") or None) and
           (float(e["hoehe"]["vmg_max_kmh"]), 0.0)),
    Metrik("upwind_m", "manoever", lambda e: ((e.get("hoehe") or {}).get("hoehe_m") or None) and
           (float(e["hoehe"]["hoehe_m"]), 0.0)),
    Metrik("jibes_foil", "manoever", lambda e: (_z(e, "halse")[0] or None) and (float(_z(e, "halse")[0]), 0.0)),
    Metrik("ride_longest", "manoever", lambda e: _max(e.get("fahrten"), "dauer_s")),
    Metrik("ride_farthest", "manoever", lambda e: _max(e.get("fahrten"), "strecke_m")),
)
SUP = (
    Metrik("paddle_success", "paddel", lambda e: (e.get("auf_foil") or None) and (float(e["auf_foil"]), 0.0)),
    Metrik("paddle_quote", "paddel", lambda e: _quote(int(e.get("auf_foil") or 0), len(e.get("versuche") or []),
                                                     MIN_PADDLE_UP), quote=True),
    Metrik("paddle_foil_longest", "paddel", lambda e: _max([v for v in e.get("versuche") or []
                                                            if v.get("ergebnis") == "foil"], "foil_s")),
    # Meiste Versuche in einer Session (16.12.2026, Meldung eines Fahrers: ohne geschafften Paddle-up blieben alle
    # SUP-Kacheln leer). Gleichstand: mehr davon aufs Foil.
    Metrik("paddle_attempts", "paddel", lambda e: (len(e.get("versuche") or []) or None) and
           (float(len(e["versuche"])), float(e.get("auf_foil") or 0))),
)
WAKE = (
    Metrik("wake_longest", "welle_pumpen", lambda e: (e.get("laengste_welle_s") or None) and
           (float(e["laengste_welle_s"]), 0.0)),
    Metrik("wake_time", "welle_pumpen", lambda e: (e.get("welle_s") or None) and (float(e["welle_s"]), 0.0)),
)
# Surffoil (Welle, 28.11.2026): aus den erkannten Wellen innerhalb der Laeufe (app/welle_ozean.py) statt Lauf = Welle.
# „waves"/„wave_longest" behalten ihre Namen (Kacheln und alte Clients), die Werte kommen jetzt aus dem Cache.
WELLE = (
    Metrik("waves", "welle_ozean", lambda e: (e.get("anzahl") or None) and (float(e["anzahl"]), 0.0)),
    Metrik("wave_longest", "welle_ozean", lambda e: (e.get("laengste_s") or None) and
           (float(e["laengste_s"]), float(e.get("laengste_m") or 0))),
    Metrik("wave_farthest", "welle_ozean", lambda e: (e.get("weiteste_m") or None) and (float(e["weiteste_m"]), 0.0)),
    Metrik("wave_top_speed", "welle_ozean", lambda e: (e.get("vmax_kmh") or None) and (float(e["vmax_kmh"]), 0.0)),
    Metrik("waves_in_row", "welle_ozean", lambda e: (e.get("verbunden_max") or None) and
           (float(e["verbunden_max"]), float(e.get("anzahl") or 0))),
)
def _schnellste(e: dict, ziel: str) -> tuple[float, float] | None:
    w = (e.get("schnellste") or {}).get(ziel)
    return (float(w["kmh"]), 0.0) if w and w.get("kmh") else None


DOWNWIND = (
    Metrik("dw_ab", "downwind", lambda e: _max(e.get("fahrten"), "ab_m")),
    Metrik("dw_ab_speed", "downwind", lambda e: _max([f for f in e.get("fahrten") or []
                                                      if (f.get("ab_m") or 0) >= MIN_DOWNWIND_M], "ab_kmh")),
    # Schnellster Kilometer / schnellste 10 km einer Fahrt (12.12.2026, Rueckmeldung eines Downwind-Fahrers), als
    # Schnitt in km/h (hoeher = besser); die Anzeige rechnet daraus die Zeit.
    Metrik("dw_km1", "downwind", lambda e: _schnellste(e, "1000")),
    Metrik("dw_km10", "downwind", lambda e: _schnellste(e, "10000")),
)
# Welche Sportart welchen Satz hat, steht seit 25.10.2026 in der EINEN Liste (data/sportarten.json, Feld `rekorde`).
# Wind ohne Foil (Kitesurfen, Windsurfen, Snowkite … — 25.10.2026): ohne die Quoten und Zahlen „on foil durchgefahren".
WIND_OHNE_FOIL = tuple(m for m in WIND if m.key not in ("jibe_quote", "tack_quote", "jibes_foil"))
# Paddeln ohne Foil (SUP, 25.10.2026): laengste und weiteste Fahrt aus sport_zahlen (Cache „downwind" = sport_zahlen).
PADDEL = (
    Metrik("ride_longest", "downwind", lambda e: _max(e.get("fahrten"), "dauer_s")),
    Metrik("ride_farthest", "downwind", lambda e: _max(e.get("fahrten"), "strecke_m")),
)
# Ski/Snowboard alpin (02.12.2026, analysis/schwung.py): haertester Carve (hoechste Querbeschleunigung eines Schwungs, g)
# und meiste Schwuenge in einer Fahrt — aus metrics_json["schwuenge"] (Cache „schwung"). Gleichstand: mehr Schwuenge.
SCHNEE = (
    # 10.12.2026 (Jan: „die g-kraefte sind noch nicht ueberall richtig"): Rekord = dieselbe Max. Last wie die
    # Session-Seite — Beschleunigung vor GPS (acc_max), sonst GPS-Last inkl. Grund-g (last_max), sonst aus Quer-g.
    # Neuer Schluessel statt carve_g_max (das war Quer-g, alte Web-Fassungen rechneten daraus selbst die Last).
    Metrik("carve_last_max", "schwung", lambda e: (lambda v: v and (float(v), float(e.get("n") or 0)))(
        e.get("acc_max") or e.get("last_max")
        or (e.get("g_max") and round(math.sqrt(1 + float(e["g_max"]) ** 2), 2)))),
    Metrik("turns_ride_max", "schwung", lambda e: (e.get("max_lauf_n") or None) and
           (float(e["max_lauf_n"]), float(e.get("n") or 0))),
)
SAETZE: dict[str, tuple[Metrik, ...]] = {"wind": WIND, "wind_ohne_foil": WIND_OHNE_FOIL, "sup": SUP, "wake": WAKE,
                                         "welle": WELLE,
                                         "downwind": DOWNWIND, "paddel": PADDEL,
                                         # Ski/Snowboard alpin (01.12.2026): laengste/weiteste Fahrt wie Paddeln,
                                         # dazu seit 02.12.2026 die Schwung-Rekorde
                                         "fahrten": PADDEL + SCHNEE}
from .sportarten import REKORDE as _REKORDE  # noqa: E402
JE_SPORT: dict[str, tuple[Metrik, ...]] = {sp: SAETZE[satz] for sp, satz in _REKORDE.items()}

_cache: dict[str, tuple[float, dict | None]] = {}


def _lies(art: str, sid: int) -> dict | None:
    """Ergebnis aus data/<art>/<id>.json, im Prozess nach Datei-Zeitstempel gemerkt."""
    pfad = get_settings().data_dir / art / f"{sid}.json"
    try:
        mt = os.path.getmtime(pfad)
    except OSError:
        return None
    k = str(pfad)
    t = _cache.get(k)
    if t and t[0] == mt:
        return t[1]
    try:
        erg = (json.loads(pfad.read_text()) or {}).get("ergebnis")
    except (OSError, ValueError):
        erg = None
    _cache[k] = (mt, erg)
    return erg


def _downwind(db, sid: int) -> dict | None:
    from . import models
    from .api.sessions import _sport_zahlen
    s = db.get(models.Session, sid)
    res = s.result if s else None
    if res is None:
        return None
    try:
        return _sport_zahlen(s, res, json.loads(res.segments_json or "[]"), None)
    except (ValueError, TypeError):
        return None


def _welle_ozean(db, sid: int) -> dict | None:
    """Erkannte Wellen aus dem Cache; ohne erkennbare Wellenrichtung (welle_ozean -> None) wie bisher Lauf = Welle,
    damit die Session in den Rekorden nicht herausfaellt."""
    e = _lies("welle_ozean", sid)
    if e:
        return e
    from . import models
    res = db.query(models.AnalysisResult).filter_by(session_id=sid).first()
    try:
        segs = json.loads((res.segments_json if res else None) or "[]")
    except ValueError:
        return None
    if not segs:
        return None
    # Nur die Anzahl: ein langer Lauf ist ohne erkannte Richtung keine „laengste Welle" (Session mit 334-s-Lauf als
    # Rekord, 28.11.2026) — Laengen und Tempo zaehlen nur aus erkannten Wellen.
    return {"anzahl": len(segs), "laengste_s": None, "laengste_m": None, "weiteste_m": None, "verbunden_max": None,
            "vmax_kmh": None}


def _schwung(db, sid: int) -> dict | None:
    """Schwung-Summen der Session (analysis/schwung.py) aus metrics_json — von der Analyse geschrieben, kein Datei-Cache."""
    from . import models
    z = db.query(models.AnalysisResult.metrics_json).filter_by(session_id=sid).first()
    try:
        m = json.loads((z[0] if z else None) or "{}") or {}
    except (ValueError, TypeError):
        return None
    e = m.get("schwuenge") if isinstance(m, dict) else None
    return e if isinstance(e, dict) else None


def ergebnis(db, metrik: Metrik, sid: int, merk: dict) -> dict | None:
    k = (metrik.cache, sid)
    if k not in merk:
        merk[k] = (_downwind(db, sid) if metrik.cache == "downwind"
                   else _welle_ozean(db, sid) if metrik.cache == "welle_ozean"
                   else _schwung(db, sid) if metrik.cache == "schwung" else _lies(metrik.cache, sid))
    return merk[k]


def bestes(db, metrik: Metrik, zeilen: list[tuple], merk: dict) -> tuple | None:
    """`zeilen`: (session_id, …) — liefert (Wert, Zeile) des besten Eintrags oder None."""
    best = None
    for z in zeilen:
        e = ergebnis(db, metrik, z[0], merk)
        if not e:
            continue
        try:
            w = metrik.wert(e)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            w = None
        # Quoten zaehlen auch bei 0 % (16.12.2026): „0 % von 75" ist eine Aussage, ab der Mindestzahl Versuche;
        # bei Gleichstand gewinnt die groessere Anzahl. Alles andere wie bisher erst ab einem Wert ueber 0.
        if not w or w[0] is None or w[0] < 0 or (w[0] == 0 and not metrik.quote):
            continue
        if best is None or (w[0], w[1]) > (best[0][0], best[0][1]):
            best = (w, z)
    return best


def persoenlich(db, user_id: int, cut=None) -> list[dict]:
    """Eigene Bestwerte je Sportart (eine Zeile je Sportart mit Daten): [{sport, rekorde: {key: {...}}}].
    Nur eigene, nicht geloeschte, nicht gemeldete, fertige Sessions mit Datenqualitaet ok."""
    from sqlalchemy import or_

    from . import models
    from .tzlookup import tz_name
    S = models.Session
    q = (db.query(S.id, S.started_at, S.place_name, S.place_lat, S.place_lon, S.sport_class)
         .filter(S.user_id == user_id, S.deleted.isnot(True), S.flagged.isnot(True),
                 S.status.notin_(("recording", "live")), S.sport_class.in_(list(JE_SPORT)),
                 or_(S.data_quality.is_(None), S.data_quality == "ok")))
    from .api.community import _ab
    q = _ab(q, cut, S.started_at)   # auch „Gestern" (Zeitraum mit Obergrenze, 02.11.2026)
    je: dict[str, list] = {}
    for z in q.all():
        je.setdefault(z[5], []).append(z)
    merk: dict = {}
    out = []
    for sport in JE_SPORT:
        zeilen = je.get(sport)
        if not zeilen:
            continue
        rek = {}
        for m in JE_SPORT[sport]:
            b = bestes(db, m, zeilen, merk)
            if b is None:
                continue
            (wert, n), (sid, ts, place, lat, lon, _sp) = b
            rek[m.key] = {"session_id": sid, "value": round(float(wert), 3),
                          "started_at": ts.isoformat() if ts else None, "spot": place or None,
                          "tz": tz_name(lat, lon), "anzahl": int(n) if m.quote else None}
        if rek:
            out.append({"sport": sport, "rekorde": rek})
    return out
