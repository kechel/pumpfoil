"""Ereignisse fuer REST-Anbieter: Log mit Cursor + optionaler Webhook-Anstoss (Jan 19.11.2026: „wollen wir auch
callbacks …?" — „ja perfekt, so umsetzen").

Wahrheit ist das LOG (`GET /api/fed/rest/v1/ereignisse?since=<id>`): fortlaufende IDs, der Anbieter holt ab seinem
Stand — robust, ohne oeffentlichen Server beim Anbieter, nichts geht verloren. Der Webhook ist nur ein ANSTOSS
(`{"bis": <hoechste id>, "arten": [...]}`, HMAC-signiert): „es gibt Neues, hol ab". Ein verlorener Anstoss schadet nicht.

Arten:
  upload.fertig / upload.fehler  — nur fuer den Anbieter, der hochgeladen hat (upload_id, fremd_id, session_id)
  rueckruf.session               — eine Session eines Partner-Fahrers ist weg (geloescht, Widerspruch, Rueckzug)
  rueckruf.details               — Stufe-2-Details einer Partner-Session sind zurueckgezogen
  rueckruf.fahrer                — ein Partner-Fahrer ist weg (Kontoloeschung/Rueckzug), mit seinen Sessions
  aenderung.session              — der Stufe-1-Eintrag einer Partner-Session hat sich geaendert (01.12.2026): neu abholen
  nachricht                      — DM/Kommentar/Antwort an einen REST-Fahrer dieses Anbieters (rest_nachrichten.py, 02.12.2026)
  fahrer_umgewandelt             — ein REST-Fahrer dieses Anbieters hat ein eigenes Konto (rest_konto.py, 02.12.2026)
Rueckrufe und Aenderungen gehen an ALLE Anbieter des Knotens (anbieter_id NULL): wer etwas davon anzeigt, muss es entfernen.
Auf Knoten ohne REST-Anbieter wird nichts gespeichert. Aufbewahrung 30 Tage.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import os
import socket
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

log = logging.getLogger(__name__)
HALTEN = timedelta(days=30)
_ANBIETER_DA = [0.0, False]       # (geprueft_um, gibt_es) — billig je Prozess, 60 s gemerkt


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedRestEreignis(Base):
    __tablename__ = "fed_rest_ereignis"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    anbieter_id: Mapped[int | None] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"),
                                                    nullable=True, index=True)       # NULL = an alle Anbieter
    art: Mapped[str] = mapped_column(String(40))
    daten_json: Mapped[str] = mapped_column(Text, default="{}")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt, index=True)


class FedRestWebhook(Base):
    __tablename__ = "fed_rest_webhook"
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), primary_key=True)
    url: Mapped[str] = mapped_column(String(500))
    geheim: Mapped[str] = mapped_column(String(80))            # HMAC-Schluessel (nur beim Anlegen im Klartext an den Anbieter)
    gesendet_bis: Mapped[int] = mapped_column(BigInteger, default=0)
    fehler: Mapped[int] = mapped_column(Integer, default=0)     # aufeinanderfolgende Fehlschlaege
    letzter_versuch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    letzter_status: Mapped[str | None] = mapped_column(String(120), nullable=True)


def _anbieter_da(db: Session) -> bool:
    if time.monotonic() - _ANBIETER_DA[0] < 60:
        return _ANBIETER_DA[1]
    from .rest import FedRestAnbieter
    try:
        da = db.query(FedRestAnbieter.id).first() is not None
    except Exception:  # noqa: BLE001 — Tabelle fehlt (alter Stand): keine Ereignisse
        db.rollback()
        da = False
    _ANBIETER_DA[0], _ANBIETER_DA[1] = time.monotonic(), da
    return da


def melden(db: Session, art: str, daten: dict, anbieter_id: int | None = None) -> None:
    """Ereignis ins Log (Aufrufer committet). Ohne REST-Anbieter auf dem Knoten: nichts."""
    if not _anbieter_da(db):
        return
    db.add(FedRestEreignis(anbieter_id=anbieter_id, art=art, daten_json=json.dumps(daten, default=str)[:20000]))


def liste(db: Session, anbieter_id: int, since: int, limit: int) -> dict:
    from sqlalchemy import or_
    limit = max(1, min(int(limit or 100), 500))
    q = (db.query(FedRestEreignis).filter(FedRestEreignis.id > since,
                                          or_(FedRestEreignis.anbieter_id.is_(None), FedRestEreignis.anbieter_id == anbieter_id))
         .order_by(FedRestEreignis.id).limit(limit + 1).all())
    mehr = len(q) > limit
    q = q[:limit]
    bis = q[-1].id if q else since
    if not q:      # Cursor nach vorn, auch wenn nur Ereignisse anderer Anbieter dazwischen liegen
        hoechste = db.query(FedRestEreignis.id).order_by(FedRestEreignis.id.desc()).limit(1).scalar()
        bis = max(since, hoechste or since)
    return {"bis": bis, "mehr": mehr,
            "ereignisse": [{"id": e.id, "art": e.art, "at": e.at.isoformat(), **json.loads(e.daten_json or "{}")} for e in q]}


def aufraeumen(db: Session) -> None:
    db.query(FedRestEreignis).filter(FedRestEreignis.at < _jetzt() - HALTEN).delete(synchronize_session=False)


# ------------------------------------------------------------------------------------------------------ Webhook
def url_pruefen(url: str) -> str:
    """Nur https und keine internen Ziele (der Knoten soll nicht in fremde/eigene Netze funken). Testnetz:
    FED_WEBHOOK_INTERN_OK=1 erlaubt http und interne Adressen."""
    u = urlparse(url.strip())
    intern_ok = os.environ.get("FED_WEBHOOK_INTERN_OK") == "1"
    if u.scheme != "https" and not (intern_ok and u.scheme == "http"):
        raise ValueError("nur https")
    if not u.hostname:
        raise ValueError("Adresse ungueltig")
    if not intern_ok:
        try:
            adressen = {ai[4][0] for ai in socket.getaddrinfo(u.hostname, u.port or 443)}
        except OSError:
            raise ValueError("Adresse nicht aufloesbar")
        for a in adressen:
            ip = ipaddress.ip_address(a.split("%")[0])
            # R2-F14: is_global statt Einzelliste (deckt auch 100.64/10, Doku-Netze u. ae. ab)
            if not ip.is_global or ip.is_multicast:
                raise ValueError("interne Adresse nicht erlaubt")
    return url.strip()


def signatur(geheim: str, zeit: str, body: bytes) -> str:
    return hmac.new(geheim.encode(), zeit.encode() + b"." + body, hashlib.sha256).hexdigest()


def zustellen(db: Session | None = None) -> int:
    """Je Anbieter mit Webhook: gibt es Ereignisse > gesendet_bis, EINEN Anstoss mit der hoechsten ID senden.
    Fehlschlag -> beim naechsten Aufruf erneut, nach 5 Fehlschlaegen nur noch alle 10 min. Gibt die Zahl der Anstoesse."""
    import httpx
    from sqlalchemy import or_
    # fed_rest_webhook.anbieter_id -> fed_rest_anbieter: im Abgleich-Prozess (fed.py, ohne Web-Server) ist rest.py sonst
    # nie importiert, die Tabelle fehlt in den Metadaten und jeder Commit scheitert (node4 20.11.2026, NoReferencedTableError)
    from . import rest as _rest  # noqa: F401
    eigen = db is None
    if eigen:
        from ..db import SessionLocal
        db = SessionLocal()
    n = 0
    try:
        for w in db.query(FedRestWebhook).all():
            if w.fehler >= 5 and w.letzter_versuch and _jetzt() - w.letzter_versuch < timedelta(minutes=10):
                continue
            neu = (db.query(FedRestEreignis.id, FedRestEreignis.art)
                   .filter(FedRestEreignis.id > w.gesendet_bis,
                           or_(FedRestEreignis.anbieter_id.is_(None), FedRestEreignis.anbieter_id == w.anbieter_id))
                   .order_by(FedRestEreignis.id).limit(1000).all())
            if not neu:
                continue
            bis = neu[-1][0]
            body = json.dumps({"bis": bis, "arten": sorted({a for _i, a in neu})}).encode()
            zeit = str(int(time.time()))
            w.letzter_versuch = _jetzt()
            try:
                url_pruefen(w.url)            # R2-F14: auch beim Senden (DNS kann seit dem Speichern umgezogen sein)
                r = httpx.post(w.url, content=body, timeout=5, follow_redirects=False, headers={
                    "Content-Type": "application/json", "X-Pumpfoil-Zeit": zeit,
                    "X-Pumpfoil-Signatur": "sha256=" + signatur(w.geheim, zeit, body)})
                ok = 200 <= r.status_code < 300
                w.letzter_status = f"HTTP {r.status_code}"
            except Exception as exc:  # noqa: BLE001
                ok, w.letzter_status = False, f"{type(exc).__name__}"[:120]
            if ok:
                w.gesendet_bis, w.fehler = bis, 0
                n += 1
            else:
                w.fehler += 1
            db.commit()
        aufraeumen(db)
        db.commit()
    except Exception:  # noqa: BLE001 — Zustellung darf nie stoeren
        log.exception("Webhook-Zustellung")
        db.rollback()
    finally:
        if eigen:
            db.close()
    return n
