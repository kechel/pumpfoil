"""Fremde Sessions (Stufe 1) in den normalen Community-Rekorden.

Haken: `api/community.community_records` ruft `rekorde_dazu` auf, nachdem die eigenen Rekorde stehen. Liegt ein
Partner-Wert hoeher, ersetzt er den Eintrag; die Kachel bekommt `heimat` und `extern_url` (Link zur Session auf der
Heimat, dort „Details nur auf …"), `session_id` bleibt leer und `user_id` auch (der Fahrer hat hier kein Konto,
hoechstens ein Gast-Konto ohne Sessions).

Nicht beruecksichtigt (die Partner-Daten haben es nicht): Rekorde je Spot, Foil-Band-Filter, Freunde-Ansicht,
Puls, Early Bird / Night Owl, Carves. Dann bleibt es bei den eigenen Rekorden.
"""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from .. import models, regionen
from ..api import community
from . import netzprofil
from . import konfig
from .modelle import FedFremdNutzer, FedFremdSession, FedPartner

log = logging.getLogger(__name__)

# Rekord-Schluessel -> Feld in den Stufe-1-Daten (s. stufe1._AR_FELDER)
FELD = {"distance": "best_distance_m", "duration": "best_duration_s", "speed": "best_speed_mps",
        "glide": "best_glide_s", "runs": "num_runs", "session_distance": "foiling_distance_m",
        "session_time": "foiling_time_s", "session_pumps": "pump_count", "session_total": "total_distance_m",
        "waves": "num_runs"}



def _ist_datei(kennung: str | None, d: dict | None) -> bool:
    """Von Hand hochgeladene Datei (FIT/GPX)? Seit Protokoll 6 (R2-F3) traegt die Netz-Kennung kein Praefix mehr — es
    zaehlt `herkunft` aus dem Stufe-1-Block; das Praefix nur noch fuer Altbestand."""
    if (d or {}).get("herkunft"):
        return d["herkunft"] == "datei"
    from ..teams import DATEI_PRAEFIXE
    return str(kennung or "").startswith(DATEI_PRAEFIXE)

def _sport_passt(f_sport: str | None, sport: str) -> bool:
    if sport == "all":
        return True
    return (f_sport or "pumpfoil") == sport


def rekorde_dazu(db: Session, out: dict, sport: str, accel_only: bool, spot: str | None, foil_band: str) -> None:
    if not konfig.aktiv() or spot is not None or not _band_pruefbar(foil_band):
        return
    from ..freunde import nur_freunde
    if nur_freunde():
        return
    region = regionen.aktuell()
    zeilen = (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
              .filter(FedPartner.aktiv.is_(True)).all())
    if not zeilen:
        return
    nutzer = {(n.partner_id, n.remote_id): n for n in db.query(FedFremdNutzer)}
    kandidaten = []
    for f, p in zeilen:
        if not _sport_passt(f.sport, sport):
            continue
        d = json.loads(f.daten_json)
        if d.get("rangliste") is False:      # nur ausdruecklich an diesen Knoten freigegeben, ohne Ja (21.11.2026)
            continue
        if not netzprofil.zaehlt(d, None):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
            continue
        if accel_only and d.get("detection") != "model":
            continue
        if not band_passt(foil_band, d.get("foil")):
            continue
        n = nutzer.get((p.id, f.remote_user_id))
        if region != "all" and not (n and n.land and regionen.passt(n.land, region)):
            continue
        kandidaten.append((f, p, d, n))
    for periode, rek in out.items():
        if not isinstance(rek, dict):
            continue
        cut = community._cutoff(periode)
        for metrik, feld in FELD.items():
            if metrik not in rek:
                continue
            eigen = rek[metrik] if isinstance(rek[metrik], dict) else {}
            # global eindeutig wie lokal (community.record): Wert auf 2 Stellen, frueherer Tag, Name (Jan 21.11.2026)
            def schluessel(v, tag, name):
                return (-round(float(v), 2), tag, (name or "").casefold())
            bester, bester_k = None, None
            for f, p, d, n in kandidaten:
                if cut is not None and (f.started_at is None or f.started_at < cut):
                    continue
                v = d.get(feld)
                if v is None or v <= 0:
                    continue
                k = schluessel(v, community.rang_tag(f.started_at), n.display_name if n else None)
                if bester_k is None or k < bester_k:
                    bester, bester_k = (v, f, p, d, n), k
            if bester is None:
                continue
            if float(eigen.get("value") or 0) > 0 and schluessel(eigen["value"], community.rang_tag(eigen.get("started_at")),
                                                                 eigen.get("name")) <= bester_k:
                continue
            v, f, p, d, n = bester
            rek[metrik] = {"session_id": None, "value": round(float(v), 2), "started_at": d.get("start"),
                           "run_idx": None, "name": (n.display_name if n else None) or "?",
                           "avatar_url": n.avatar_url if n else None, "user_id": None, "spot": d.get("ort"),
                           "track_preview": None, "tz": None, "heimat": p.instanz,
                           "anbieter": getattr(n, "anbieter", None) if n else None,      # „ueber <Anbieter>" (19.11.)
                           "extern_url": f"/federation/session/{f.session_uuid}"}


# Ranglisten (/api/community/leaders): Schluessel der Liste -> (Feld der Zeile, wie aus den Partner-Sessions)
_LISTEN = {"sessions": "sessions", "runs": "runs", "spots": "spots", "pumps": "pumps", "distance": "distance_m",
           "time": "time_s", "run_distance": "run_distance_m", "run_time": "run_time_s", "ride_total": "ride_total_m"}


def ranglisten_dazu(db: Session, out: dict, period: str, accel_only: bool, sport: str, foil_band: str,
                    spot: str | None, flat: list | None = None, ich_id: int | None = None) -> None:
    """Partner-Fahrer als eigene Zeilen in die Top-10-Listen (je Fahrer summiert wie bei den eigenen).

    04.12.2026: die Zeilen unter Platz 10 (eigene, Freunde) rechnen ihren Rang mit den Partner-Fahrern; Freunde auf
    anderen Knoten (Freundschaft ueber das Schatten-Konto, freunde_netz.py) stehen dort mit ihrem echten Rang — und in
    der Ansicht „nur Freunde" zaehlen genau diese Partner-Fahrer mit. `flat` = alle lokalen Zeilen aus community.leaders."""
    if not konfig.aktiv() or spot or not _band_pruefbar(foil_band):
        return
    from ..freunde import freund_ids, nur_freunde
    nf = nur_freunde()
    fids = (freund_ids(db, ich_id) - {ich_id}) if ich_id else set()
    if nf and not fids:
        return
    cut = community._cutoff(period)
    region = regionen.aktuell()
    nutzer = {(n.partner_id, n.remote_id): n for n in db.query(FedFremdNutzer)}
    je: dict[tuple[int, str], dict] = {}
    for f, p in (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
                 .filter(FedPartner.aktiv.is_(True)).all()):
        if not _sport_passt(f.sport, sport) or (cut is not None and (f.started_at is None or f.started_at < cut)):
            continue
        d = json.loads(f.daten_json)
        if d.get("rangliste") is False:      # nur ausdruecklich an diesen Knoten freigegeben, ohne Ja (21.11.2026)
            continue
        if not netzprofil.zaehlt(d, None):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
            continue
        if accel_only and d.get("detection") != "model":
            continue
        if not band_passt(foil_band, d.get("foil")):
            continue
        n = nutzer.get((p.id, f.remote_user_id))
        if region != "all" and not (n and n.land and regionen.passt(n.land, region)):
            continue
        if nf and not (n and n.user_id in fids):
            continue
        z = je.setdefault((p.id, f.remote_user_id), {
            "name": (n.display_name if n else None) or "?", "avatar_url": n.avatar_url if n else None,
            "user_id": None, "_fid": n.user_id if n else None, "fid": n.id if n else None, "land": n.land if n else None, "heimat": p.instanz,
            "anbieter": getattr(n, "anbieter", None) if n else None,
            "sessions": 0, "runs": 0, "_orte": set(), "pumps": 0, "distance_m": 0.0, "time_s": 0.0,
            "run_distance_m": 0.0, "run_time_s": 0.0, "ride_total_m": 0.0, "_beste": {}, "_beste_tag": {},
            "_tag": "0000"})
        tag = community.rang_tag(f.started_at)
        z["_tag"] = max(z["_tag"], tag)              # Summen: Tag der letzten Session im Zeitraum (wie lokal)
        z["sessions"] += 1
        z["runs"] += int(d.get("num_runs") or 0)
        if d.get("ort"):
            z["_orte"].add(d["ort"])
        z["pumps"] += int(d.get("pg_pump_count") or d.get("pump_count") or 0)
        z["distance_m"] += float(d.get("foiling_distance_m") or 0)
        z["time_s"] += float(d.get("foiling_time_s") or 0)
        for feld, quelle in (("run_distance_m", "best_distance_m"), ("run_time_s", "best_duration_s"),
                             ("ride_total_m", "total_distance_m")):
            v = float(d.get(quelle) or 0)
            if v > z[feld] or (v == z[feld] and v > 0 and tag < z["_beste_tag"].get(feld, "9999")):
                z[feld] = v
                z["_beste"][feld] = f"/federation/session/{f.session_uuid}"
                z["_beste_tag"][feld] = tag                # Bestwert: Tag seiner (fruehesten) Session
    if not je:
        return
    zeilen = []
    for z in je.values():
        z["spots"] = len(z.pop("_orte"))
        beste = z.pop("_beste")
        for k in ("distance_m", "time_s", "run_distance_m", "run_time_s", "ride_total_m"):
            z[k] = round(z[k], 1)
        z["_beste"] = beste
        zeilen.append(z)
    for liste, feld in _LISTEN.items():
        if not isinstance(out.get(liste), list):
            continue
        neu = [dict(z, session_id=None, extern_url=z["_beste"].get(feld), _tag=z["_beste_tag"].get(feld, z["_tag"]))
               for z in zeilen if z[feld] > 0]
        for x in neu:
            x.pop("_beste", None)
            x.pop("_beste_tag", None)
        # dieselbe Reihenfolge wie lokal (Wert, Tag, Name) — sonst ordnet jeder Knoten Gleichstaende anders (Jan 21.11.2026)
        alt = out[liste]
        out[liste] = sorted(alt + neu, key=lambda x: community.rang_schluessel(x, feld))[:10]
        if not nf and flat is not None:
            _unten_neu(out, liste, feld, alt, neu, flat, ich_id, fids)
    for liste in _LISTEN:
        for x in (out.get(liste) or []) + [(out.get("me") or {}).get(liste)] + ((out.get("freunde") or {}).get(liste) or []):
            if isinstance(x, dict):
                x.pop("_fid", None)


def saison_partner(db: Session, schluessel: list) -> dict:
    """Saison-Rangliste (04.12.2026): Partner-Fahrer der Saison-Tabelle (`fed:<partner_id>:<kennung>`, wie die Performance-
    Tageswerte) -> {schluessel: {name, avatar_url, land, heimat, fid, schatten}}; `schatten` = lokales Schatten-Konto
    (Freundschaft ueber das Netz, freunde_netz.py)."""
    paare = {}
    for k in schluessel:
        teile = str(k).split(":", 2)
        if len(teile) == 3 and teile[0] == "fed" and teile[1].isdigit():
            paare[(int(teile[1]), teile[2])] = k
    if not paare:
        return {}
    instanz = {p.id: p.instanz for p in db.query(FedPartner).filter(FedPartner.id.in_({a for a, _ in paare}))}
    aus = {}
    for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.partner_id.in_({a for a, _ in paare})):
        k = paare.get((n.partner_id, n.remote_id))
        if k is not None:
            aus[k] = {"name": n.display_name or "?", "avatar_url": n.avatar_url, "land": n.land,
                      "heimat": instanz.get(n.partner_id), "fid": n.id, "schatten": n.user_id}
    return aus


def _schluessel(x: dict):
    return x["user_id"] if x.get("user_id") is not None else ("fed", x.get("heimat"), x.get("name"))


def _unten_neu(out: dict, liste: str, feld: str, alt: list, neu: list, flat: list, ich_id, fids: set) -> None:
    """Eigene Zeile und Freunde unter Platz 10 nach dem Einmischen der Partner neu: Rang = 1 + alle (lokal und Partner)
    mit MEHR; wer durch Partner aus den ersten 10 gerutscht ist, steht jetzt darunter."""
    oben = {_schluessel(x) for x in out[liste]}
    werte = [float(x.get(feld) or 0) for x in flat] + [float(x.get(feld) or 0) for x in neu]

    def mit_rang(x: dict) -> dict:
        v = float(x.get(feld) or 0)
        return {**x, "rank": max(11, 1 + sum(1 for w in werte if w > v))}
    me = out.setdefault("me", {})
    fr = out.setdefault("freunde", {})
    kand = list(alt) + ([me[liste]] if me.get(liste) else []) + list(fr.get(liste) or []) \
        + [x for x in neu if x.get("_fid") in fids]
    ich = next((x for x in kand if ich_id is not None and x.get("user_id") == ich_id), None)
    me[liste] = mit_rang(ich) if (ich is not None and _schluessel(ich) not in oben and float(ich.get(feld) or 0) > 0) else None
    gesehen, freunde = set(), []
    for x in sorted(kand, key=lambda y: community.rang_schluessel(y, feld)):
        k = _schluessel(x)
        if k in oben or k in gesehen or not (x.get("user_id") in fids or x.get("_fid") in fids):
            continue
        gesehen.add(k)
        freunde.append(mit_rang(x))
    fr[liste] = freunde[:community.FREUNDE_MAX]


# ------------------------------------------------------------------ Team-Tafeln: Gaeste mit ihren Heimat-Sessions
_SUMME = {"sum_sessions": None, "sum_runs": "num_runs", "sum_pumps": "pump_count", "sum_distance": "foiling_distance_m",
          "sum_time": "foiling_time_s", "sum_spots": "ort"}
_SPRINT = {"sprint_100m": "sprint_100m_mps", "sprint_200m": "sprint_200m_mps", "sprint_300m": "sprint_300m_mps",
           "sprint_60s": "sprint_60s_mps"}


def zeile_pruefen(db: Session, kennzahl: str, z: dict) -> bool:
    """Bestenlisten-Zeile eines Fahrers, die ein ANDERER Knoten (Gastgeber) ausweist: jeder Beleg muss von der Heimat
    `z["heimat"]` signiert sein, und der Wert muss sich aus den signierten Kennzahlen ergeben (Bestwert bzw. Summe)."""
    from .events import gastgeber_schluessel
    from .stufe1 import beleg_pruefen
    heimat = str(z.get("heimat") or "")
    k = konfig.oeffentlich_b64() if heimat == konfig.instanz() else gastgeber_schluessel(db, heimat)
    belege = [beleg_pruefen(b, k) for b in (z.get("belege") or [])]
    if not belege or any(b is None or b.get("heimat") != heimat for b in belege):
        return False
    if len({b["session_uuid"] for b in belege}) != len(belege):
        return False                                   # dieselbe Session zweimal gezaehlt
    try:
        wert = float(z.get("value"))
    except (TypeError, ValueError):
        return False
    if kennzahl in FELD or kennzahl in _SPRINT:
        soll = max(float(b.get(_SPRINT.get(kennzahl) or FELD[kennzahl]) or 0) for b in belege)
    elif kennzahl in _SUMME:
        feld = _SUMME[kennzahl]
        if kennzahl == "sum_sessions":
            soll = len(belege)
        elif kennzahl == "sum_spots":
            soll = len({b.get("ort") for b in belege if b.get("ort")})
        elif kennzahl == "sum_pumps":
            soll = sum(int(b.get("pg_pump_count") or b.get("pump_count") or 0) for b in belege)
        else:
            soll = sum(float(b.get(feld) or 0) for b in belege)
    else:
        return False
    if z.get("je_lauf"):
        # Event-Daten (20.11.2026): Wertung je Lauf zaehlt nur die Laeufe im Fenster, Spots kommen aus den Event-Angaben —
        # der Wert kann also kleiner sein als das, was die Belege der ganzen Sessions hergeben, nie groesser.
        if kennzahl == "sum_spots":
            return 0 < wert <= len(belege)
        return 0 < wert <= soll + max(0.02, abs(soll) * 1e-6)
    return abs(soll - wert) <= max(0.02, abs(soll) * 1e-6)


def partner_spots_fuer(db: Session, spot_ids) -> set[tuple[int, str]]:
    """(partner_id, remote_spot_id) der Partner-Spots, die naeher als DUBLETTE_M an einem der lokalen Spots liegen —
    fuer Events/Team-Tafeln mit Spot-Beschraenkung (dieselbe Naehe wie beim Zusammenfuehren auf der Spot-Karte)."""
    from ..spots import abstand_m
    from .modelle import FedFremdSpot
    lokal = [(s.lat, s.lon) for s in db.query(models.Spot).filter(models.Spot.id.in_(list(spot_ids) or [-1]))
             if s.lat is not None and s.lon is not None]
    if not lokal:
        return set()
    return {(f.partner_id, f.remote_id) for f in db.query(FedFremdSpot)
            if any(abstand_m(la, lo, f.lat, f.lon) <= DUBLETTE_M for la, lo in lokal)}


def _band_pruefbar(band: str | None) -> bool:
    """Feste Baender lassen sich an Partner-Daten pruefen; „mine" und foil:<id> haengen an lokalen Foil-IDs."""
    return (band or "all") in community._BANDS_BY_KEY and band != "mine"


def band_passt(band: str | None, foil: dict | None) -> bool:
    """Foil-Band (api/community.FOIL_BANDS) fuer eine Partner-Session: Flaeche bzw. Streckung aus `foil`."""
    b = community._BANDS_BY_KEY.get(band or "all")
    if b is None or b["art"] == "alle":
        return True
    try:
        a, s = float(foil["flaeche_cm2"]), float(foil["spannweite_cm"])
    except (TypeError, KeyError, ValueError):
        return False              # ohne Foil-Angabe in keinem Band (wie lokal: Join auf foils)
    if a <= 0:
        return False
    w = a if b["art"] == "flaeche" else s * s / a
    return (b.get("von") is None or w >= b["von"]) and (b.get("bis") is None or w < b["bis"])


# ------------------------------------------------------------------ Event-Daten (event_daten.py, 20.11.2026)
def _event_spot_lagen(db: Session, spot_ids) -> list[tuple[float, float]]:
    return [(s.lat, s.lon) for s in db.query(models.Spot).filter(models.Spot.id.in_(list(spot_ids) or [-1]))
            if s.lat is not None and s.lon is not None]


def event_sessions(db: Session, n, event_id: int, sportart: str, fenster, *, accel_only: bool = False,
                   nur_brett: bool = False, foil_band: str | None = None, spot_lagen=None, ohne_dateien: bool = False,
                   je_lauf: bool = False) -> list[dict]:
    """Geoeffnete Event-Sessions eines Teilnehmers, die fuer diese Tafel zaehlen. Gefiltert wird mit dem, was die Heimat
    fuer das Event mitschickt (extra): minutengenaue Zeit, Spot-Lage, Foil, am Brett — unabhaengig von der
    Netz-Privatsphaere war das bis 01.12.2026; seitdem schickt die Heimat ohne Ort keine Lage (Spot-Events zaehlen den
    Fahrer dann nicht) und ohne genaue Startzeit nur die volle Stunde (`zeit_grob`, s. unten). `je_lauf`: Fenster
    ueberlappt (welche Laeufe zaehlen, entscheidet event_laeufe), sonst Start im Fenster wie lokal."""
    from ..spots import abstand_m
    from ..teams import DATEI_PRAEFIXE
    from .event_daten import _dt, sessions_von
    from .wechsel import extra_fps
    _extra = extra_fps(db, event_id)          # Event bewusst mit neuer Auswertung neu gerechnet (02.12.2026)
    out = []
    for k in sessions_von(db, event_id, n):
        b, x = k.get("block") or {}, k.get("extra") or {}
        if not _sport_passt(b.get("sport"), sportart):
            continue
        t0, t1 = _dt(x.get("start")), _dt(x.get("ende")) or _dt(x.get("start"))
        if t0 is None:
            continue
        # Grobe Zeit (01.12.2026, Review B2 — Startzeit im Netz aus): die Heimat schickt dann nur Sessions, die GANZ im
        # Event-Zeitraum liegen (sie kennt die genaue Zeit); die volle Stunde hier taugt nicht zum Pruefen der Grenzen.
        if fenster is not None and not x.get("zeit_grob"):
            if je_lauf:
                if not (t0 < fenster[1] and t1 >= fenster[0]):
                    continue
            elif not (fenster[0] <= t0 < fenster[1]):
                continue
        if ohne_dateien and _ist_datei(k.get("session_uuid"), b):
            continue
        if not netzprofil.zaehlt(b, fenster[0] if fenster else None, extra=_extra):   # Stand zum Event-Beginn (27.11.2026)
            continue
        if accel_only and b.get("detection") != "model":
            continue
        if nur_brett and not x.get("am_brett"):
            continue
        if foil_band and not band_passt(foil_band, x.get("foil")):
            continue
        if spot_lagen is not None:
            la = x.get("spot_lage")
            if not la or not any(abstand_m(a, o, la[0], la[1]) <= DUBLETTE_M for a, o in spot_lagen):
                continue
        out.append(k)
    return out


def _event_zeile(db: Session, n, p, k: str, sessions: list[dict], fenster, teilnahme_hash) -> dict | None:
    """Bestenlisten-Zeile eines Teilnehmers aus Event-Daten. Mit Wertung je Lauf (event_laeufe) dieselben Regeln wie
    lokal: Laufstart im Fenster, Duplikate einmal (bessere Datenlage)."""
    from .. import event_laeufe as EL
    from .. import pumpgleit_anzeige as PA
    from .event_daten import el_session, zaehlende as event_daten_zaehlende
    zeile = {"user_id": None, "name": n.display_name, "avatar_url": n.avatar_url, "heimat": p.instanz,
             "land_heimat": n.land, "anbieter": getattr(n, "anbieter", None), "fed_key": f"fed:{p.id}:{n.remote_id}",
             **({"wertungsklasse": n.wertungsklasse} if getattr(n, "wertungsklasse", None) else {}),
             **({"teilnahme_hash": teilnahme_hash} if teilnahme_hash else {})}
    if fenster is not None and EL.aktiv():
        els = [s for i, kk in enumerate(sessions) if (s := el_session(kk, -(i + 1), zeile["fed_key"])) is not None]
        zaehl = event_daten_zaehlende(els, fenster)
        w = EL.werte(k, els, zaehl, PA.AN).get(zeile["fed_key"])
        if not w:
            return None
        zeile["value"] = round(float(w["value"]), 2)
        zeile["je_lauf"] = True
        benutzt = [sessions[-s["id"] - 1] for s in els if zaehl.get(s["id"])]
        if "session_id" in w:
            kk = sessions[-w["session_id"] - 1]
            zeile.update({"session_id": None, "started_at": (kk.get("block") or {}).get("start"),
                          "spot": (kk.get("block") or {}).get("ort"), "tz": None,
                          "extern_url": f"/federation/session/{kk.get('session_uuid')}"
                                        + (f"?run={w['run_idx']}" + (f"&sprint={k}" if k in _SPRINT else "")
                                           if "run_idx" in w else ""),
                          **({"run_idx": w["run_idx"]} if "run_idx" in w else {}),
                          "belege": [kk["beleg"]] if kk.get("beleg") else []})
        else:
            zeile["belege"] = [kk["beleg"] for kk in benutzt if kk.get("beleg")]
        return zeile
    werte = [(kk, kk.get("block") or {}) for kk in sessions]
    if k in FELD or k in _SPRINT:
        feld = _SPRINT.get(k) or FELD[k]
        beste = max(((d.get(feld) or 0, kk, d) for kk, d in werte), key=lambda x: x[0], default=(0, None, None))
        if not beste[0]:
            return None
        zeile.update({"value": round(float(beste[0]), 2), "session_id": None, "started_at": beste[2].get("start"),
                      "spot": beste[2].get("ort"), "tz": None,
                      "extern_url": f"/federation/session/{beste[1].get('session_uuid')}",
                      "belege": [beste[1]["beleg"]] if beste[1].get("beleg") else []})
        return zeile
    if k in _SUMME:
        if k == "sum_sessions":
            wert = len(werte)
        elif k == "sum_spots":
            wert = len({(kk.get("extra") or {}).get("spot") or d.get("ort") for kk, d in werte
                        if (kk.get("extra") or {}).get("spot") or d.get("ort")})
        elif k == "sum_pumps":
            wert = sum(int(d.get("pg_pump_count") or d.get("pump_count") or 0) for _kk, d in werte)
        else:
            wert = sum(float(d.get(_SUMME[k]) or 0) for _kk, d in werte)
        if not wert:
            return None
        zeile["value"] = round(float(wert), 2)
        zeile["belege"] = [kk["beleg"] for kk, _d in werte if kk.get("beleg")]
        if k == "sum_spots":
            zeile["je_lauf"] = True          # Spots aus `extra` (auch verborgene): Beleg traegt den Ort nicht immer
        return zeile
    return None


def team_gaeste_dazu(db: Session, out: list[dict], tf, member_ids, period: str, fenster, nur_spots,
                     ohne_dateien: bool) -> None:
    """Gast-Mitglieder (ueber ihre Heimat angemeldet) haben hier keine eigenen Sessions — ihre Stufe-1-Kennzahlen
    von der Heimat zaehlen in der Team-Tafel mit. Brett-only und feste Foil-Baender seit 12.11.2026 ueber `am_brett`/`foil`
    der Partner-Daten (Baustein 5); „mein Foil" bleibt lokal."""
    from ..teams import ALLE, DATEI_PRAEFIXE
    from .wechsel import extra_fps
    _extra = extra_fps(db, getattr(tf, "event_id", None))
    if not konfig.aktiv() or (tf.foil_band or "all") not in community._BANDS_BY_KEY or tf.foil_band == "mine":
        return                  # „mein Foil" und foil:<id> sind lokal (eigene Foil-IDs) — fuer Partner nicht pruefbar
    # Spot-Beschraenkung (11.11.2026): `nur_spots` = Liste der lokalen Spot-IDs (Event/Team) -> nur Partner-Sessions an
    # nahen Partner-Spots. Aeltere Aufrufer geben True/False: True ohne Liste = nicht pruefbar -> wie bisher aussetzen.
    spot_erlaubt = None
    if nur_spots is True:
        return
    from .fedweit import FedTeilnehmer
    if nur_spots:
        spot_erlaubt = partner_spots_fuer(db, nur_spots)
        if not spot_erlaubt and not isinstance(member_ids, FedTeilnehmer):
            return                # Event-Daten pruefen den Spot selbst (Lage aus `extra`)
    teilnahme_hash: dict[int, str | None] = {}
    if member_ids == ALLE:
        # Knoten-globales Event (AUFTRAG-2, 14.11.2026): zaehlt nur noch die EIGENEN Fahrer. Bis dahin zaehlte hier jeder
        # Partner-Fahrer, der sich nicht abgemeldet hatte (Befund 4: unabhaengig von seiner Netzweit-Wahl).
        return
    elif isinstance(member_ids, FedTeilnehmer):
        # Federationsweites Event: nur Partner-Fahrer mit gueltiger Teilnahme (Opt-in je Event, fedweit.py)
        fremde = [(uid, n) for uid, n, _h in member_ids.fremde]
        teilnahme_hash = {id(n): h for _uid, n, h in member_ids.fremde}
    elif isinstance(member_ids, list):
        fremde = [(n.user_id, n) for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.in_(member_ids or [-1]))]
    else:
        return
    if not fremde:
        return
    partner = {p.id: p for p in db.query(FedPartner).filter_by(aktiv=True)}
    cut = community._cutoff(period)
    ev_id = getattr(member_ids, "event_id", None)
    spot_lagen = _event_spot_lagen(db, nur_spots) if nur_spots else None
    for uid, n in fremde:
        p = partner.get(n.partner_id)
        if p is None:
            continue
        if getattr(n, "event_daten", False):
            from .. import event_laeufe as EL
            ks = event_sessions(db, n, ev_id, tf.sportart, fenster, accel_only=tf.accel_only, nur_brett=tf.nur_brett,
                                foil_band=tf.foil_band, spot_lagen=spot_lagen, ohne_dateien=ohne_dateien,
                                je_lauf=fenster is not None and EL.aktiv())
            z = _event_zeile(db, n, p, tf.kennzahl, ks, fenster, teilnahme_hash.get(id(n))) if ks else None
            if z is not None:
                out.append(z)
            continue
        werte = []
        for f in db.query(FedFremdSession).filter_by(partner_id=p.id, remote_user_id=n.remote_id):
            if not _sport_passt(f.sport, tf.sportart):
                continue
            if fenster is not None:
                if f.started_at is None or not (fenster[0] <= f.started_at < fenster[1]):
                    continue
            elif cut is not None and (f.started_at is None or f.started_at < cut):
                continue
            d = json.loads(f.daten_json)
            if ohne_dateien and _ist_datei(f.session_uuid, d):
                continue
            if d.get("rangliste") is False:      # nur ausdruecklich an diesen Knoten freigegeben, ohne Ja (21.11.2026)
                continue
            if not netzprofil.zaehlt(d, (fenster[0] if fenster else None), extra=_extra):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
                continue
            if tf.accel_only and d.get("detection") != "model":
                continue
            if tf.nur_brett and not d.get("am_brett"):
                continue                  # Baustein (5): Partner melden `am_brett` seit 12.11.2026
            if not band_passt(tf.foil_band, d.get("foil")):
                continue
            if spot_erlaubt is not None and (p.id, str(d.get("spot") or "")) not in spot_erlaubt:
                continue
            werte.append((f, d))
        if not werte:
            continue
        k = tf.kennzahl
        u = db.get(models.User, uid) if uid else None
        zeile = {"user_id": uid, "name": u.display_name if u else n.display_name, "avatar_url": n.avatar_url,
                 "heimat": p.instanz, "land_heimat": n.land, "anbieter": getattr(n, "anbieter", None),
                 **({"teilnahme_hash": teilnahme_hash[id(n)]} if teilnahme_hash.get(id(n)) else {}),
                 **({} if uid else {"fed_key": f"fed:{p.id}:{n.remote_id}"})}   # Team-Wertung (teams_netz.py)
        if k in FELD or k in _SPRINT:
            feld = _SPRINT.get(k) or FELD[k]
            beste = max(((d.get(feld) or 0, f, d) for f, d in werte), key=lambda x: x[0])
            if not beste[0]:
                continue
            zeile.update({"value": round(float(beste[0]), 2), "session_id": None, "started_at": beste[2].get("start"),
                          "spot": beste[2].get("ort"), "tz": None,
                          "extern_url": f"/federation/session/{beste[1].session_uuid}",
                          "belege": [beste[2]["beleg"]] if beste[2].get("beleg") else []})
        elif k in _SUMME:
            feld = _SUMME[k]
            if k == "sum_sessions":
                wert = len(werte)
            elif k == "sum_spots":
                wert = len({d.get("ort") for _f, d in werte if d.get("ort")})
            elif k == "sum_pumps":
                wert = sum(int(d.get("pg_pump_count") or d.get("pump_count") or 0) for _f, d in werte)
            else:
                wert = sum(float(d.get(feld) or 0) for _f, d in werte)
            if not wert:
                continue
            zeile["value"] = round(float(wert), 2)
            zeile["belege"] = [d["beleg"] for _f, d in werte if d.get("beleg")]
        else:
            continue
        out[:] = [r for r in out if not (uid and r["user_id"] == uid)] + [zeile]


# ------------------------------------------------------------------ Banner netzweit
def eigene_foiler(db: Session) -> int:
    """Eigene Konten = alle Nutzer ohne die Gast-/Schatten-Konten von Fahrern anderer Instanzen (die zaehlt ihre Heimat)."""
    from sqlalchemy import func
    alle = db.query(func.count(models.User.id)).scalar() or 0
    gaeste = (db.query(func.count(func.distinct(FedFremdNutzer.user_id)))
              .filter(FedFremdNutzer.user_id.isnot(None)).scalar() or 0)
    return int(alle) - int(gaeste)


def banner_dazu(db: Session, data: dict) -> None:
    """Banner-Zahlen („Wir sind schon N Pumpfoiler an …") ueber die ganze Federation, schon ab Stufe 1 (Jan 11.11.2026).
    Foiler: eigene Konten + die von jedem Partner gemeldete Zahl seiner Konten (/fed/v1/live; vor der ersten Meldung 0).
    Sessions/Pumps: die Stufe-1-Sessions der Partner in den Pump-Sportarten wie lokal. Spots: Orte der
    Partner-Sessions, die es hier nicht schon als Spot-Namen gibt (verborgener Ort zaehlt nicht)."""
    if not konfig.aktiv():
        return
    # Relay-Stufe 1 (zahlen.py, 12.11.2026): sind Summen anderer Knoten da, zaehlt jeder Knoten im Netz genau einmal mit
    # seinen eigenen, signierten Angaben -> ueberall dieselben Zahlen (auch ohne direkte Partnerschaft).
    from . import zahlen
    ns = zahlen.netz_summe(db)
    if ns is not None:
        data.update({k: ns[k] for k in ("foilers", "sessions", "pumps", "spots")})
        return
    partner = db.query(FedPartner).filter(FedPartner.aktiv.is_(True)).all()
    if not partner:
        return
    ids = [p.id for p in partner]
    foiler = eigene_foiler(db)
    for p in partner:
        foiler += int(p.foiler_anzahl or 0)
    sessions = pumps = 0
    for f in db.query(FedFremdSession).filter(FedFremdSession.partner_id.in_(ids)):
        if (f.sport or "pumpfoil") not in community.PUMP_SPORTARTEN:
            continue
        try:
            d = json.loads(f.daten_json or "{}")
        except ValueError:
            continue
        sessions += 1
        pumps += int(d.get("pump_count") or 0)
    from .modelle import FedFremdSpot
    neue_spots = 0
    if db.query(FedFremdSpot.id).first():           # Partner melden Spots (Stufe 1): genau wie die Spot-Karte zaehlen
        _, neue_spots = spots_zusammen(db, community._spot_eintraege(db, None, False, "all"))
    data["foilers"] = foiler
    data["sessions"] = int(data.get("sessions") or 0) + sessions
    data["pumps"] = int(data.get("pumps") or 0) + pumps
    data["spots"] = int(data.get("spots") or 0) + neue_spots


# ------------------------------------------------------------------ „gerade am Pumpen" der Partner
def live_partner(db: Session) -> int:
    """Summe der zuletzt gemeldeten Zaehler aller aktiven Partner (nur, wenn nicht aelter als 3 Minuten). Nur eine Zahl
    je Instanz — wer wo pumpt, geht nicht ueber die Leitung."""
    if not konfig.aktiv():
        return 0
    from datetime import datetime, timedelta, timezone
    from . import zahlen
    fremd = zahlen.live_fremd(db)           # Relay-Stufe 1: alle Knoten, nicht nur die direkten Partner
    if fremd is not None:
        return fremd
    grenze = datetime.now(timezone.utc) - timedelta(minutes=3)
    return sum(int(p.live_anzahl or 0) for p in db.query(FedPartner).filter(FedPartner.aktiv.is_(True))
               if p.live_at and p.live_at >= grenze)


def event_summen_dazu(db: Session, hit: dict, ids, sportart: str, accel_only: bool, fenster, mit_spots,
                      ohne_dateien: bool) -> None:
    """Gesamtsummen eines Events um die Partner-Fahrer ergaenzen (gleiche Auswahl wie team_gaeste_dazu). `mit_spots` =
    Liste der Event-Spots (dann nur Partner-Sessions an nahen Partner-Spots), True ohne Liste = aussetzen (alt)."""
    from ..teams import ALLE, DATEI_PRAEFIXE
    from .wechsel import extra_fps
    _extra = extra_fps(db, getattr(ids, "event_id", None))
    if not konfig.aktiv() or mit_spots is True:
        return
    spot_erlaubt = partner_spots_fuer(db, mit_spots) if mit_spots else None
    from .fedweit import FedTeilnehmer
    if spot_erlaubt is not None and not spot_erlaubt and not isinstance(ids, FedTeilnehmer):
        return
    if ids == ALLE:
        return                    # knoten-global: nur eigene Fahrer (AUFTRAG-2)
    elif isinstance(ids, FedTeilnehmer):
        fremde = [n for _uid, n, _h in ids.fremde]
        _event_summen(db, hit, [n for n in fremde if getattr(n, "event_daten", False)], ids.event_id, sportart,
                      accel_only, fenster, mit_spots, ohne_dateien)
        fremde = [n for n in fremde if not getattr(n, "event_daten", False)]
    elif isinstance(ids, list) and ids:
        fremde = db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.in_(ids)).all()
    else:
        return
    aktiv = {p.id for p in db.query(FedPartner).filter_by(aktiv=True)}
    orte, aktive = set(), set()
    for n in fremde:
        if n.partner_id not in aktiv:
            continue
        for f in db.query(FedFremdSession).filter_by(partner_id=n.partner_id, remote_user_id=n.remote_id):
            if not _sport_passt(f.sport, sportart) or f.started_at is None or not (fenster[0] <= f.started_at < fenster[1]):
                continue
            d = json.loads(f.daten_json)
            if ohne_dateien and _ist_datei(f.session_uuid, d):
                continue
            if d.get("rangliste") is False:      # nur ausdruecklich an diesen Knoten freigegeben, ohne Ja (21.11.2026)
                continue
            if not netzprofil.zaehlt(d, fenster[0], extra=_extra):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
                continue
            if accel_only and d.get("detection") != "model":
                continue
            if spot_erlaubt is not None and (n.partner_id, str(d.get("spot") or "")) not in spot_erlaubt:
                continue
            hit["sessions"] += 1
            hit["runs"] += int(d.get("num_runs") or 0)
            hit["pumps"] += int(d.get("pg_pump_count") or d.get("pump_count") or 0)
            hit["distance_m"] = round(hit["distance_m"] + float(d.get("foiling_distance_m") or 0), 1)
            hit["time_s"] = round(hit["time_s"] + float(d.get("foiling_time_s") or 0), 1)
            if d.get("ort"):
                orte.add((n.partner_id, d["ort"]))
            aktive.add((n.partner_id, n.remote_id))
    hit["spots"] += len(orte)
    hit["aktive"] += len(aktive)


def _event_summen(db: Session, hit: dict, fremde: list, event_id, sportart: str, accel_only: bool, fenster, mit_spots,
                  ohne_dateien: bool) -> None:
    """Gesamtsummen aus Event-Daten (event_daten.py). Mit Wertung je Lauf nur die zaehlenden Laeufe (event_laeufe)."""
    if not fremde or event_id is None:
        return
    from .. import event_laeufe as EL
    from .. import pumpgleit_anzeige as PA
    from .event_daten import el_session, zaehlende as event_daten_zaehlende
    spot_lagen = _event_spot_lagen(db, mit_spots) if mit_spots else None
    je_lauf = fenster is not None and EL.aktiv()
    aktiv = {p.id for p in db.query(FedPartner).filter_by(aktiv=True)}
    orte, aktive = set(), set()
    for n in fremde:
        if n.partner_id not in aktiv:
            continue
        ks = event_sessions(db, n, event_id, sportart, fenster, accel_only=accel_only, spot_lagen=spot_lagen,
                            ohne_dateien=ohne_dateien, je_lauf=je_lauf)
        if not ks:
            continue
        if je_lauf:
            key = f"fed:{n.partner_id}:{n.remote_id}"
            els = [s for i, k in enumerate(ks) if (s := el_session(k, -(i + 1), key)) is not None]
            zaehl = event_daten_zaehlende(els, fenster)
            for kz, feld in (("sum_runs", "runs"), ("sum_pumps", "pumps"), ("sum_distance", "distance_m"), ("sum_time", "time_s")):
                w = EL.werte(kz, els, zaehl, PA.AN).get(key)
                if w:
                    hit[feld] = round(hit[feld] + float(w["value"]), 1) if feld in ("distance_m", "time_s") else hit[feld] + int(w["value"])
            gezaehlt = [ks[-s["id"] - 1] for s in els if zaehl.get(s["id"])]
        else:
            gezaehlt = ks
            for k in ks:
                d = k.get("block") or {}
                hit["runs"] += int(d.get("num_runs") or 0)
                hit["pumps"] += int(d.get("pg_pump_count") or d.get("pump_count") or 0)
                hit["distance_m"] = round(hit["distance_m"] + float(d.get("foiling_distance_m") or 0), 1)
                hit["time_s"] = round(hit["time_s"] + float(d.get("foiling_time_s") or 0), 1)
        if not gezaehlt:
            continue
        hit["sessions"] += len(gezaehlt)
        for k in gezaehlt:
            x = k.get("extra") or {}
            if x.get("spot") or x.get("spot_name"):
                orte.add((n.partner_id, x.get("spot") or x.get("spot_name")))
        aktive.add((n.partner_id, n.remote_id))
    hit["spots"] += len(orte)
    hit["aktive"] += len(aktive)


# ------------------------------------------------------------------ Feed „Sessions / Alle"
def feed_gruppen_dazu(db: Session, gruppen: list[dict], sport: str, accel_only: bool, name: str | None,
                      spot: str | None, team: str | None, board: bool, user=None) -> list[dict]:
    """Stufe-1-Sessions der Partner als Tages-Gruppen (ein Fahrer, ein Tag) in den gruppierten Feed einsortieren (Jan
    11.11.2026: „in sessions / alle sehe ich die vom anderen node noch nicht"). Neueste Gruppe zuerst, wie lokal.
    Brett-Filter seit 12.11.2026 ueber `am_brett` der Partner. Link auf /federation/session/<uuid>; ohne Likes."""
    if not konfig.aktiv():
        return gruppen
    # Team-Filter (11.11.2026): Partner-Sessions der Team-Mitglieder, die als Gast dabei sind (Schatten-Konto im Team),
    # dieselben 30 Tage wie lokal (community._team_filter).
    nur_remote: set[tuple[int, str]] | None = None
    seit_team = None
    if team is not None:
        if user is None:
            return gruppen
        from datetime import datetime, timedelta, timezone
        ids = set(community._team_mitglieder(db, team, user))
        nur_remote = {(n.partner_id, n.remote_id) for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.in_(ids or {-1}))}
        if not nur_remote:
            return gruppen
        seit_team = datetime.now(timezone.utc) - timedelta(days=community.TEAM_FEED_TAGE)
    # Ansicht „Freunde" (?friends=1, 10.12.2026): nur Partner-Fahrer, mit denen der Betrachter ueber ihr Schatten-Konto
    # befreundet ist (freunde_netz.py) — vorher kamen hier ALLE Partner-Sessions dazu, wie in „Alle".
    from ..freunde import freund_ids, nur_freunde
    if nur_freunde():
        fids = freund_ids(db, user.id) if user is not None else set()
        freunde_remote = {(n.partner_id, n.remote_id) for n in
                          db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.in_(fids or {-1}))}
        if not freunde_remote:
            return gruppen
        nur_remote = freunde_remote if nur_remote is None else (nur_remote & freunde_remote)
        if not nur_remote:
            return gruppen
    from ..sportprofil import profil
    nutzer = {(n.partner_id, n.remote_id): n for n in db.query(FedFremdNutzer)}
    neu: dict[tuple, dict] = {}
    for f, p in (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
                 .filter(FedPartner.aktiv.is_(True)).order_by(FedFremdSession.started_at.desc()).limit(2000)):
        if not _sport_passt(f.sport, sport):
            continue
        if nur_remote is not None and (p.id, f.remote_user_id) not in nur_remote:
            continue
        if seit_team is not None and (f.started_at is None or f.started_at < seit_team):
            continue
        try:
            d = json.loads(f.daten_json or "{}")
        except ValueError:
            continue
        if int(d.get("num_runs") or 0) <= 0 and d.get("detection") != "model":
            continue
        if accel_only and d.get("detection") != "model":
            continue
        if board and not d.get("am_brett"):
            continue
        n = nutzer.get((p.id, f.remote_user_id))
        nname = (n.display_name if n else None) or None
        if name and (not nname or name.lower() not in nname.lower()):
            continue
        ort = d.get("ort") or None
        if spot and (not ort or ort.strip().lower() != spot.strip().lower()):
            continue
        brief, spuren = fremd_brief(f, p, d, n, db)
        start = brief["started_at"]
        key = (p.id, f.remote_user_id, (start or "")[:10])
        g = neu.get(key)
        if g is None:
            g = neu[key] = {"kind": "group", "user_id": None, "heimat": p.instanz, "name": nname,
                            "avatar_url": brief["avatar_url"], "author_new": False, "date": key[2], "spot": None,
                            "tz": None, "count": 0, "foiling_km": 0.0, "foiling_time_s": 0.0, "pump_count": 0,
                            "max_speed_mps": None, "track_previews": [], "_spots": [], "sessions": []}
        g["sessions"].append(brief)
        g.setdefault("_spuren", []).append((ort or "", spuren))
        if not spuren and brief.get("track_preview") and str(brief["track_preview"]).startswith('{"bild"'):
            g.setdefault("_bilder", []).append(brief["track_preview"])      # Stufe 1: je Session ein Minibild
        if ort and ort not in g["_spots"]:
            g["_spots"].append(ort)
        g["count"] += 1
        g["foiling_km"] = round(g["foiling_km"] + brief["foiling_km"], 2)
        g["foiling_time_s"] += float(d.get("foiling_time_s") or 0)
        g["pump_count"] += int(d.get("pump_count") or 0)
        if brief["max_speed_mps"] is not None:
            g["max_speed_mps"] = max(g["max_speed_mps"] or 0, brief["max_speed_mps"])
    if not neu:
        return gruppen
    for g in neu.values():                          # Tages-Gruppe: eine Kombi-Spur je Spot wie lokal (_attach_group_preview)
        je_spot: dict[str, list] = {}
        for o, sp in g.pop("_spuren", []):
            je_spot.setdefault(o, []).extend(sp)
        bilder = g.pop("_bilder", [])
        if g["count"] >= 2:
            g["track_previews"] = [v for v in (_spuren_vorschau(sp, 600) for sp in je_spot.values() if sp) if v] + bilder[:4]

    def neueste(g: dict) -> str:
        from datetime import datetime, timezone
        v = (g.get("sessions") or [{}])[0].get("started_at") or ""
        try:
            return datetime.fromisoformat(v).astimezone(timezone.utc).isoformat()
        except ValueError:
            return ""
    return sorted(gruppen + list(neu.values()), key=neueste, reverse=True)


def fremd_brief(f, p, d: dict, n, db: Session | None = None) -> tuple[dict, list]:
    """Eine Partner-Session in der Form der lokalen Community-Karte (renderCommunitySession) — Feed UND Profilseite
    (Jan 02.12.2026: „warum haben wir immer eigene ansichten fuer fed-daten ueberhaupt?"). Gibt (Karte, Laufspuren)."""
    from ..sportprofil import profil
    nname = (n.display_name if n else None) or None
    ort = d.get("ort") or None
    start = f.started_at.isoformat() if f.started_at else d.get("start")
    vorschau = None
    spuren: list = []
    fotos: list = []
    if f.details_json:                          # Stufe 2: Lauf-Form fuer die Kachel (11.11.2026)
        try:
            dd = json.loads(f.details_json)
            vorschau = dd.get("vorschau")
            fotos = [u for u in (dd.get("fotos") or []) if isinstance(u, str)]
            spuren = [lauf for lauf in (dd.get("lauf_spuren") or []) if len(lauf) >= 2]
            if not vorschau and spuren:
                vorschau = _spuren_vorschau(spuren, 400)
        except (ValueError, KeyError, IndexError, TypeError):
            vorschau = None
    if not vorschau and db is not None:         # Stufe 1: Minibild der Fahrtform (formbild.py, 03.12.2026) als Maske
        vorschau = bild_vorschau(db, d)
    brief = {"session_id": -f.id, "link": f"/federation/session/{f.session_uuid}", "heimat": p.instanz,
             "ort_verborgen": False, "started_at": start, "ended_at": None, "tz": None, "name": nname,
             "user_id": None, "author_new": False, "avatar_url": n.avatar_url if n else None, "spot": ort,
             "caption": (str(d["caption"])[:40] if d.get("caption") else None), "track_preview": vorschau,
             "runs": int(d.get("num_runs") or 0),
             "foiling_km": round(float(d.get("foiling_distance_m") or 0) / 1000.0, 2),
             "gesamt_km": round(float(d["total_distance_m"]) / 1000.0, 2) if d.get("total_distance_m") else None,
             "sport_profil": profil(f.sport), "sport_class": f.sport, "max_speed_mps": d.get("max_speed_mps"),
             "detection": d.get("detection"), "foil_id": None, "foil": _foil_kachel(d.get("foil")),
             "setup": _setup_kachel(d.get("ausruestung")),
             "like_count": int(d.get("like_count") or 0), "comment_count": int(d.get("comment_count") or 0),
             "liked": False, "photo_count": len(fotos), "thumb_url": None}
    if fotos and db is not None:                # Stufe-2-Foto als Vorschaubild, lokale Kopie (fehlt sie: Hintergrund)
        from .medien import lokal
        brief["thumb_url"] = lokal(db, fotos[0])
    return brief, spuren


def bild_vorschau(db: Session, d: dict) -> str | None:
    """Kachel-Minibild aus Stufe 1 (`bilder.mini`, sonst die Ersatzzeichnung) als lokale Kopie — TrackPreview zeigt
    {"bild": url} als einfarbige Maske in der Farbe des Modus."""
    from .medien import lokal
    b = d.get("bilder") if isinstance(d.get("bilder"), dict) else {}
    url = b.get("mini") if isinstance(b.get("mini"), str) else None
    if not url and isinstance(d.get("ersatzbild"), str):       # nur Zeichnung (gps=false): die Zeichnung als Minibild
        url = d["ersatzbild"]
    if not url:
        return None
    u = lokal(db, url)
    return json.dumps({"bild": u}) if u else None


def _spuren_vorschau(spuren: list, max_pts: int) -> str | None:
    """Mini-Spur aus Stufe-2-lauf_spuren ([[lon, lat], ...] je Lauf), alle in EINEM Rahmen."""
    import math
    from ..analysis.preview import _render
    lats = [p_[1] for lauf in spuren for p_ in lauf]
    if not lats:
        return None
    cosl = math.cos(math.radians(sum(lats) / len(lats))) or 1e-6
    return _render([[(p_[0] * cosl, p_[1]) for p_ in lauf] for lauf in spuren], 100.0, 4.0, max_pts)


def _foil_kachel(fo) -> dict | None:
    """Stufe-1-Foil in die Form der lokalen Kachel (foilLabel: brand/model/size, AR aus Flaeche/Spannweite)."""
    if not isinstance(fo, dict) or not (fo.get("marke") or fo.get("modell")):
        return None
    return {"brand": fo.get("marke") or "", "model": fo.get("modell") or "", "size": fo.get("groesse") or "",
            "area_cm2": fo.get("flaeche_cm2"), "span_cm": fo.get("spannweite_cm")}


def _setup_kachel(a) -> dict | None:
    """Stufe-1-Ausruestung (Stab als Text, Mast in cm, Brett-Name) in die setup-Form der lokalen Kachel."""
    if not isinstance(a, dict):
        return None
    setup = {"stab": {"brand": str(a["stab"]), "model": "", "size": ""} if a.get("stab") else None,
             "mast_len_cm": int(a["mast_cm"]) if a.get("mast_cm") else None,
             "board": {"name": str(a["board"])} if a.get("board") else None}
    return setup if any(setup.values()) else None


# ------------------------------------------------------------------ Spot-Karte
DUBLETTE_M = 150.0          # naeher als das: derselbe Spot (wie spots.DUBLETTE_M ungefaehr)


def spots_zusammen(db: Session, eintraege: list[dict]) -> tuple[list[dict], int]:
    """Spots der Partner in die Eintraege der Spot-Karte: liegt einer naeher als DUBLETTE_M an einem vorhandenen (eigenen
    oder schon eingefuegten), zaehlen seine Sessions dort mit, sonst wird er ein eigener Eintrag (spot_id None, Klick
    filtert nach Name — so findet der Feed auch die Partner-Sessions dort). Gibt (Eintraege, neue Spots) zurueck."""
    if not konfig.aktiv():
        return eintraege, 0
    from ..spots import abstand_m
    from .modelle import FedFremdSpot
    neu = 0
    for s in (db.query(FedFremdSpot).join(FedPartner, FedPartner.id == FedFremdSpot.partner_id)
              .filter(FedPartner.aktiv.is_(True)).all()):
        nah = min(eintraege, key=lambda e: abstand_m(e["lat"], e["lon"], s.lat, s.lon), default=None)
        if nah is not None and abstand_m(nah["lat"], nah["lon"], s.lat, s.lon) <= DUBLETTE_M:
            nah["sessions"] = int(nah.get("sessions") or 0) + int(s.sessions or 0)
            continue
        eintraege.append({"spot": s.name, "spot_id": None, "water": s.zusatz, "lat": s.lat, "lon": s.lon,
                          "sessions": int(s.sessions or 0)})
        neu += 1
    return eintraege, neu


def spot_notizen_dazu(db: Session, sp, user_id: int | None = None) -> list[dict]:
    """Spot-Beschreibungen der Partner-Fahrer fuer einen EIGENEN Spot (Partner-Spot naeher als DUBLETTE_M), in der Form
    von spotnotes._note_out; `fremd`: Like/Melden gehen ueber /api/fed/spotnotiz/<-id>/… an die Heimat (dort moderiert);
    Zahl aus Stufe 1, eigener Like/Meldung aus fed_notiz_mein."""
    if not konfig.aktiv() or sp.lat is None or sp.lon is None:
        return []
    from ..spots import abstand_m
    from .modelle import FedFremdSpotNotiz as N, FedNotizMein
    mein = {(r.notiz_id, r.art) for r in db.query(FedNotizMein).filter_by(user_id=user_id)} if user_id else set()
    d = DUBLETTE_M / 111000.0
    out = []
    for n in (db.query(N).join(FedPartner, FedPartner.id == N.partner_id)
              .filter(FedPartner.aktiv.is_(True), N.lat.between(sp.lat - d, sp.lat + d),
                      N.lon.between(sp.lon - 3 * d, sp.lon + 3 * d)).all()):
        if abstand_m(sp.lat, sp.lon, n.lat, n.lon) > DUBLETTE_M:
            continue
        out.append({"id": -n.id, "user_id": None, "name": n.name, "avatar_url": n.avatar_url, "text": n.text,
                    "photos": [], "like_count": int(n.likes or 0), "liked": (n.id, "like") in mein,
                    "my_report": (n.id, "melden") in mein, "updated_at": n.aktualisiert, "mine": False, "fremd": True})
    return out


_GRUEN_CACHE: dict = {"t": 0.0, "wert": None}


def eigene_gruene_spots(db: Session) -> list[list[float]]:
    """Lage der gerade EINZELN gruenen eigenen Spots (gleiche Regel wie die Karte, devices.aktive_spots: >= 4 Fahrer in
    180 Tagen, jemand gerade aktiv) — nur ja/nein, keine Zahl, kein Fahrer. Freundes-Gruen bleibt lokal.

    01.12.2026 (Review B3 / audit-stufe1 L4): fuers Netz zaehlen nur Fahrer, deren Ort ins Netz darf (netzprivat.ort_ids:
    mit Ja, nie unter 16, keine Gaeste, Netz-„Ort" bei Fahrer UND Knoten an) — sowohl fuer die Schwelle (>= 4 Fahrer)
    als auch als „gerade aktiv". Gerade aktiv zaehlt zusaetzlich nur, wer auch die genaue Startzeit teilt (gruen = jetzt
    gerade dort). Knoten mit Ort aus: nie gruene Spots ins Netz. Vorher die lokale Karte unveraendert (alle Fahrer).
    60 s gemerkt (/fed/v1/live fragt je Partner, zahlen jede Minute)."""
    import time
    from datetime import datetime, timedelta, timezone
    if _GRUEN_CACHE["wert"] is not None and time.monotonic() - _GRUEN_CACHE["t"] < 60:
        return list(_GRUEN_CACHE["wert"])
    from ..api import devices as D
    from .netzprivat import ort_ids
    ort = ort_ids(db)
    jetzt_ok = ort_ids(db, auch_uhrzeit=True) if ort else set()
    gruen: set[int] = set()
    if jetzt_ok:
        spots = D._spots_mit_ort(db)
        nutzer_spots = set()
        for uid in D._aktive_nutzer(db) & jetzt_ok:
            if not D._zeigt_sich(db.get(models.User, uid)):
                continue
            sid = D._spot_des_nutzers(db, uid, spots)
            if sid is not None:
                nutzer_spots.add(sid)
        if nutzer_spots:
            jetzt = datetime.now(timezone.utc)
            fahrer: dict[int, set[int]] = {}
            for sid, uid in (db.query(models.Session.spot_id, models.Session.user_id)
                             .filter(models.Session.deleted.isnot(True), models.Session.spot_id.in_(nutzer_spots),
                                     models.Session.user_id.in_(ort),
                                     models.Session.started_at >= jetzt - timedelta(days=D.SPOT_FENSTER_TAGE),
                                     models.Session.started_at <= jetzt).distinct().all()):
                fahrer.setdefault(sid, set()).add(uid)
            gruen = {sid for sid in nutzer_spots if sid in spots and len(fahrer.get(sid, ())) >= D.SPOT_MIN_FAHRER}
    out = ([[round(a, 5), round(b, 5)] for a, b in db.query(models.Spot.lat, models.Spot.lon)
            .filter(models.Spot.id.in_(gruen), models.Spot.lat.isnot(None))] if gruen else [])
    _GRUEN_CACHE.update(t=time.monotonic(), wert=out)
    return list(out)


def gruene_partner_spots(db: Session, eintraege_ids_lage: list[tuple[int, float, float]]) -> tuple[list[int], list[list[float]]]:
    """Gerade gruene Spots der Partner: (eigene Spot-IDs naeher als DUBLETTE_M -> gruen, Lage der uebrigen fuer
    Partner-Spots ohne eigene Id auf der Karte)."""
    if not konfig.aktiv():
        return [], []
    from ..spots import abstand_m
    from datetime import datetime, timedelta, timezone
    ids, lagen = [], []
    quellen: list[list] = []
    direkt: set[str] = set()
    for p in db.query(FedPartner).filter_by(aktiv=True):
        if not p.live_gruen_json or not p.live_at:
            continue
        if (datetime.now(timezone.utc) - p.live_at).total_seconds() > 600:
            continue          # Partner seit 10 min nicht erreicht: nichts gruen machen
        direkt.add(p.instanz)
        quellen += json.loads(p.live_gruen_json)
    # Federationsweit (27.11.2026): Knoten, die wir nicht direkt fragen, ueber ihre signierten Netz-Zahlen (zahlen.py)
    from .zahlen import FedNetzZahl
    grenze = datetime.now(timezone.utc) - timedelta(minutes=10)
    for z in db.query(FedNetzZahl).filter(FedNetzZahl.stand >= grenze, FedNetzZahl.instanz != konfig.instanz()):
        if z.instanz in direkt:
            continue
        try:
            quellen += [x for x in (json.loads(z.inhalt).get("gruen") or []) if isinstance(x, list) and len(x) == 2][:500]
        except ValueError:
            continue
    for lat, lon in quellen:
        nah = [sid for sid, a, b in eintraege_ids_lage if abstand_m(float(a), float(b), float(lat), float(lon)) <= DUBLETTE_M]
        if nah:
            ids.extend(nah)
        else:
            lagen.append([float(lat), float(lon)])
    return sorted(set(ids)), lagen


def partner_spot(db: Session, name: str) -> dict | None:
    """Spot-Ansicht fuer einen Partner-Spot ohne eigenen Spot in der Naehe (Karte: spot_id None, Seite per Name):
    Lage und die Beschreibungen der Partner-Fahrer dort (nur lesen)."""
    if not konfig.aktiv() or not name:
        return None
    from sqlalchemy import func
    from ..spots import abstand_m
    from .modelle import FedFremdSpot, FedFremdSpotNotiz as N
    s = (db.query(FedFremdSpot).join(FedPartner, FedPartner.id == FedFremdSpot.partner_id)
         .filter(FedPartner.aktiv.is_(True), func.lower(FedFremdSpot.name) == name.strip().lower())
         .order_by(FedFremdSpot.sessions.desc()).first())
    if s is None:
        return None
    d = DUBLETTE_M / 111000.0
    notizen = [{"id": -n.id, "user_id": None, "name": n.name, "avatar_url": n.avatar_url, "text": n.text, "photos": [],
                "like_count": 0, "liked": False, "my_report": False, "updated_at": n.aktualisiert, "mine": False,
                "fremd": True}
               for n in db.query(N).join(FedPartner, FedPartner.id == N.partner_id)
               .filter(FedPartner.aktiv.is_(True), N.lat.between(s.lat - d, s.lat + d),
                       N.lon.between(s.lon - 3 * d, s.lon + 3 * d)).all()
               if abstand_m(s.lat, s.lon, n.lat, n.lon) <= DUBLETTE_M]
    return {"name": s.name, "zusatz": s.zusatz, "lat": s.lat, "lon": s.lon, "notes": notizen}


# ------------------------------------------------------------------ Heatmap (Stufe 2)
def heatmap_dazu(db: Session, neu_cache: dict, alt_cache: dict, seit, zellen_fn) -> int:
    """Laeufe der Partner-Fahrer, die uns Stufe 2 geben (details_json.lauf_spuren), in den Heatmap-Cache — Schluessel
    "fed:<uuid>", gleiche Form wie lokale Eintraege (fp, zellen, gestartet, starts, sportart). Gibt die Zahl der neu
    gerechneten zurueck."""
    if not konfig.aktiv():
        return 0
    import hashlib
    from datetime import timezone as _tz
    q = (db.query(FedFremdSession).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
         .filter(FedPartner.aktiv.is_(True), FedFremdSession.details_json.isnot(None),
                 FedFremdSession.started_at.isnot(None)))
    from .heatmap_netz import mit_s1
    s1 = mit_s1(db)
    if s1:      # deren Sessions stecken schon in den Stufe-1-Zellen (heatmap_netz)
        q = q.filter(FedFremdSession.partner_id.notin_(list(s1)))
    if seit is not None:
        q = q.filter(FedFremdSession.started_at >= seit)
    neu = 0
    for f in q.all():
        fp = ("fed", hashlib.sha256((f.details_json or "").encode()).hexdigest()[:16])
        k = f"fed:{f.session_uuid}"
        alt = alt_cache.get(k)
        if alt is not None and alt[0] == fp:
            neu_cache[k] = alt
            continue
        try:
            laeufe = json.loads(f.details_json).get("lauf_spuren") or []
        except ValueError:
            laeufe = []
        if not laeufe:
            continue
        g = f.started_at if f.started_at.tzinfo else f.started_at.replace(tzinfo=_tz.utc)
        neu_cache[k] = (fp, zellen_fn([p for lauf in laeufe for p in lauf]), g,
                        zellen_fn([lauf[0] for lauf in laeufe if lauf], eindeutig=False), f.sport or "pumpfoil")
        neu += 1
    return neu


# ------------------------------------------------------------------ Performance (Tagesplatzierungen) und Saison
# Jan 21.11.2026: „performance-board ist super lvl1 feature!" — Partner-Fahrer zaehlen im Feld jedes Tages mit, aus ihren
# Stufe-1-Kennzahlen (von der Heimat gerechnet, hier wird nichts neu ausgewertet). Sie erscheinen nirgends mit Namen: das
# Board zeigt nur die eigenen Plaetze, die anderen sind nur Feldgroesse und Rang. Schluessel "fed:<partner>:<remote_id>",
# damit sie nie mit lokalen user_ids zusammenfallen. Filter wie lokal (`_community` mit accel_only=False): mind. ein Lauf
# oder Modell-Erkennung, Sprints nicht ueber dem Hoechsttempo der Session (`_sprint_plausibel`).
_PERF_FELD = {"sprint_100m": "sprint_100m_mps", "sprint_60s": "sprint_60s_mps", "run_distance": "best_distance_m",
              "foil_time_day": "foiling_time_s", "run_time": "best_duration_s"}


def _perf_sessions(db: Session, sport: str, ab=None, bis=None):
    """(Fahrer-Schluessel, UTC-Tag, Kennzahlen) je Partner-Session der Sportart(-Mischung) ab PERF_AB."""
    if not konfig.aktiv():
        return
    from .. import sportmix
    teile = set(sportmix.teile(sport) or (sport,))
    q = (db.query(FedFremdSession).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
         .filter(FedPartner.aktiv.is_(True), FedFremdSession.started_at >= (ab or community.PERF_AB)))
    if bis is not None:
        q = q.filter(FedFremdSession.started_at < bis)
    for f in q.all():
        if (f.sport or "pumpfoil") not in teile:
            continue
        d = json.loads(f.daten_json)
        if d.get("rangliste") is False:      # nur ausdruecklich an diesen Knoten freigegeben, ohne Ja (21.11.2026)
            continue
        if not netzprofil.zaehlt(d, None):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
            continue
        if not (int(d.get("num_runs") or 0) > 0 or d.get("detection") == "model"):
            continue
        tag = f.started_at.astimezone(community.timezone.utc).date().isoformat()
        yield f"fed:{f.partner_id}:{f.remote_user_id}", tag, d


def performance_dazu(db: Session, sport: str, kat: str, aus: dict) -> None:
    """Partner-Fahrer in {tag: {fahrer: bester Wert}} von `community._perf_tageswerte` (Tagessumme bei foil_time_day)."""
    feld = _PERF_FELD.get(kat)
    if not feld:
        return
    summe = kat in community._PERF_SUMME
    for wer, tag, d in _perf_sessions(db, sport):
        try:
            v = float(d.get(feld) or 0)
        except (TypeError, ValueError):
            continue
        if v <= 0:
            continue
        if kat.startswith("sprint_") and v > float(d.get("best_speed_mps") or 0) * 1.02:
            continue                                   # wie _sprint_plausibel: GPS-Sprung
        tagwerte = aus.setdefault(tag, {})
        tagwerte[wer] = tagwerte.get(wer, 0.0) + v if summe else max(v, tagwerte.get(wer, 0.0))


def performance_tage(db: Session, sport: str, ab: str, bis: str) -> dict:
    """{fahrer: Zahl der Tage mit mind. einem Lauf} im Zeitraum [ab, bis] (Mitmach-Punkt der Saison)."""
    von = community.datetime.fromisoformat(ab).replace(tzinfo=community.timezone.utc)
    bis_dt = community.datetime.fromisoformat(bis).replace(tzinfo=community.timezone.utc) + community.timedelta(days=1)
    tage: dict = {}
    for wer, tag, d in _perf_sessions(db, sport, von, bis_dt):
        if int(d.get("num_runs") or 0) > 0:
            tage.setdefault(wer, set()).add(tag)
    return {wer: len(t) for wer, t in tage.items()}


def performance_vorlaeufig_ab(db: Session) -> str | None:
    """Erster UTC-Tag, der noch vorlaeufig ist, weil ein aktiver direkter Partner nicht ueber dessen Ende hinaus gemeldet
    hat (FedPartner.stand_bis, Endgueltigkeit je Knoten 21.11.2026) — None, wenn alle weiter sind als heute. Partner ohne
    jede Meldung (aeltere Fassung) zaehlen nicht."""
    if not konfig.events_netz_an():          # Netz ruht: ein stiller Partner macht keine Tage vorlaeufig
        return None
    staende = [p.stand_bis for p in db.query(FedPartner).filter(FedPartner.aktiv.is_(True))
               if not getattr(p, "nur_relay", False) and p.stand_bis is not None]
    if not staende:
        return None
    t = min(staende)
    t = t if t.tzinfo else t.replace(tzinfo=community.timezone.utc)
    return t.astimezone(community.timezone.utc).date().isoformat()
