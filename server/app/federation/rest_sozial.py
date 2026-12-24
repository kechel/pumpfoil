"""REST: Kommentare, Likes und Meldungen im Namen des Fahrers — wie im Web (03.12.2026).

Wunsch eines Plattform-Partners, Jan: „bitte machen" — „Dann koennen die Fahrer beider Seiten gleich viel". Bisher gab es
per REST nur Kommentare unter den EIGENEN Sessions (rest_nachrichten.py) und Direktnachrichten. Jetzt dazu: Kommentare
unter jeder sichtbaren Session lesen und schreiben (eigene, lokale anderer Fahrer, Partner-Sessions), den eigenen
Kommentar loeschen, einen Kommentar melden, Likes setzen und zuruecknehmen.

Weg wie rest_teams: jede Anfrage geht ALS dieser Fahrer an dieselbe Web-Route (rest_teams._intern) — dieselben Regeln wie
im Web (Ja zu den weltweiten Ranglisten fuer Partner-Sessions, ab 16, Schalter „Interaktionen" beider Seiten, „Kommentare
aus" des Inhabers, Rate-Limits, Meldeschwelle). Session-Angabe `{session}`: Zahl = Session dieses Knotens (`id` wie in
/fahrer/{id}/sessions oder im Feed), sonst die Netz-Kennung einer Partner-Session (`session_uuid` aus den Netz-Ansichten).
"""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from .rest import FedRestAnbieter, _fahrer, anbieter
from .rest_teams import _intern, _query

router = APIRouter(tags=["federation-rest"])
_KENNUNG = re.compile(r"^[a-z0-9]{8,64}$")


def _raum(session: str) -> str:
    if session.isdigit():
        return f"session:{int(session)}"
    if _KENNUNG.match(session):
        return f"fed:{session}"
    raise HTTPException(400, "session: Zahl (dieser Knoten) oder Netz-Kennung")


@router.api_route("/fahrer/{externe_id}/kommentare/{session}", methods=["GET", "POST"])
async def kommentare(externe_id: str, session: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> Response:
    """GET: Kommentare der Session, aelteste zuerst (`limit`, `after=<id>` neuere, `before=<id>` aeltere) — wie im Web.
    POST {"text", "reply_to"?}: neuer Kommentar (bzw. Antwort auf einen Kommentar derselben Session)."""
    _f, u = _fahrer(db, a, externe_id)
    raum = _raum(session)
    if request.method == "POST":
        try:
            body = json.loads(await request.body() or b"{}")
        except ValueError:
            raise HTTPException(422, "JSON erwartet")
        text = (body.get("text") or "") if isinstance(body, dict) else ""
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(422, "text fehlt")
        daten = {"text": text}
        if isinstance(body.get("reply_to"), int):
            daten["reply_to"] = body["reply_to"]
        return await _intern(request, u, f"/api/chat?scope={raum}", body=json.dumps(daten).encode())
    q = _query(request)
    return await _intern(request, u, f"/api/chat?scope={raum}" + (("&" + q[1:]) if q else ""))


@router.delete("/fahrer/{externe_id}/kommentare/nachricht/{nachricht_id}")
async def kommentar_loeschen(externe_id: str, nachricht_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                             db: Session = Depends(get_db)) -> Response:
    """Eigenen Kommentar loeschen (fremde: 403, wie im Web)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, f"/api/chat/{nachricht_id}")


@router.post("/fahrer/{externe_id}/kommentare/nachricht/{nachricht_id}/melden")
async def kommentar_melden(externe_id: str, nachricht_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                           db: Session = Depends(get_db)) -> Response:
    """Kommentar melden (wie im Web; ab einer Schwelle ausgeblendet, Moderation durch die Admins des Knotens)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _post(request, u, f"/api/chat/{nachricht_id}/report")


def _like_stand(db: Session, u, session: str) -> bool:
    from .. import models
    if session.isdigit():
        return db.query(models.SessionLike.id).filter_by(user_id=u.id, session_id=int(session)).first() is not None
    from .sozial_netz import FedLike
    return db.query(FedLike.id).filter_by(user_id=u.id, session_uuid=session).first() is not None


async def _post(request: Request, u, ziel: str) -> Response:
    """Wie rest_teams._intern, aber immer als POST ohne Inhalt (die Web-Routen fuer Like/Melden schalten um)."""
    import httpx
    from ..security import create_access_token
    from .rest_teams import _WEITER_KOPF, _markiert
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_markiert(request.app)), base_url="http://intern",
                                 timeout=60) as c:
        r = await c.post(ziel, headers={"Authorization": f"Bearer {create_access_token(u.id)}"})
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items() if k.lower() in _WEITER_KOPF})


@router.api_route("/fahrer/{externe_id}/likes/{session}", methods=["PUT", "DELETE"])
async def like(externe_id: str, session: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
               db: Session = Depends(get_db)) -> Response:
    """PUT = Like setzen, DELETE = zuruecknehmen; wiederholbar (schon im gewuenschten Stand: nichts passiert, 200
    {"liked", "unveraendert": true}). Sonst die Antwort der Web-Route ({liked, count …})."""
    _f, u = _fahrer(db, a, externe_id)
    if not session.isdigit() and not _KENNUNG.match(session):
        raise HTTPException(400, "session: Zahl (dieser Knoten) oder Netz-Kennung")
    soll = request.method == "PUT"
    if _like_stand(db, u, session) == soll:
        return Response(json.dumps({"liked": soll, "unveraendert": True}), media_type="application/json")
    ziel = f"/api/community/sessions/{int(session)}/like" if session.isdigit() else f"/api/fed/session/{session}/like"
    return await _post(request, u, ziel)


# ------------------------------------------------------------------ Session melden (06.12.2026, Wunsch eines Partners)
MELDE_ARTEN = ("unangemessen", "nicht_pumpfoil")


def _alt_gemeldet(db: Session, u, session: str) -> bool:
    """„Unangemessen"-Meldung aus der Zeit vor dem 24.12.2026 — nur die laesst sich noch zuruecknehmen."""
    from .. import models
    from .sozial_netz import FedMeldung
    if session.isdigit():
        return db.query(models.SessionVote.id).filter_by(user_id=u.id, session_id=int(session),
                                                         kind="inappropriate").first() is not None
    return db.query(FedMeldung.id).filter_by(user_id=u.id, session_uuid=session, art="un").first() is not None


def _gemeldet(db: Session, u, session: str) -> bool:
    from .. import models
    from .sozial_netz import FedMeldung
    if session.isdigit():
        return db.query(models.SessionFlag.id).filter_by(user_id=u.id, session_id=int(session)).first() is not None
    return db.query(FedMeldung.id).filter_by(user_id=u.id, session_uuid=session, art="np").first() is not None


async def _post_json(request: Request, u, ziel: str, daten: dict | None = None) -> Response:
    """Wie _post, mit JSON-Inhalt (Web-Route „sieht nicht nach Pumpfoil aus" nimmt {note})."""
    import httpx
    from ..security import create_access_token
    from .rest_teams import _WEITER_KOPF, _markiert
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_markiert(request.app)), base_url="http://intern",
                                 timeout=60) as c:
        r = await c.post(ziel, json=daten or {}, headers={"Authorization": f"Bearer {create_access_token(u.id)}"})
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items() if k.lower() in _WEITER_KOPF})


@router.api_route("/fahrer/{externe_id}/meldungen/{session}", methods=["PUT", "DELETE"])
async def session_melden(externe_id: str, session: str, request: Request, art: str = "unangemessen",
                         a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> Response:
    """Session melden wie im Web (06.12.2026; Partner: „Session melden per REST, heute nur auf der Website").
    Seit 24.12.2026 gibt es nur noch EINE Meldung: `?art=unangemessen` (Vorgabe) wirkt wie `?art=nicht_pumpfoil`. PUT mit
    optional {"note"} — „sieht nicht nach Pumpfoil aus", einmal je Fahrer, nicht zuruecknehmbar (wie im Web). DELETE
    ?art=unangemessen nimmt nur aeltere Meldungen zurueck, sonst 200 mit dem unveraenderten Stand. Wiederholbar: schon
    im gewuenschten Stand -> 200 {"gemeldet", "unveraendert": true}. Sonst die Antwort der Web-Route. Gleiche Regeln wie
    im Web (Melde-Sperre, Blockade, eigene Session, Rate-Limit); Partner-Sessions gehen pseudonym an ihre Heimat."""
    _f, u = _fahrer(db, a, externe_id)
    if not session.isdigit() and not _KENNUNG.match(session):
        raise HTTPException(400, "session: Zahl (dieser Knoten) oder Netz-Kennung")
    if art not in MELDE_ARTEN:
        raise HTTPException(400, "art: unangemessen | nicht_pumpfoil")
    soll = request.method == "PUT"
    if art == "nicht_pumpfoil" and not soll:
        raise HTTPException(405, "art=nicht_pumpfoil laesst sich nicht zuruecknehmen (wie im Web)")
    alt = art == "unangemessen" and _alt_gemeldet(db, u, session)
    stand = alt or _gemeldet(db, u, session)
    if stand == soll or (not soll and not alt):
        return Response(json.dumps({"gemeldet": stand, "unveraendert": True}), media_type="application/json")
    if not soll:
        ziel = (f"/api/community/sessions/{int(session)}/vote?kind=inappropriate" if session.isdigit()
                else f"/api/fed/session/{session}/vote?art=inappropriate")
        return await _post(request, u, ziel)
    try:
        body = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(422, "JSON erwartet")
    note = body.get("note") if isinstance(body, dict) and isinstance(body.get("note"), str) else None
    ziel = f"/api/sessions/{int(session)}/not-pumpfoil" if session.isdigit() else f"/api/fed/session/{session}/nicht-pumpfoil"
    return await _post_json(request, u, ziel, {"note": note})
