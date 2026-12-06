"""Ersatzzeichnung je Session (03.12.2026).

Jan, 03.12.2026, auf die Frage eines Plattform-Partners nach einem „schematisch gezeichneten Track", wenn ein Fahrer keinen
Track teilt: „ersatzzeichnung oder gps je uebertragener session, und wenn beides drin ist zeigen wir die ersatzzeichnung
umschaltbar an … er muss das auch per rest-api hochladen koennen".

  * Je Session hoechstens ein Bild (Tabelle `fed_session_ersatzbild`), dazu `gps`: ob der GPS-Teil (Spur, Laufspuren,
    Punkte, Lauf-Form) mit ins Netz geht. `gps=false` = nur die Zeichnung, Kennzahlen wie immer.
  * Hochladen per REST (rest.py: PUT/DELETE /sessions/{sid}/ersatzbild) — PNG, JPEG oder WebP. Neu kodiert als WebP
    (laengste Kante 1600 px, Metadaten weg, <= 1 MB, plattform.werbung_web) unter media/fed-ersatz/<sha>.webp. SVG nimmt der
    Knoten bewusst nicht an: ein SVG kann Skripte tragen, und eine Rastergrafik reicht fuer eine Zeichnung.
  * Netz: seit 03.12.2026 traegt schon der Stufe-1-Eintrag `ersatzbild` (Adresse bei der Heimat; Jan: „nur leaderboards,
    aber mit gps-bild, das sollten wir in stufe 1 erlauben"), die Stufe-2-Details weiterhin (aeltere Empfaenger) und bei
    `gps=false` `ohne_gps: true` ohne Spur.
    Der Partner holt das Bild wie Fotos selbst und zeigt eine lokale Kopie (medien.lokal) — der Browser sieht die Heimat nie.
  * Anzeige: Session-Seite (lokal und Partner-Session) — Zeichnung zuerst, mit GPS umschaltbar (/api/fed/ersatzbild).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

ORDNER = "fed-ersatz"
MAX_EINGABE = 5 * 1024 * 1024        # Rohdatei beim Hochladen
KANTE = 1600
_ARTEN = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpeg", b"RIFF": "webp"}


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedSessionErsatzbild(Base):
    __tablename__ = "fed_session_ersatzbild"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    datei: Mapped[str] = mapped_column(String(80))           # Dateiname unter media/fed-ersatz/
    gps: Mapped[bool] = mapped_column(Boolean, default=True)  # GPS-Teil mit ins Netz?
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def tabelle_anlegen(conn) -> None:
    FedSessionErsatzbild.__table__.create(bind=conn, checkfirst=True)


def _art(roh: bytes) -> str | None:
    for kopf, art in _ARTEN.items():
        if roh.startswith(kopf) and (art != "webp" or roh[8:12] == b"WEBP"):
            return art
    return None


def setzen(db: Session, session_id: int, roh: bytes, gps: bool = True) -> dict:
    """Bild speichern (ersetzt ein vorhandenes). ValueError bei unpassender Datei. Committet."""
    from ..config import get_settings
    from .plattform import werbung_web
    if not roh or len(roh) > MAX_EINGABE:
        raise ValueError("Datei fehlt oder ist groesser als 5 MB")
    if _art(roh) is None:
        raise ValueError("nur PNG, JPEG oder WebP (kein SVG)")
    web = werbung_web(roh, KANTE)
    name = hashlib.sha256(web).hexdigest()[:32] + ".webp"
    ziel = get_settings().media_dir / ORDNER / name
    if not ziel.is_file():                  # neu schreiben + tauschen, nie an Ort und Stelle (media ist hardgelinkt)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_suffix(".tmp")
        tmp.write_bytes(web)
        tmp.replace(ziel)
    z = db.get(FedSessionErsatzbild, session_id) or FedSessionErsatzbild(session_id=session_id)
    z.datei, z.gps, z.at = name, bool(gps), _jetzt()
    db.add(z)
    _session_geaendert(db, session_id)
    db.commit()
    return {"ersatzbild": f"/media/{ORDNER}/{name}", "gps": z.gps}


def entfernen(db: Session, session_id: int) -> bool:
    z = db.get(FedSessionErsatzbild, session_id)
    if z is None:
        return False
    db.delete(z)
    _session_geaendert(db, session_id)
    db.commit()
    return True


def _session_geaendert(db: Session, session_id: int) -> None:
    """Session als geaendert markieren, damit der naechste Abgleich die Details neu ausgibt (und Clients neu laden).
    Die Datei selbst bleibt liegen, bis der Speicher-Zeitgeber unbenutzte Dateien entfernt."""
    from .. import models
    s = db.get(models.Session, session_id)
    if s is not None:
        s.updated_at = _jetzt()


def je_session(db: Session, session_ids) -> dict[int, dict]:
    """{session_id: {"url": "/media/fed-ersatz/…", "gps": bool}}."""
    ids = sorted({int(i) for i in session_ids})
    if not ids:
        return {}
    return {z.session_id: {"url": f"/media/{ORDNER}/{z.datei}", "gps": bool(z.gps)}
            for z in db.query(FedSessionErsatzbild).filter(FedSessionErsatzbild.session_id.in_(ids))}


def ohne_spur(d: dict) -> dict:
    """GPS-Teil der Stufe-2-Details entfernen (gps=false, mit oder ohne Zeichnung)."""
    return {**d, "spur": None, "lauf_spuren": [], "lauf_tempo": [], "vorschau": None, "ohne_gps": True}


def fuer_details(d: dict, eintrag: dict | None) -> dict:
    """Stufe-2-Details um die Zeichnung ergaenzen; bei gps=false den GPS-Teil entfernen."""
    if not eintrag:
        return d
    from .stufe1 import _abs
    d = {**d, "ersatzbild": _abs(eintrag["url"])}
    if not eintrag.get("gps", True):
        d.update(spur=None, lauf_spuren=[], lauf_tempo=[], vorschau=None, ohne_gps=True)
    return d
