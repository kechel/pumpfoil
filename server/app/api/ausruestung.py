"""Weitere Ausruestung des Nutzers (28.11.2026): Wing, Kite, Parawing, Segel, Paddel, Sonstiges.

Anlass: Feedback eines Nutzers („Beim Wingfoilen waere es wirklich stark, wenn man seine Winggroesse bei den Sessions
eintragen koennte"). Jan: auch den Kite beim Kitefoilen — „ohne dass wir anfangen wieder alle 800 Kitemarken selber
zu recherchieren". Deshalb wie die Boards (api/boards.py): KEIN Katalog, keine Vorschlaege aus fremden Eintraegen,
jeder pflegt seine eigene Liste. Feste kurze Typ-Liste (Jan), damit Groessen vergleichbar bleiben.

An der Session: `sessions.ausruestung_json` (Liste von IDs, mehrere Teile je Session). Standard je Sportart in
`settings_json.equipment_je_sport[sport].ausruestung` (app/equipment_sport.py), beim Anlegen als Schnappschuss gesetzt.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .deps import current_user

router = APIRouter(prefix="/api/ausruestung", tags=["ausruestung"])

# Typ -> Einheit der Groesse (None = ohne Groesse). Reihenfolge = Anzeige-Reihenfolge.
TYPEN: dict[str, str | None] = {
    "wing": "m2", "kite": "m2", "parawing": "m2", "segel": "m2", "paddel": None,
    "rumpf": None,   # Rumpf & Heck (01.12.2026, Vorschlag eines Nutzers: Rumpf-/Carbon-Tail-Laengen vergleichen)
    "sonstiges": None,
}
MAX_JE_NUTZER = 200


class AusruestungIn(BaseModel):
    typ: str
    name: str
    groesse: float | None = None


def out(a: models.Ausruestung) -> dict:
    return {"id": a.id, "typ": a.typ, "name": a.name, "groesse": a.groesse}


def _groesse(typ: str, v: float | None) -> float | None:
    if v is None or TYPEN.get(typ) is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 1) if 0 < x <= 60 else None


def _pruefen(body: AusruestungIn) -> tuple[str, str]:
    typ = (body.typ or "").strip()
    if typ not in TYPEN:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Typ")
    name = (body.name or "").strip()[:80]
    if not name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Name fehlt")
    return typ, name


def ids_lesen(roh: str | None) -> list[int]:
    try:
        v = json.loads(roh or "[]")
    except (ValueError, TypeError):
        return []
    return [int(x) for x in v if isinstance(x, int)] if isinstance(v, list) else []


def ids_schreiben(ids) -> str | None:
    ids = sorted({int(x) for x in ids})
    return json.dumps(ids) if ids else None


def fuer_session(db, s) -> list[dict]:
    """Ausruestung einer Session fuer die Anzeige (nur Eintraege des Besitzers, in Typ-Reihenfolge)."""
    ids = ids_lesen(getattr(s, "ausruestung_json", None))
    if not ids:
        return []
    rows = db.query(models.Ausruestung).filter(models.Ausruestung.id.in_(ids),
                                               models.Ausruestung.user_id == s.user_id).all()
    reihe = list(TYPEN)
    return [out(a) for a in sorted(rows, key=lambda a: (reihe.index(a.typ) if a.typ in reihe else 99, a.name))]


@router.get("")
def liste(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.query(models.Ausruestung).filter_by(user_id=user.id).order_by(models.Ausruestung.typ,
                                                                         models.Ausruestung.name).all()
    return {"typen": [{"id": k, "einheit": v} for k, v in TYPEN.items()], "eintraege": [out(a) for a in rows]}


@router.post("")
def anlegen(body: AusruestungIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    typ, name = _pruefen(body)
    if db.query(models.Ausruestung).filter_by(user_id=user.id).count() >= MAX_JE_NUTZER:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Zu viele Eintraege")
    a = models.Ausruestung(user_id=user.id, typ=typ, name=name, groesse=_groesse(typ, body.groesse))
    db.add(a)
    db.commit()
    db.refresh(a)
    return out(a)


@router.put("/{aid}")
def aendern(aid: int, body: AusruestungIn, user: models.User = Depends(current_user),
            db: Session = Depends(get_db)) -> dict:
    a = db.query(models.Ausruestung).filter_by(id=aid, user_id=user.id).first()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden")
    typ, name = _pruefen(body)
    a.typ, a.name, a.groesse = typ, name, _groesse(typ, body.groesse)
    db.commit()
    db.refresh(a)
    return out(a)


@router.delete("/{aid}")
def loeschen(aid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = db.query(models.Ausruestung).filter_by(id=aid, user_id=user.id).first()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden")
    # Aus den eigenen Sessions und den Standards je Sportart austragen (wie beim Board: nichts zeigt ins Leere).
    for s in (db.query(models.Session).filter(models.Session.user_id == user.id,
                                              models.Session.ausruestung_json.like(f"%{aid}%")).all()):
        ids = ids_lesen(s.ausruestung_json)
        if aid in ids:
            s.ausruestung_json = ids_schreiben([i for i in ids if i != aid])
    if user.settings_json:
        try:
            st = json.loads(user.settings_json) or {}
        except ValueError:
            st = {}
        geaendert = False
        for e in (st.get("equipment_je_sport") or {}).values():
            if isinstance(e, dict) and aid in (e.get("ausruestung") or []):
                e["ausruestung"] = [i for i in e["ausruestung"] if i != aid]
                if not e["ausruestung"]:
                    del e["ausruestung"]
                geaendert = True
        if geaendert:
            user.settings_json = json.dumps(st)
    db.delete(a)
    db.commit()
    return {"ok": True}
