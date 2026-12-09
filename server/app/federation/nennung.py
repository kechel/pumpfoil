"""Herkunft und Geraet je Session in Stufe 1 (03.12.2026).

Jan, 03.12.2026, auf die Frage eines Plattform-Partners nach einem Geraetefeld („Tracked mit <App> on Garmin
fēnix 9"): „oder wir erweitern stufe 1 um ein freitextfeld fuer solche infos die laut plattform halt mit angezeigt werden
muessen in den details" — gebaut als ZWEI feste Felder statt Freitext, damit im ganzen Netz kein beliebiger Text steht:

  * `quelle` — App/Plattform, die aufgenommen hat (z. B. „FoilApp"); nur per REST gesetzt.
  * `geraet` — Geraet (z. B. „Garmin fēnix 9"); per REST gesetzt, sonst wie das Uhr-Abzeichen der Session-Seite
    (gekoppelte Uhr bzw. Import-Geraet — Garmin Connect verlangt „Garmin [Geraet]" an jeder Anzeige, auch im Netz).

Je hoechstens 40 Zeichen, ohne Links/Adressen, ohne Steuerzeichen. Der Empfaenger setzt daraus selbst einen festen Satz
(„Aufgenommen mit X auf Y" / „Tracked with X on Y") — nur in den Session-Details, nie in Listen.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

MAX = 40
_LINK = re.compile(r"(://|www\.|@|\b[\w-]+\.(?:[a-z]{2,24})\b)", re.IGNORECASE)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedSessionNennung(Base):
    __tablename__ = "fed_session_nennung"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quelle: Mapped[str | None] = mapped_column(String(MAX), nullable=True)
    geraet: Mapped[str | None] = mapped_column(String(MAX), nullable=True)
    # gps=false (03.12.2026): Plattform teilt von dieser Session nichts von der Spur — auch ohne Zeichnung, schon beim Upload
    gps: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def tabelle_anlegen(conn) -> None:
    FedSessionNennung.__table__.create(bind=conn, checkfirst=True)


def pruefen(wert, feld: str) -> str | None:
    """Text fuer `quelle`/`geraet` bereinigen: None/"" -> None; ValueError bei zu lang, Link oder Steuerzeichen."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError(f"{feld}: Text erwartet")
    t = " ".join(unicodedata.normalize("NFC", wert).split())
    if not t:
        return None
    if len(t) > MAX:
        raise ValueError(f"{feld}: hoechstens {MAX} Zeichen")
    if any(unicodedata.category(c).startswith("C") for c in t):
        raise ValueError(f"{feld}: keine Steuerzeichen")
    if _LINK.search(t):
        raise ValueError(f"{feld}: keine Links oder Adressen")
    return t


def anzeigen(wert) -> str | None:
    """Empfaenger: was ein Partner schickt, nur zeigen, wenn es die Regeln erfuellt (aeltere/fremde Knoten)."""
    try:
        return pruefen(wert, "") if isinstance(wert, str) else None
    except ValueError:
        return None


_FEHLT = object()


def setzen(db: Session, session_id: int, quelle=_FEHLT, geraet=_FEHLT, gps=_FEHLT) -> dict:
    """Nur genannte Felder aendern (None/"" leert). ValueError bei unpassendem Text. Committet nicht."""
    neu = {}
    if quelle is not _FEHLT:
        neu["quelle"] = pruefen(quelle, "quelle")
    if geraet is not _FEHLT:
        neu["geraet"] = pruefen(geraet, "geraet")
    if gps is not _FEHLT:
        neu["gps"] = None if gps is None else bool(gps)
    z = db.get(FedSessionNennung, session_id)
    if not neu:
        return {"quelle": z.quelle if z else None, "geraet": z.geraet if z else None, "gps": z.gps if z else None}
    if z is None:
        z = FedSessionNennung(session_id=session_id)
        db.add(z)
    for k, v in neu.items():
        setattr(z, k, v)
    z.at = _jetzt()
    if z.quelle is None and z.geraet is None and z.gps is None:
        db.delete(z)
    from .. import models
    s = db.get(models.Session, session_id)
    if s is not None:
        s.updated_at = _jetzt()        # naechster Abgleich gibt den Eintrag neu aus
    return {"quelle": z.quelle, "geraet": z.geraet, "gps": z.gps}


def je_session(db: Session, session_ids) -> dict[int, dict]:
    ids = sorted({int(i) for i in session_ids})
    if not ids:
        return {}
    return {z.session_id: {"quelle": z.quelle, "geraet": z.geraet, "gps": z.gps}
            for z in db.query(FedSessionNennung).filter(FedSessionNennung.session_id.in_(ids))}


def geraete_abzeichen(db: Session, sessions) -> dict[int, str]:
    """{session_id: Geraet} wie das Uhr-Abzeichen der Session-Seite (api/sessions.py get_session), gebuendelt."""
    from .. import models
    from ..api.sessions import _geraet_name, import_geraet, mit_garmin_marke
    dev_ids = {s.device_id for s in sessions if getattr(s, "device_id", None)}
    devs = {}
    if dev_ids:
        for d in db.query(models.DeviceToken).filter(models.DeviceToken.id.in_(dev_ids)):
            lbl = _geraet_name(d.label, d.platform, d.part_number)
            # „Garmin [Modell]" (Garmin API Brand Guidelines, 09.12.2026) — auch im Netz
            devs[d.id] = mit_garmin_marke(lbl.split("/")[0].strip(), d.platform) if lbl else None
    out: dict[int, str] = {}
    for s in sessions:
        g = devs.get(s.device_id) if getattr(s, "device_id", None) else import_geraet(s.session_uuid, s.device_model)
        g = anzeigen((g or "")[:MAX].strip() or None)
        if g:
            out[s.id] = g
    return out
