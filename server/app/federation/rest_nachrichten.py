"""REST: Nachrichten an Anbieter-Fahrer (02.12.2026, Jan: „REST-Erweiterungen bitte machen").

REST-Fahrer haben kein Login — Direktnachrichten, Kommentare unter ihren Sessions und Antworten auf ihre Kommentare kamen
bisher nirgends an. Jetzt gehen sie an den Anbieter, der fuer den Fahrer handelt:

    Ereignis `nachricht`                    -> in /ereignisse (und Webhook-Anstoss), je eingehender Nachricht
    GET  /fahrer/{externe_id}/nachrichten   -> ein- und ausgehende Nachrichten des Fahrers ab Cursor (seit, limit)
    POST /fahrer/{externe_id}/nachrichten   -> im Namen des Fahrers schreiben: {an_user_id, text} (Direktnachricht)
                                               oder {antwort_auf, text} (Antwort im selben Raum: DM oder Kommentare)

Arten (`typ`): `dm` (Direktnachricht), `kommentar` (Kommentar unter einer eigenen Session — im Web bekommt der Inhaber
dafuer einen Push), `kommentar_antwort` (Antwort auf einen Kommentar des Fahrers, auch unter fremden Sessions).

Gespeichert wird nichts Neues: DMs und Kommentare liegen wie im Web in chat_messages (scope `dm:<a>-<b>` bzw.
`session:<id>`). Schreiben laeuft ALS der Fahrer durch POST /api/chat (rest_teams._intern) — damit gelten genau die Regeln
des Webs: Social-Freigabe (unter 13: 403 social_disabled), Blockieren, Schreibsperre, Kommentare abgeschaltet,
Drosselung/Link-Sperre fuer neue Konten, Duplikate, und ueber Servergrenzen die Interaktionssperre
(FedInteraktion: ohne „Ja" bzw. unter 16 keine DM an Fahrer anderer Server). Gelesen und gemeldet wird nur, was der Fahrer
im Web auch saehe: keine ausgeblendeten Nachrichten, keine versteckten Konten, nichts ueber eine Sperre hinweg, keine
Kommentare geloeschter/gesperrter Sessions oder bei abgeschalteten Kommentaren. Nachrichten von Fahrern anderer Server
liegen nur hier, wenn federation/chat.empfangen sie nach den Regeln angenommen hat (Ja des Empfaengers, nie unter 16).

Melden: `melden(db)` laeuft im Federation-Takt (sync.lauf) und sofort nach jeder neuen Nachricht (api.DmSofort). Es sieht
die Nachrichten der letzten FENSTER an und merkt sich in fed_rest_nachricht_gemeldet, was schon gemeldet ist. Das
Ereignis ist (wie alle Ereignisse) 30 Tage im Log; die Wahrheit bleibt GET …/nachrichten.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, DateTime, Integer, String, and_, func, or_, select
from sqlalchemy.orm import Mapped, Session, aliased, mapped_column

from .. import kommentare, models
from ..db import Base, get_db
from .rest import FedRestAnbieter, FedRestFahrer, _fahrer, anbieter

log = logging.getLogger(__name__)
router = APIRouter(tags=["federation-rest"])

FENSTER = timedelta(hours=1)
_SPERRE = 0x5046_524E            # Advisory-Lock: nur EIN Melder gleichzeitig (Takt-Prozess + Sofort-Faden)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedRestNachrichtGemeldet(Base):
    __tablename__ = "fed_rest_nachricht_gemeldet"
    message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt, index=True)


# ------------------------------------------------------------------------------------------- Einordnen + Sichtbarkeit
def _dm_teile(scope: str) -> tuple[int, int] | None:
    from ..api.chat import _dm_parts
    return _dm_parts(scope)


def einordnen(db: Session, m: models.ChatMessage, uid: int) -> tuple[str, str] | None:
    """(richtung ein|aus, typ dm|kommentar|kommentar_antwort) dieser Nachricht fuer Fahrer `uid` — oder None, wenn sie ihn
    nichts angeht bzw. er sie im Web nicht saehe."""
    from ..api.chat import _blocked_between
    teile = _dm_teile(m.scope)
    sid = kommentare.session_id(m.scope)
    if teile is None and sid is None:
        return None
    if m.hidden:
        return None
    if teile is not None:
        if uid not in teile:
            return None
        typ = "dm"
    else:
        s = kommentare.session_fuer(db, m.scope, db.get(models.User, uid))
        if s is None or kommentare.aus(s.user):
            return None
        if m.user_id == uid:
            typ = "kommentar"
        else:
            o = db.get(models.ChatMessage, m.reply_to_id) if m.reply_to_id else None
            if o is not None and o.user_id == uid and o.scope == m.scope:
                typ = "kommentar_antwort"
            elif s.user_id == uid:
                typ = "kommentar"
            else:
                return None
    if m.user_id == uid:
        return "aus", typ
    autor = db.get(models.User, m.user_id)
    if autor is None or autor.hidden or _blocked_between(db, uid, m.user_id):
        return None
    return "ein", typ


def _fotos(db: Session, mid: int) -> list[str]:
    from . import konfig
    basis = konfig.basis_url().rstrip("/")
    return [p.url if p.url.startswith("http") else basis + p.url
            for p in db.query(models.ChatPhoto).filter(models.ChatPhoto.message_id == mid)
            .order_by(models.ChatPhoto.sort, models.ChatPhoto.id)]


def _gegenueber(scope: str, autor_id: int) -> int | None:
    """Empfaenger einer DM (die andere Seite des Raums), bei Kommentaren None."""
    t = _dm_teile(scope)
    if t is None:
        return None
    return t[1] if t[0] == autor_id else t[0]


def nachricht_out(db: Session, m: models.ChatMessage, richtung: str, typ: str) -> dict:
    from .modelle import FedFremdNutzer
    autor = db.get(models.User, m.user_id)
    sid = kommentare.session_id(m.scope)
    return {"nachricht_id": m.id, "richtung": richtung, "typ": typ,
            "von": {"user_id": m.user_id, "name": (autor.display_name if autor else None) or f"Foiler {m.user_id}",
                    # Fahrer eines anderen Servers (Schatten-Konto); welcher, sehen wie im Web nur Admins
                    "anderer_knoten": db.query(FedFremdNutzer.id).filter_by(user_id=m.user_id).first() is not None},
            "an_user_id": _gegenueber(m.scope, m.user_id),
            "text": m.text, "fotos": _fotos(db, m.id),
            "zeit": m.created_at.isoformat() if m.created_at else None,
            "session_id": sid, "antwort_auf": m.reply_to_id}


# ---------------------------------------------------------------------------------------------------- Lesen
@router.get("/fahrer/{externe_id}/nachrichten")
def nachrichten_lesen(externe_id: str, seit: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
                      a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Nachrichten mit nachricht_id > seit, aufsteigend. `bis` als naechstes `seit` merken; `mehr` = es gibt weitere."""
    _f, u = _fahrer(db, a, externe_id)
    M, Eigen = models.ChatMessage, aliased(models.ChatMessage)
    eigene_sessions = select(func.concat("session:", models.Session.id)).where(models.Session.user_id == u.id)
    eigene_nachrichten = select(Eigen.id).where(Eigen.user_id == u.id, Eigen.scope.like("session:%"))
    q = (db.query(M).filter(M.id > seit, or_(
        M.scope.like(f"dm:{u.id}-%"), M.scope.like(f"dm:%-{u.id}"),
        M.scope.in_(eigene_sessions),
        and_(M.scope.like("session:%"), M.reply_to_id.in_(eigene_nachrichten)),
        and_(M.user_id == u.id, M.scope.like("session:%"))))
         .order_by(M.id).limit(limit + 1).all())
    mehr = len(q) > limit
    q = q[:limit]
    out = []
    for m in q:
        e = einordnen(db, m, u.id)
        if e is not None:
            out.append(nachricht_out(db, m, *e))
    return {"bis": q[-1].id if q else seit, "mehr": mehr, "nachrichten": out}


# ---------------------------------------------------------------------------------------------------- Schreiben
class NachrichtIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    an_user_id: int | None = None          # Direktnachricht an diesen Fahrer (user_id, z. B. `von.user_id`)
    antwort_auf: int | None = None         # Antwort auf diese nachricht_id (DM oder Kommentar), im selben Raum


@router.post("/fahrer/{externe_id}/nachrichten")
async def nachricht_schreiben(externe_id: str, body: NachrichtIn, request: Request,
                              a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> Response:
    """Im Namen des Fahrers schreiben — durch POST /api/chat wie im Web (alle Sperren und Grenzen gelten unveraendert)."""
    from fastapi.responses import JSONResponse
    from .rest_teams import _intern
    _f, u = _fahrer(db, a, externe_id)
    if (body.an_user_id is None) == (body.antwort_auf is None):
        raise HTTPException(400, "genau eins von an_user_id oder antwort_auf")
    reply_to = None
    if body.an_user_id is not None:
        if body.an_user_id == u.id or db.get(models.User, body.an_user_id) is None:
            raise HTTPException(400, "Ungueltiger Empfaenger")
        x, y = sorted([u.id, body.an_user_id])
        scope = f"dm:{x}-{y}"
    else:
        o = db.get(models.ChatMessage, body.antwort_auf)
        if o is None or einordnen(db, o, u.id) is None:
            raise HTTPException(404, "Nachricht unbekannt")       # nur, was der Fahrer selbst sieht (DM oder Kommentar)
        scope, reply_to = o.scope, o.id
    from urllib.parse import quote
    r = await _intern(request, u, f"/api/chat?scope={quote(scope)}",
                      json.dumps({"text": body.text, "reply_to": reply_to}).encode())
    if not 200 <= r.status_code < 300:
        return r
    mid = json.loads(r.body or b"{}").get("id")
    db.expire_all()
    m = db.get(models.ChatMessage, mid) if mid else None
    if m is None:
        return r
    e = einordnen(db, m, u.id) or ("aus", "dm" if scope.startswith("dm:") else "kommentar")
    return JSONResponse(nachricht_out(db, m, *e))


# ---------------------------------------------------------------------------------------------------- Melden
def melden(db: Session) -> int:
    """Neue eingehende Nachrichten an REST-Fahrer als Ereignis `nachricht` an ihren Anbieter. Gibt die Zahl zurueck.
    Laeuft schon ein anderer Melder (anderer Prozess), tut dieser Aufruf nichts."""
    if db.query(FedRestFahrer.id).first() is None:
        return 0
    from sqlalchemy import text
    with db.get_bind().connect() as sperre:
        if not sperre.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _SPERRE}).scalar():
            return 0
        try:
            return _melden(db)
        finally:
            sperre.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SPERRE})
            sperre.commit()


def _melden(db: Session) -> int:
    from .ereignisse import melden as ereignis
    M = models.ChatMessage
    fahrer = {uid: (aid, eid) for uid, aid, eid in
              db.query(FedRestFahrer.user_id, FedRestFahrer.anbieter_id, FedRestFahrer.externe_id)}
    seit = _jetzt() - FENSTER
    gemeldet = {(mid, uid) for mid, uid in db.query(FedRestNachrichtGemeldet.message_id, FedRestNachrichtGemeldet.user_id)
                .filter(FedRestNachrichtGemeldet.at >= seit - FENSTER)}
    n = 0
    for m in (db.query(M).filter(M.created_at >= seit, or_(M.scope.like("dm:%"), M.scope.like("session:%")))
              .order_by(M.id).limit(5000)):
        kandidaten: set[int] = set()
        if (t := _dm_teile(m.scope)) is not None:
            kandidaten |= set(t)
        elif (sid := kommentare.session_id(m.scope)) is not None:
            if (s := db.get(models.Session, sid)) is not None:
                kandidaten.add(s.user_id)
            if m.reply_to_id and (o := db.get(M, m.reply_to_id)) is not None:
                kandidaten.add(o.user_id)
        for uid in kandidaten:
            if uid == m.user_id or uid not in fahrer or (m.id, uid) in gemeldet:
                continue
            e = einordnen(db, m, uid)
            if e is None or e[0] != "ein":
                continue                 # (noch) nicht sichtbar: im Fenster spaeter erneut ansehen
            aid, eid = fahrer[uid]
            ereignis(db, "nachricht", {"externe_id": eid, **nachricht_out(db, m, *e)}, anbieter_id=aid)
            db.add(FedRestNachrichtGemeldet(message_id=m.id, user_id=uid))
            n += 1
    from .rest_chats import melden_raeume            # 04.12.2026: abonnierte Chat-Raeume -> Ereignis `chat`
    n += melden_raeume(db, fahrer, seit, gemeldet)
    db.query(FedRestNachrichtGemeldet).filter(FedRestNachrichtGemeldet.at < seit - FENSTER).delete(synchronize_session=False)
    db.commit()
    return n


def melden_und_zustellen() -> None:
    """Fuer den Sofort-Faden (api.DmSofort): eigene DB-Sitzung, Fehler holt der Takt nach."""
    from ..db import SessionLocal
    from .ereignisse import zustellen
    db = SessionLocal()
    try:
        if melden(db):
            zustellen(db)
    except Exception:  # noqa: BLE001
        db.rollback()
        log.info("REST-Nachrichten: Melden im Sofort-Faden fehlgeschlagen (Takt holt es nach)")
    finally:
        db.close()
