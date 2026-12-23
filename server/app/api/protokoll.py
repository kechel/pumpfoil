"""Protokoll zur Fehlersuche an der HUAWEI-Strecke annehmen (app/protokoll.py, models.AppProtokoll)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models, protokoll
from ..db import get_db
from ..ratelimit import enforce_user_tiers, rate_limit
from .deps import current_user

router = APIRouter(prefix="/api/protokoll", tags=["protokoll"])

MAX_ZEILEN = 200          # je Anfrage (App: Protokoll.PAKET)
MAX_BYTES = 256 * 1024


def _groesse(request: Request) -> None:
    try:
        n = int(request.headers.get("content-length") or 0)
    except ValueError:
        n = 0
    if n > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Too large")


class Zeile(BaseModel):
    n: int = Field(ge=0, le=2**53)            # laufende Nummer in der App
    t: int = Field(ge=0, le=2**53)            # Unix-Millisekunden des Geraets
    q: str = Field(default="handy", max_length=8)
    x: str = Field(max_length=1000)


class ProtokollIn(BaseModel):
    kennung: str = Field(min_length=4, max_length=16, pattern=r"^[A-Za-z0-9]+$")
    app: str | None = Field(default=None, max_length=20)
    zeilen: list[Zeile] = Field(max_length=MAX_ZEILEN)


class VorabIn(ProtokollIn):
    email: str = Field(max_length=255)


@router.post("", dependencies=[Depends(_groesse)])
def senden(body: ProtokollIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    enforce_user_tiers(db, user.id, [(120, 3600)], "protokoll", "Too many requests")
    protokoll.annehmen(db, user.id, body.kennung, body.app, body.zeilen)
    return {"ok": True}


@router.post("/vorab", dependencies=[Depends(_groesse), Depends(rate_limit(30, 3600, "protokoll-vorab"))])
def vorab(body: VorabIn, db: Session = Depends(get_db)) -> dict:
    """Ohne Anmeldung, nur fuer die Store-Testkonten: wenn dort die Anmeldung scheitert, kaeme sonst nie etwas an. Die Antwort
    ist fuer JEDE Adresse dieselbe — sie verraet nicht, ob es ein Konto gibt oder ob etwas gespeichert wurde."""
    mail = body.email.strip().lower()
    konto = db.query(models.User).filter_by(email=mail).first()
    if konto is not None and protokoll.ist_testadresse(mail):
        protokoll.annehmen(db, konto.id, body.kennung, body.app, body.zeilen, vorab=True)
    return {"ok": True}
