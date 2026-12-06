"""Relay-Stufe 1 „Zahlen" (Jan 12.11.2026).

„welcher node muesste noch auf 'relay' umgestellt werden damit alle die gleichen zahlen fuer currently pumping etc.
anzeigen?" / „vielleicht brauchen wir auch 2 relay-stufen, die erste fuer die ganz groben zahlen lvl1 und eine zweite
fuer auch lvl 2". Hier die erste: jeder Knoten signiert seine EIGENEN Summen (Foiler, Sessions, Pumps, gerade am
Pumpen, Lage seiner Spots auf ~100 m) und gibt sie samt den Summen, die er von anderen kennt, an seine Partner weiter.
Keine Personen, keine Sessions — nur Zahlen, und seit 01.12.2026 nur ueber Fahrer mit Einwilligung (netz_ids). Jeder Empfaenger prueft die Signatur des URSPRUNGS (Schluessel selbst
geholt, events.gastgeber_schluessel) und behaelt je Ursprung nur den neuesten Stand. Der Banner zaehlt dann jeden
Knoten genau einmal mit seinen eigenen Angaben -> ueberall dieselben Netz-Zahlen.

Schalter (Admin): `fed_relay_zahlen` (Vorgabe an) — aus: wir geben nur unsere eigenen Summen heraus.
Aufbewahrung: Summen gelten 24 h (ein ausgefallener Knoten verschwindet nicht sofort aus dem Banner), „gerade am
Pumpen" nur 5 Minuten.
"""
from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base
from . import konfig

SCHALTER = "fed_relay_zahlen"
GUELTIG = timedelta(hours=24)
LIVE_GUELTIG = timedelta(minutes=5)


class FedNetzZahl(Base):
    """Signierte Summen eines Knotens (eigener oder fremder), je Instanz der neueste Stand."""
    __tablename__ = "fed_netz_zahl"
    instanz: Mapped[str] = mapped_column(String(253), primary_key=True)
    inhalt: Mapped[str] = mapped_column(Text)
    sig: Mapped[str] = mapped_column(String(120))
    stand: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def relay_an(db: Session) -> bool:
    from .auftritt import _lesen
    return bool(_lesen(db, SCHALTER, True))


def relay_setzen(db: Session, an: bool, admin_id: int) -> bool:
    from .auftritt import InstEinstellung, _jetzt
    e = db.get(InstEinstellung, SCHALTER) or InstEinstellung(schluessel=SCHALTER, wert_json="true")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(bool(an)), admin_id, _jetzt()
    db.add(e)
    db.commit()
    return bool(an)


# ------------------------------------------------------------------ eigene Summen
_EIGEN: dict = {"t": 0.0, "paket": None}
_LOKAL: dict = {"t": 0.0, "summen": None}


def netz_ids(db: Session) -> set[int]:
    """Eigene Fahrer, die in Zahlen NACH AUSSEN zaehlen: mit Ja (fed_global True), nie unter 16, keine Gast-/Schatten-
    Konten anderer Instanzen (die zaehlt ihre Heimat). 01.12.2026 (Jan, Grundsatz drei Wahlen: „ohne Einwilligung geht
    nichts von einem Fahrer raus") — auch nicht als Beitrag zu einer Summe. Vorher zaehlten alle eigenen Konten."""
    from .. import models
    from .jugend import raus_ids
    from .modelle import FedFremdNutzer
    aus = raus_ids(db) | {u for (u,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    return {u for (u,) in db.query(models.User.id)} - aus


def _eigene_summen(db: Session, netz: bool = True) -> dict:
    """Eigene Summen. `netz=True` (signiertes Paket fuer andere Knoten, 01.12.2026): nur Fahrer aus netz_ids — Foiler,
    Sessions, Pumps und „gerade am Pumpen". `netz=False`: alle eigenen Fahrer voll, nur fuer den EIGENEN Banner
    (netz_summe) — der Knoten selbst darf seine Fahrer zaehlen; nur der Anteil, den andere bekommen, wird kleiner."""
    from sqlalchemy import func, or_
    from .. import models
    from .. import pumpgleit_anzeige as PA
    from ..api import community
    from ..api.devices import _aktive_nutzer
    from .bestenlisten import eigene_foiler, eigene_gruene_spots
    S = models.Session
    q = community._community(
        db.query(func.count(func.distinct(S.id)), func.coalesce(func.sum(PA.col_pump_count()), 0)),
        viewer_id=None, accel_only=False, sport="all",
    ).filter(or_(S.sport_class.is_(None), S.sport_class.in_(community.PUMP_SPORTARTEN)))
    aktiv = _aktive_nutzer(db)
    if netz:
        ids = netz_ids(db)
        q = q.filter(S.user_id.in_(ids or {-1}))
        foiler, jetzt_n = len(ids), len(aktiv & ids)
    else:
        foiler, jetzt_n = int(eigene_foiler(db)), len(aktiv)
    row = q.first()
    # 01.12.2026 (Review B3): Spot-Lagen fuers Netz aus stufe1.spots_stand — nur Fahrer mit Ja, nie unter 16, Netz-„Ort"
    # bei Fahrer UND Knoten an, Sportarten-Filter; Knoten mit Ort aus -> keine. Vorher die ganze lokale Spot-Karte.
    from .stufe1 import spots_stand
    spots = sorted({(round(float(e["lat"]), 3), round(float(e["lon"]), 3)) for e in spots_stand(db).values()})
    return {"instanz": konfig.instanz(), "stand": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "foiler": int(foiler), "sessions": int(row[0] or 0), "pumps": int(row[1] or 0),
            "pumpen_jetzt": int(jetzt_n), "spots": [list(x) for x in spots],
            # gerade gruene Spots (27.11.2026, federationsweit statt nur ueber /fed/v1/live an direkte Partner)
            "gruen": [[round(float(a), 4), round(float(b), 4)] for a, b in eigene_gruene_spots(db)[:500]]}


def _lokale_summen(db: Session) -> dict:
    """Alle eigenen Fahrer voll (eigener Banner), hoechstens einmal je Minute neu gerechnet."""
    if _LOKAL["summen"] is None or time.time() - _LOKAL["t"] > 60:
        _LOKAL["summen"] = _eigene_summen(db, netz=False)
        _LOKAL["t"] = time.time()
    return _LOKAL["summen"]


def eigenes_paket(db: Session) -> dict:
    """Eigene Summen (nur netz_ids), signiert — hoechstens einmal je Minute neu gerechnet."""
    if _EIGEN["paket"] is None or time.time() - _EIGEN["t"] > 60:
        from .kanon import text
        inhalt = text(_eigene_summen(db))
        _EIGEN["paket"] = {"inhalt": inhalt, "sig": base64.b64encode(konfig.privat().sign(inhalt.encode())).decode()}
        _EIGEN["t"] = time.time()
    return _EIGEN["paket"]


# ------------------------------------------------------------------ ausgeben / holen
def _gesperrt(instanz: str, blockiert: set[str] | None = None) -> bool:
    from . import serverliste            # Baustein 7: Summen gesperrter Knoten zaehlen nicht und werden nicht weitergereicht
    return serverliste.gesperrt(instanz) or (blockiert is not None and instanz in blockiert)


def _blockiert(db: Session) -> set[str]:
    """Lokal blockierte Knoten („Daten von diesem Knoten blockieren" = aktiv False; ein wartender Zwilling ist nicht
    blockiert, nur noch nicht bestaetigt). 01.12.2026 (Review A16 / S5R-L3): vorher zaehlte nur die Sperrliste der
    Serverliste — ein blockierter Knoten stand ueber das Relay weiter in Banner und Netz-Summen und wurde weitergereicht."""
    from .modelle import FedPartner
    return {i for (i,) in db.query(FedPartner.instanz).filter(FedPartner.aktiv.is_(False),
                                                               FedPartner.zwilling_wartet_seit.is_(None))}


def ausgabe(db: Session) -> dict:
    """/fed/v1/zahlen: unsere Summen + (Relay an) die gueltigen, die wir von anderen kennen — unveraendert signiert."""
    out = [eigenes_paket(db)]
    if relay_an(db):
        grenze = datetime.now(timezone.utc) - GUELTIG
        bl = _blockiert(db)
        out += [{"inhalt": z.inhalt, "sig": z.sig} for z in db.query(FedNetzZahl)
                .filter(FedNetzZahl.stand >= grenze, FedNetzZahl.instanz != konfig.instanz()) if not _gesperrt(z.instanz, bl)]
    return {"zahlen": out}


def einspielen(db: Session, pakete: list[dict]) -> int:
    from .events import gastgeber_schluessel
    ich, n = konfig.instanz(), 0
    bl = _blockiert(db)
    for pk in pakete[:2000]:
        try:
            d = json.loads(pk["inhalt"])
            inst = str(d["instanz"]).lower()
            stand = datetime.fromisoformat(d["stand"])
        except (KeyError, ValueError, TypeError):
            continue
        if inst == ich or _gesperrt(inst, bl) or stand > datetime.now(timezone.utc) + timedelta(minutes=5):
            continue
        alt = db.get(FedNetzZahl, inst)
        if alt is not None and alt.stand >= stand:
            continue
        k = gastgeber_schluessel(db, inst)
        try:
            konfig.lade_oeffentlich(k).verify(base64.b64decode(pk["sig"]), pk["inhalt"].encode())
        except Exception:  # noqa: BLE001 — falsch signiert oder Schluessel nicht zu holen: verwerfen
            continue
        from .kanon import pruef_marke
        if not pruef_marke(pk["inhalt"]):
            continue
        if alt is None:
            alt = FedNetzZahl(instanz=inst)
            db.add(alt)
        alt.inhalt, alt.sig, alt.stand, alt.at = pk["inhalt"], pk["sig"], stand, datetime.now(timezone.utc)
        n += 1
    db.commit()
    return n


# ------------------------------------------------------------------ Netz-Summe (Banner)
def netz_summe(db: Session) -> dict | None:
    """Summen ueber alle bekannten Knoten (eigene + gueltige fremde, je Knoten einmal). None, wenn wir noch keine
    fremden Summen haben (dann rechnet der Banner wie bisher aus den direkten Partnern)."""
    from ..spots import abstand_m
    from .bestenlisten import DUBLETTE_M
    jetzt = datetime.now(timezone.utc)
    _bl = _blockiert(db)
    fremd = [json.loads(z.inhalt) for z in db.query(FedNetzZahl).filter(FedNetzZahl.stand >= jetzt - GUELTIG,
                                                                         FedNetzZahl.instanz != konfig.instanz())
             if not _gesperrt(z.instanz, _bl)]
    if not fremd:
        return None
    # Eigene Zahlen hier lokal VOLL (01.12.2026): das signierte Paket zaehlt nur Fahrer mit Ja (netz_ids) und traegt nur
    # die netztauglichen Spots (spots_stand, B3); der eigene Banner darf alle eigenen Fahrer und die ganze Spot-Karte kennen.
    alle = [dict(_lokale_summen(db))] + fremd
    from ..api import community
    alle[0] = {**alle[0], "spots": sorted({(round(float(e["lat"]), 3), round(float(e["lon"]), 3))
                                           for e in community._spot_eintraege(db, None, False, "all")
                                           if e.get("lat") is not None})}
    # Spots: Punkte ALLER Knoten in fester Reihenfolge zusammenfuehren -> auf jedem Knoten dieselbe Zahl
    punkte = sorted({(float(a), float(b)) for d in alle for a, b in d.get("spots") or []})
    mitten: list[tuple[float, float]] = []
    for la, lo in punkte:
        if not any(abstand_m(la, lo, m[0], m[1]) <= DUBLETTE_M for m in mitten):
            mitten.append((la, lo))
    live = sum(int(d.get("pumpen_jetzt") or 0) for d in alle
               if jetzt - datetime.fromisoformat(d["stand"]) <= LIVE_GUELTIG)
    return {"foilers": sum(int(d.get("foiler") or 0) for d in alle), "sessions": sum(int(d.get("sessions") or 0) for d in alle),
            "pumps": sum(int(d.get("pumps") or 0) for d in alle), "spots": len(mitten), "pumping_now": live,
            "knoten": len(alle)}


def live_fremd(db: Session) -> int | None:
    """„gerade am Pumpen" der anderen Knoten aus ihren Summen (nur frische); None ohne fremde Summen."""
    jetzt = datetime.now(timezone.utc)
    _bl = _blockiert(db)
    zeilen = [z for z in db.query(FedNetzZahl).filter(FedNetzZahl.instanz != konfig.instanz(), FedNetzZahl.stand >= jetzt - GUELTIG)
              if not _gesperrt(z.instanz, _bl)]
    if not zeilen:
        return None
    return sum(int(json.loads(z.inhalt).get("pumpen_jetzt") or 0) for z in zeilen if jetzt - z.stand <= LIVE_GUELTIG)


_ZULETZT: dict[int, float] = {}


def holen(db: Session, p) -> int:
    """Summen bei einem Partner holen (hoechstens alle 2 Minuten je Partner)."""
    from . import signatur
    if time.time() - _ZULETZT.get(p.id, 0) < 120:
        return 0
    _ZULETZT[p.id] = time.time()
    try:
        r = signatur.anfrage(p, "GET", "/fed/v1/zahlen", timeout=30)
        if r.status_code != 200:
            return 0
        return einspielen(db, r.json().get("zahlen") or [])
    except Exception:  # noqa: BLE001
        db.rollback()
        return 0
