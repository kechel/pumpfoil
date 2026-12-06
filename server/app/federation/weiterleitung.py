"""Aufnahmen an die Heimat weiterleiten — Knoten als Verteiler fuer Uhren und Kontoverknuepfungen (Jan 20.11.2026).

Jan: „das die uhren daten an andere betreiber schicken koennten ist ein valider punkt, wir bauen es aber erstmal so das
das moeglich ist, vermutlich geht das problemlos ueber eine entsprechende anpassung in meiner datenschutzerklaerung, die
kann auch gerne individuell je betreiber dann ausfallen bzw. abschnitte enthalten".

Warum: die Uhren-Apps laden nur zu EINEM Server (pumpfoil.org), und Kontoverknuepfungen (Garmin Connect, Suunto, Polar,
COROS) braucht jeder Betreiber sonst selbst beim Hersteller. Ein Knoten mit diesen Zugaengen (der VERTEILER) nimmt die
Aufnahmen eines Fahrers an, dessen Heimat ein anderer Knoten ist, und liefert sie dort ab.

  * Fahrer: meldet sich beim Verteiler ueber seine Heimat an (Gast-Konto, anmeldung.py), stimmt „Aufnahmen an meine
    Heimat weiterleiten" zu (settings `fed_weiterleitung`, Register `weiterleitung`) und koppelt dort Uhr/Konten wie
    jeder Nutzer (die Gast-Sperre faellt fuer ihn weg).
  * Verteiler (Betreiber-Schalter `fed_verteiler`, Vorgabe AUS): nimmt an und wertet aus wie immer; jede fertige Session
    eines solchen Gasts geht im Abgleich-Takt als Paket (Zeile, Rohdaten, Fotos — wie der Stufe-3-Umzug) signiert an
    `<heimat>/fed/v1/weiterleitung`; nach der Annahme loescht der Verteiler seine Kopie (die Daten gehoeren der Heimat).
  * Heimat (Betreiber-Schalter `fed_weiterleitung_annehmen`, Vorgabe AN): nimmt nur von aktiven Partnern, nur fuer
    eigene, nicht geloeschte Konten mit Ja (jugend.raus_ids: kein Ja oder unter 16 -> nie); legt die Session an wie beim Umzug (stufe3.importieren)
    und wertet selbst aus. Ein Fahrer ohne Zustimmung beim Verteiler wird nie weitergeleitet.
Datenschutz: der Verteiler verarbeitet im Auftrag der Heimat (Durchleitung); Hinweis gehoert in BEIDE
Datenschutzerklaerungen (Vorlage: datenschutz.py, Abschnitte „Weiterleitung").

STILLGELEGT (Jan 20.11.2026): „das lassen wir erstmal weg, die ersten beiden kandidaten haben ja eigene apps". Code bleibt,
beide Schalter Vorgabe AUS, keine Karte in der Einrichtung. Wieder aufnehmen: Karte in FedEinrichtung.tsx einhaengen
(Komponente `Weiterleitung` steht noch dort) und ggf. auf den schlankeren Weg ohne Gast-Konto umbauen (Heimat beauftragt
den Verteiler signiert, wie die Uhren-Kopplung).
"""
from __future__ import annotations

import json
import logging
import shutil

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base

log = logging.getLogger(__name__)
SCHALTER_VERTEILER = "fed_verteiler"
SCHALTER_ANNEHMEN = "fed_weiterleitung_annehmen"
ZUSTIMMUNG = "fed_weiterleitung"
MAX_JE_TAKT = 20


class FedWeiterleitungAbgelehnt(Base):
    """Verteiler: Sessions, die die Heimat abgelehnt hat (Schalter aus, Konto weg, Widerspruch) — bleiben hier liegen und
    werden nicht in jedem Takt neu versucht. Neu versuchen: Zeile loeschen (z. B. nach neuer Zustimmung)."""
    __tablename__ = "fed_weiterleitung_abgelehnt"
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True)
    grund: Mapped[str] = mapped_column(String(300))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def _schalter(db: Session, k: str, standard: bool) -> bool:
    from .auftritt import _lesen
    return bool(_lesen(db, k, standard))


def verteiler_an(db: Session) -> bool:
    return _schalter(db, SCHALTER_VERTEILER, False)


def annehmen_an(db: Session) -> bool:
    return _schalter(db, SCHALTER_ANNEHMEN, False)      # Vorgabe AUS seit dem Stilllegen (20.11.2026)


def schalter_setzen(db: Session, k: str, an: bool, admin_id: int) -> bool:
    from .auftritt import InstEinstellung, _jetzt
    e = db.get(InstEinstellung, k) or InstEinstellung(schluessel=k, wert_json="null")
    e.wert_json, e.geaendert_at = json.dumps(bool(an)), _jetzt()
    if hasattr(e, "geaendert_von"):
        e.geaendert_von = admin_id
    db.add(e)
    db.commit()
    return bool(an)


def zustimmung(u) -> bool:
    try:
        return json.loads(u.settings_json or "{}").get(ZUSTIMMUNG) is True
    except (ValueError, AttributeError):
        return False


def zustimmung_setzen(db: Session, u, an: bool) -> dict:
    from .register import eintragen
    s = json.loads(u.settings_json or "{}")
    s[ZUSTIMMUNG] = bool(an)
    u.settings_json = json.dumps(s)
    eintragen(db, u.id, "weiterleitung", "erteilt" if an else "widerrufen")
    if an:                                       # neue Zustimmung: Abgelehntes darf neu versucht werden
        ids = [i for (i,) in db.query(models.Session.id).filter_by(user_id=u.id)]
        if ids:
            db.query(FedWeiterleitungAbgelehnt).filter(FedWeiterleitungAbgelehnt.session_id.in_(ids)).delete(
                synchronize_session=False)
    db.commit()
    return {"weiterleitung": bool(an)}


def gast_darf_aufnehmen(db: Session, uid: int) -> bool:
    """Fuer die Gast-Sperre: darf dieser Gast hier Uhren koppeln und hochladen? Nur bei Verteiler + Zustimmung."""
    if not verteiler_an(db):
        return False
    u = db.get(models.User, uid)
    return u is not None and zustimmung(u)


# ------------------------------------------------------------------ Verteiler: abliefern
def _kandidaten(db: Session) -> list[tuple[models.Session, object, str]]:
    """(Session, Heimat-Partner, Heimat-Nutzer-ID) — fertige Sessions von Gaesten mit Zustimmung."""
    from .modelle import FedFremdNutzer, FedPartner
    out = []
    zeilen = (db.query(models.Session, FedFremdNutzer, FedPartner, models.User)
              .join(FedFremdNutzer, FedFremdNutzer.user_id == models.Session.user_id)
              .join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id)
              .join(models.User, models.User.id == models.Session.user_id)
              .outerjoin(FedWeiterleitungAbgelehnt, FedWeiterleitungAbgelehnt.session_id == models.Session.id)
              .filter(FedWeiterleitungAbgelehnt.session_id.is_(None),
                      models.Session.deleted.isnot(True), models.Session.status.in_(("analyzed", "failed")),
                      models.Session.ended_at.isnot(None), FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True))
              .order_by(models.Session.id).limit(MAX_JE_TAKT * 3).all())
    for s, n, p, u in zeilen:
        if zustimmung(u):
            out.append((s, p, n.remote_id))
        if len(out) >= MAX_JE_TAKT:
            break
    return out


def paket(db: Session, s: models.Session) -> dict:
    """Wie der Stufe-3-Block (Zeile, Rohdaten-Dateien, Fotos, Ausruestung) — die Heimat spielt ihn wie einen Umzug ein."""
    from . import konfig
    from .stufe3 import _ausruestung
    from .stufe4 import _session_block
    blk = _session_block(db, s)
    blk.update({"art": "session", "heimat": konfig.instanz(), "ausruestung": _ausruestung(db, s)})
    return blk


def _lokal_weg(db: Session, s: models.Session) -> None:
    from .. import loeschung, storage
    uuid = s.session_uuid
    loeschung.session_verweise_weg(db, s.id)
    db.delete(s)
    db.commit()
    shutil.rmtree(storage.session_dir(uuid), ignore_errors=True)


def abliefern(db: Session) -> int:
    """Im Abgleich-Takt: fertige Sessions der Gaeste mit Zustimmung an ihre Heimat. Gibt die Zahl der abgelieferten zurueck."""
    from . import konfig, signatur
    if not konfig.aktiv() or not verteiler_an(db):
        return 0
    n = 0
    for s, p, remote in _kandidaten(db):
        body = json.dumps({"nutzer": remote, "verteiler": konfig.instanz(), "block": paket(db, s)}, default=str).encode()
        try:
            r = signatur.anfrage(p, "POST", "/fed/v1/weiterleitung", body, timeout=180)
        except Exception as exc:  # noqa: BLE001 — Heimat nicht erreichbar: naechster Takt
            log.warning("Weiterleitung %s an %s: %s", s.session_uuid, p.instanz, exc)
            continue
        if r.status_code == 200:
            log.info("Weiterleitung: Session %s an %s abgeliefert (%s)", s.session_uuid, p.instanz, r.json())
            _lokal_weg(db, s)
            n += 1
        elif r.status_code in (403, 404, 409):
            # Heimat lehnt ab (Schalter aus, Konto weg, Widerspruch): NICHT loeschen — der Fahrer sieht die Session hier
            # weiter und kann sie herunterladen; im Log steht warum. Erneuter Versuch erst nach Aenderung (Status-Marke).
            log.warning("Weiterleitung %s: %s lehnt ab (%s %s)", s.session_uuid, p.instanz, r.status_code, r.text[:200])
            db.add(FedWeiterleitungAbgelehnt(session_id=s.id, grund=f"{r.status_code} {r.text[:280]}"))
            db.commit()
        else:
            log.warning("Weiterleitung %s an %s: HTTP %s", s.session_uuid, p.instanz, r.status_code)
    return n


# ------------------------------------------------------------------ Heimat: annehmen
def annehmen(db: Session, p, j: dict) -> dict:
    from .jugend import raus_ids
    from .stufe3 import importieren
    if not annehmen_an(db):
        raise HTTPException(403, "Dieser Knoten nimmt keine weitergeleiteten Aufnahmen an")
    if getattr(p, "nur_relay", False) or not p.aktiv:
        raise HTTPException(403, "nur von direkten, aktiven Partnern")
    try:
        uid = int(j.get("nutzer"))
    except (TypeError, ValueError):
        raise HTTPException(400, "nutzer")
    u = db.get(models.User, uid)
    if u is None or getattr(u, "deleted_at", None) is not None or getattr(u, "blocked", False):
        raise HTTPException(404, "Konto unbekannt")
    if uid in raus_ids(db):
        raise HTTPException(409, "Widerspruch bzw. Jugendschutz: nichts von anderen Knoten")
    blk = j.get("block") or {}
    if blk.get("art") != "session" or blk.get("heimat") != p.instanz:
        raise HTTPException(400, "Paket")
    erg = importieren(db, u, blk)
    log.info("Weiterleitung von %s fuer Nutzer %s: %s", p.instanz, uid, {k: v for k, v in erg.items() if k != "art"})
    return {"ok": True, **erg}
