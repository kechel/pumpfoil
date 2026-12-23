"""Protokoll zur Fehlersuche an der HUAWEI-Strecke (models.AppProtokoll): annehmen, saeubern, begrenzen, dazu die
Anmeldeversuche der Store-Testkonten. Auslesen: scripts/huawei-protokoll.py.

Warum es das gibt: vier AppGallery-Ablehnungen in Folge, und hinterher war nicht nachzusehen, ob sich die Uhr des Pruefers
je gemeldet hat und woran seine Anmeldung scheiterte (Jan, 23.12.2026). Kein Analytics: s. models.AppProtokoll."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from . import models

log = logging.getLogger(__name__)

TAGE = 90                 # Aufbewahrung
MAX_ZEILEN_KONTO = 20000  # je Konto, aelteste zuerst weg
MAX_TEXT = 400

# Store-Testkonten: Pruefer bekommen sie von uns. Mehr als das Muster braucht es nicht, die Adressen stehen nur in der DB.
_TESTKONTO = re.compile(r"^[a-z0-9.]+-tester@(pumpfoil\.org|kechel\.de)$")

_MAIL = re.compile(r"[^\s@<>\"']+@[^\s@<>\"']+\.[A-Za-z]{2,}")
_GEHEIM = re.compile(r"(?=[A-Za-z0-9_+/=-]*\d)[A-Za-z0-9_+/=-]{24,}")    # Tokens, Schluessel, Fingerabdruecke (Klassennamen bleiben)
_STEUER = re.compile(r"[\x00-\x1f\x7f]+")


def ist_testadresse(email: str | None) -> bool:
    return bool(_TESTKONTO.match((email or "").strip().lower()))


def sauber(text: str) -> str:
    """Die App saeubert selbst; hier noch einmal, damit nie eine Adresse oder ein Schluessel in der Tabelle landet."""
    t = _STEUER.sub(" ", text or "")
    return _GEHEIM.sub("[…]", _MAIL.sub("[mail]", t)).strip()[:MAX_TEXT]


def aufraeumen(db: Session, user_id: int | None = None) -> None:
    """Abgelaufene Zeilen aller Konten weg, und dieses Konto auf die Obergrenze kuerzen. Committet der Aufrufer."""
    P = models.AppProtokoll
    db.query(P).filter(P.empfangen_at < datetime.now(timezone.utc) - timedelta(days=TAGE)).delete(synchronize_session=False)
    if user_id is not None:
        grenze = (db.query(P.id).filter(P.user_id == user_id).order_by(P.id.desc())
                  .offset(MAX_ZEILEN_KONTO).limit(1).scalar())
        if grenze is not None:
            db.query(P).filter(P.user_id == user_id, P.id <= grenze).delete(synchronize_session=False)


def _zeit(ms: int) -> datetime:
    """Uhrzeit des Geraets; Unsinn (Uhr verstellt) wird zur Serverzeit, damit die Reihenfolge lesbar bleibt."""
    jetzt = datetime.now(timezone.utc)
    try:
        t = datetime.fromtimestamp(ms / 1000, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return jetzt
    return t if datetime(2026, 1, 1, tzinfo=timezone.utc) < t < jetzt + timedelta(days=1) else jetzt


def annehmen(db: Session, user_id: int, kennung: str, app: str | None, zeilen: list, vorab: bool = False) -> int:
    """Zeilen {n, t, q, x} speichern; doppelte (gleiche Nummer) fallen weg. Gibt die Zahl der neuen zurueck."""
    werte = [{"user_id": user_id, "kennung": kennung, "nr": z.n, "at": _zeit(z.t), "app_version": (app or "")[:20] or None,
              "quelle": "vorab" if vorab else ("uhr" if z.q == "uhr" else "handy"), "text": sauber(z.x),
              "empfangen_at": datetime.now(timezone.utc)} for z in zeilen]
    neu = 0
    if werte:
        r = db.execute(pg_insert(models.AppProtokoll).values(werte).on_conflict_do_nothing(constraint="uq_app_protokoll"))
        neu = max(0, r.rowcount or 0)
    aufraeumen(db, user_id)
    db.commit()
    return neu


# ------------------------------------------------------------------ Anmeldeversuche der Store-Testkonten

def testkonto_zu(db: Session, getippt: str) -> tuple[models.User | None, bool]:
    """(Testkonto, genau getroffen). Auch vertippte Adressen zaehlen, wenn alle Wortteile vorkommen („huawei tester",
    „Huawei-Tester@pumpfoil"): genau solche Versuche scheiterten am 22.12.2026 mit 422 und waren keinem Konto anzusehen."""
    g = (getippt or "").strip().lower()
    if "tester" not in g:
        return None, False
    for u in db.query(models.User).filter(models.User.email.like("%-tester@%")).order_by(models.User.id).all():
        mail = u.email.lower()
        if ist_testadresse(mail):
            if g == mail:
                return u, True
            if all(w in g for w in mail.split("@", 1)[0].split("-")):
                return u, False
    return None, False


def _versuch_text(getippt: str, genau: bool, status: int, client: str) -> str:
    grund = {200: "ok", 401: "Passwort falsch" if genau else "Adresse unbekannt", 403: "gesperrt",
             422: "Eingabe abgelehnt (keine gueltige Adresse)", 429: "zu viele Versuche"}.get(status, "Fehler")
    t = f"Anmeldung {status}: {grund}"
    if not genau:
        # Was getippt wurde, steht hier nicht (es kann das Passwort im falschen Feld sein), nur was daran nicht stimmt.
        t += (f"; getippt {len(getippt)} Zeichen, {'mit' if '@' in getippt else 'OHNE'} @"
              f"{', mit Leerzeichen' if ' ' in getippt.strip() else ''}")
    return f"{t} [{client or 'ohne Kennung'}]"


def anmeldung_merken(roh: bytes, status: int, client: str) -> None:
    """Eigene DB-Sitzung und wirft nie: die Anmeldung selbst darf davon nichts merken."""
    from . import nurlesen
    if nurlesen.AKTIV:
        return
    from .db import SessionLocal
    try:
        getippt = json.loads(roh).get("email")
        if not isinstance(getippt, str):
            return
        db = SessionLocal()
        try:
            konto, genau = testkonto_zu(db, getippt)
            if konto is None:
                return
            db.add(models.AppProtokoll(user_id=konto.id, quelle="server", at=datetime.now(timezone.utc),
                                       text=sauber(_versuch_text(getippt, genau, status, client[:40]))))
            db.flush()
            aufraeumen(db, konto.id)
            db.commit()
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001
        log.warning("Anmeldeversuch nicht festgehalten: %s", type(exc).__name__)


class AnmeldeRoute(APIRoute):
    """Route von POST /api/auth/login: haelt Versuche der Store-Testkonten mit Ergebnis fest — auch 422 (fuer FastAPI
    erreicht so eine Anfrage die Funktion gar nicht) und 429. Alle anderen Anmeldungen: ein Teilstring-Vergleich, sonst nichts."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def mit_protokoll(request: Request):
            status = 500
            try:
                antwort = await original(request)
                status = antwort.status_code
                return antwort
            except RequestValidationError:
                status = 422
                raise
            except HTTPException as e:
                status = e.status_code
                raise
            finally:
                try:
                    roh = await request.body()
                    if len(roh) < 4096 and b"tester" in roh.lower():
                        await run_in_threadpool(anmeldung_merken, roh, status, request.headers.get("X-Pumpfoil-Client") or "")
                except Exception as exc:  # noqa: BLE001
                    log.warning("Anmeldeversuch nicht festgehalten: %s", type(exc).__name__)

        return mit_protokoll
