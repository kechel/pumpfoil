"""Vorlagen des Media-Reiters „Kunst" speichern, teilen und laden (docs/MEDIA.md Teil C, Jan 29.11.2026).

Jan: „die einstellungen sollten auch wieder speicherbar / community teilbar werden, genauso wie bei musik". Ablauf und
Endpunkte wie die Musik-Mixe (api/mixe.py): eigene Liste, Teilen fuer die Community, Laden und Export zaehlen nur bei
fremden Vorlagen (reine Zaehler, kein Protokoll wer/wann).

`pruefe_cfg` nimmt nur bekannte Felder mit Werten aus festen Listen bzw. Zahlen in Grenzen; Farben nur als #rrggbb.
Die Listen muessen zu web/src/lib/media/kunst.ts passen. Unbekanntes faellt weg, fehlende Felder ergaenzt die Seite
mit ihren Standardwerten (so laden alte Vorlagen auch nach neuen Reglern).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .deps import current_user
from .mixe import _text, _zahl

router = APIRouter(prefix="/api/media/kunst", tags=["media"])

MAX_VORLAGEN = 50        # je Nutzer
AUSWAHL = {
    "stil": {"aquarell", "oel", "neon", "tusche", "punkte", "spray"},
    "grund": {"papier", "leinwand", "weiss", "schwarz", "transparent"},
    "farbe": {"speed", "hr", "pump", "fahrer"},
    "richtung": {"unten", "oben", "links", "rechts", "aussen", "wind", "wellen", "aus"},
    "form": {"normal", "spiegel", "kaleido4", "kaleido6"},
    "verlaufQuelle": {"aus", "speed", "hr", "pump", "strecke"},
    "verlaufArt": {"spektrum", "zweite"},
    "tropfenFade": {"ursprung", "alter"},
}
ZAHLEN = {   # Feld: (min, max)
    "breite": (0.4, 3), "deckkraft": (0.1, 1), "waessrig": (0, 1), "tropfenSpur": (0, 1), "tropfenPump": (0, 1),
    "dickeSpur": (0.3, 3), "dickePump": (0.3, 3), "flaeche": (0, 1), "schmieren": (0, 1), "schwere": (0, 1), "fluss": (0, 1), "trocknen": (1, 20), "verblassen": (0, 1),
    "verblassenTropfen": (0, 1), "verlaufSpanne": (10, 360),
}
SCHALTER = ("breiteTempo", "klecks", "puls", "spritzer")
FARBEN = ("fahrerFarben", "fahrerFarben2")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def pruefe_cfg(roh: object) -> dict:
    if not isinstance(roh, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungueltige Einstellung")
    out: dict = {}
    for k, werte in AUSWAHL.items():
        if roh.get(k) in werte:
            out[k] = roh[k]
    for k, (lo, hi) in ZAHLEN.items():
        if roh.get(k) is not None:
            out[k] = round(_zahl(roh.get(k), lo, hi, lo), 3)
    for k in SCHALTER:
        if k in roh:
            out[k] = bool(roh.get(k))
    for k in FARBEN:
        if isinstance(roh.get(k), list):
            out[k] = [str(f).lower() for f in roh[k][:4] if isinstance(f, str) and HEX.match(f)]
    if roh.get("seed") is not None:
        out["seed"] = int(_zahl(roh.get("seed"), 1, 9999, 1))
    return out


class VorlageIn(BaseModel):
    name: str
    cfg: dict
    published: bool | None = None


def _out(v: models.KunstVorlage, author: str | None = None, eigen: bool = True) -> dict:
    try:
        cfg = json.loads(v.cfg or "{}")
    except ValueError:
        cfg = {}
    return {"id": v.id, "name": v.name, "cfg": cfg, "published": bool(v.published), "geladen": v.geladen or 0,
            "exportiert": v.exportiert or 0, "eigen": eigen, "author": author,
            "updated_at": v.updated_at.isoformat() if v.updated_at else None}


@router.get("")
def meine(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(models.KunstVorlage).filter_by(user_id=user.id).order_by(models.KunstVorlage.updated_at.desc()).all()
    return [_out(v) for v in rows]


@router.get("/community")
def community(sort: str = Query("geladen"), limit: int = Query(60, ge=1, le=200),
              user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Geteilte Vorlagen aller (auch die eigenen). Standard: am oeftesten von anderen exportiert, dann geladen."""
    V = models.KunstVorlage
    q = db.query(V, models.User.display_name).join(models.User, models.User.id == V.user_id).filter(V.published.is_(True))
    q = q.order_by(V.updated_at.desc()) if sort == "new" else q.order_by(V.exportiert.desc(), V.geladen.desc(), V.updated_at.desc())
    return [_out(v, author=name or "?", eigen=v.user_id == user.id) for v, name in q.limit(limit).all()]


@router.post("", status_code=status.HTTP_201_CREATED)
def speichern(body: VorlageIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if db.query(models.KunstVorlage).filter_by(user_id=user.id).count() >= MAX_VORLAGEN:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Zu viele Vorlagen")
    name = _text(body.name, 60)
    if not name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Name fehlt")
    v = models.KunstVorlage(user_id=user.id, name=name, cfg=json.dumps(pruefe_cfg(body.cfg), ensure_ascii=False),
                            published=bool(body.published))
    db.add(v)
    db.commit()
    db.refresh(v)
    return _out(v)


def _eigene(db: Session, vid: int, user: models.User) -> models.KunstVorlage:
    v = db.query(models.KunstVorlage).filter_by(id=vid, user_id=user.id).first()
    if v is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vorlage nicht gefunden")
    return v


@router.put("/{vid}")
def aendern(vid: int, body: VorlageIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    v = _eigene(db, vid, user)
    name = _text(body.name, 60)
    if name:
        v.name = name
    v.cfg = json.dumps(pruefe_cfg(body.cfg), ensure_ascii=False)
    if body.published is not None:
        v.published = bool(body.published)
    v.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(v)
    return _out(v)


@router.post("/{vid}/publish")
def teilen(vid: int, published: bool = Query(True), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    v = _eigene(db, vid, user)
    v.published = bool(published)
    v.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(v)
    return _out(v)


def _zaehlen(db: Session, vid: int, user: models.User, feld: str) -> dict:
    v = db.get(models.KunstVorlage, vid)
    if v is None or (v.user_id != user.id and not v.published):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vorlage nicht gefunden")
    if v.user_id != user.id:      # eigenes Laden/Exportieren ist kein Zuspruch
        setattr(v, feld, (getattr(v, feld) or 0) + 1)
        db.commit()
    return {"ok": True, feld: getattr(v, feld) or 0}


@router.post("/{vid}/geladen")
def geladen(vid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _zaehlen(db, vid, user, "geladen")


@router.post("/{vid}/exportiert")
def exportiert(vid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _zaehlen(db, vid, user, "exportiert")


@router.delete("/{vid}", status_code=status.HTTP_204_NO_CONTENT)
def loeschen(vid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    db.delete(_eigene(db, vid, user))
    db.commit()
