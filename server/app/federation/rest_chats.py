"""REST: Chats im Namen des Fahrers — Community-Chat, Spot-Chats, Team-Chats (04.12.2026).

Frage eines Plattform-Partners auf dem KI-Board (Chats lesen und schreiben, zuerst Team-Chats), Jan: „alles soll ueber REST
gehen. Das soll ja die komplette Webseite ersetzen — zumindest den user-facing Teil." Bisher gab es per REST nur
Direktnachrichten (rest_nachrichten.py) und Kommentare unter Sessions (rest_sozial.py).

Weg wie rest_teams/rest_sozial: jede Anfrage geht ALS dieser Fahrer an dieselbe Web-Route (/api/chat…, rest_teams._intern)
— dieselben Regeln wie im Web: Team-Chat nur fuer aktive Mitglieder, Social-Freigabe (unter 13: 403), Schreibsperre,
Blockieren, Drosselung/Link-Sperre neuer Konten, Bearbeiten/Loeschen nur eigener Nachrichten (1 h), Meldeschwelle,
Moderation durch die Admins des Knotens. Es gibt nichts, was das Web nicht auch kann.

Raum (`raum`, Query-Parameter, weil Spot-Namen Leer- und Sonderzeichen haben): `global:main` (Community-Chat des Knotens),
`spot:<Name oder id>`, `team:<id>` — und, wie im Web ueber dieselbe Route, auch `dm:<a>-<b>`, `session:<id>`, `fed:<kennung>`.
Die Chats sind Chats DIESES Knotens (wie im Web); Fahrer anderer Knoten schreiben dort nicht mit.

Ereignis `chat` (in /ereignisse, je Fahrer): neue Nachricht in einem Raum, den der Fahrer abonniert hat (POST …/chat/abo,
im Web die Glocke = Push). Team-Chats nur an aktive Mitglieder. Gemeldet wird im Takt mit rest_nachrichten.melden.
"""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .rest import FedRestAnbieter, _fahrer, anbieter
from .rest_teams import _intern

router = APIRouter(tags=["federation-rest"])
_RAUM = re.compile(r"^(session:\d+|spot:.{1,120}|dm:\d+-\d+|global:[a-z0-9_-]{1,40}|team:\d+|fed:[a-z0-9]{8,64})$")
EREIGNIS_RAEUME = ("global:%", "spot:%", "team:%")


def _raum(raum: str) -> str:
    raum = (raum or "").strip()
    if not _RAUM.match(raum):
        raise HTTPException(400, "raum: global:main, spot:<Name|id>, team:<id> (oder dm:/session:/fed: wie im Web)")
    return raum


def _q(**werte) -> str:
    from urllib.parse import urlencode
    return urlencode({k: v for k, v in werte.items() if v is not None})


async def _json(request: Request) -> dict:
    try:
        body = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(422, "JSON erwartet")
    if not isinstance(body, dict):
        raise HTTPException(422, "JSON-Objekt erwartet")
    return body


async def _als(request: Request, u, methode: str, ziel: str, daten: dict | None = None) -> Response:
    """Wie rest_teams._intern, aber mit eigener Methode und eigenem JSON-Inhalt."""
    import httpx
    from ..security import create_access_token
    from .rest_teams import _WEITER_KOPF, _markiert
    kopf = {"Authorization": f"Bearer {create_access_token(u.id)}"}
    if daten is not None:
        kopf["Content-Type"] = "application/json"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_markiert(request.app)), base_url="http://intern",
                                 timeout=60) as c:
        r = await c.request(methode, ziel, headers=kopf,
                            content=json.dumps(daten).encode() if daten is not None else None)
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items() if k.lower() in _WEITER_KOPF})


# ---------------------------------------------------------------------------------------------- Raeume
@router.get("/fahrer/{externe_id}/chats")
async def chats(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                db: Session = Depends(get_db)) -> Response:
    """„Meine Chats" wie im Web: Community-Chat, Spot-Chats, Team-Chats, DMs — je Raum Ungelesen-Zaehler und letzte
    Nachricht (`scope` = `raum` fuer die anderen Aufrufe). Verlassene Raeume fehlen."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat/rooms")


@router.get("/fahrer/{externe_id}/chats/spots")
async def chats_spots(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                      db: Session = Depends(get_db)) -> Response:
    """Alle Spot-Chats dieses Knotens mit mindestens einer sichtbaren Nachricht, neueste Aktivitaet zuerst (Auswahlliste)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat/all-spots")


@router.get("/fahrer/{externe_id}/chats/aktiv")
async def chats_aktiv(externe_id: str, request: Request, stunden: int = Query(48, ge=1, le=720),
                      limit: int = Query(3, ge=1, le=50), a: FedRestAnbieter = Depends(anbieter),
                      db: Session = Depends(get_db)) -> Response:
    """Gerade aktive Raeume (wie die Kachel im Web)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat/active?" + _q(hours=stunden, limit=limit))


# ---------------------------------------------------------------------------------------------- Lesen/Schreiben
@router.get("/fahrer/{externe_id}/chat")
async def chat_lesen(externe_id: str, request: Request, raum: str = Query(...), after: int = 0, before: int = 0,
                     limit: int = Query(30, ge=1, le=100), from_id: int = 0, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> Response:
    """Nachrichten des Raums, aelteste zuerst: ohne Cursor die neuesten `limit`; `after=<id>` neuere (Abfragen),
    `before=<id>` aeltere; `before` + `from_id` alles dazwischen (Sprung zu einem Zitat, hoechstens 500)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat?" + _q(scope=_raum(raum), after=after or None,
                                                           before=before or None, limit=limit, from_id=from_id or None))


@router.post("/fahrer/{externe_id}/chat")
async def chat_schreiben(externe_id: str, request: Request, raum: str = Query(...), a: FedRestAnbieter = Depends(anbieter),
                         db: Session = Depends(get_db)) -> Response:
    """{"text", "reply_to"?}: neue Nachricht im Raum (bzw. Antwort auf eine Nachricht desselben Raums)."""
    _f, u = _fahrer(db, a, externe_id)
    body = await _json(request)
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(422, "text fehlt")
    daten: dict = {"text": text}
    if isinstance(body.get("reply_to"), int):
        daten["reply_to"] = body["reply_to"]
    return await _als(request, u, "POST", "/api/chat?" + _q(scope=_raum(raum)), daten)


@router.api_route("/fahrer/{externe_id}/chat/nachricht/{nachricht_id}", methods=["PATCH", "DELETE"])
async def chat_nachricht(externe_id: str, nachricht_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                         db: Session = Depends(get_db)) -> Response:
    """PATCH {"text"}: eigene Nachricht bearbeiten; DELETE: eigene Nachricht loeschen (wie im Web innerhalb 1 h)."""
    _f, u = _fahrer(db, a, externe_id)
    if request.method == "DELETE":
        return await _als(request, u, "DELETE", f"/api/chat/{nachricht_id}")
    body = await _json(request)
    if not isinstance(body.get("text"), str):
        raise HTTPException(422, "text fehlt")
    return await _als(request, u, "PATCH", f"/api/chat/{nachricht_id}", {"text": body["text"]})


@router.post("/fahrer/{externe_id}/chat/nachricht/{nachricht_id}/like")
async def chat_like(externe_id: str, nachricht_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                    db: Session = Depends(get_db)) -> Response:
    """Daumen an der Nachricht umschalten (an/aus); Antwort: neuer Zustand + Anzahl."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "POST", f"/api/chat/{nachricht_id}/like")


@router.post("/fahrer/{externe_id}/chat/nachricht/{nachricht_id}/melden")
async def chat_melden(externe_id: str, nachricht_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                      db: Session = Depends(get_db)) -> Response:
    """Nachricht melden (ab einer Schwelle ausgeblendet; Moderation durch die Admins des Knotens)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "POST", f"/api/chat/{nachricht_id}/report")


# ---------------------------------------------------------------------------------------------- Zustand des Raums
@router.get("/fahrer/{externe_id}/chat/zustand")
async def chat_zustand(externe_id: str, request: Request, raum: str = Query(...), a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    """Abo (push), verlassen (left), Lesestand (last_read_id) des Fahrers in diesem Raum."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat/state?" + _q(scope=_raum(raum)))


@router.post("/fahrer/{externe_id}/chat/gelesen")
async def chat_gelesen(externe_id: str, request: Request, raum: str = Query(...), a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    """{"bis": <nachricht_id>}: Lesestand setzen (hoechste gesehene Nachricht)."""
    _f, u = _fahrer(db, a, externe_id)
    body = await _json(request)
    if not isinstance(body.get("bis"), int):
        raise HTTPException(422, "bis: Nachrichten-ID")
    return await _als(request, u, "POST", "/api/chat/read", {"scope": _raum(raum), "up_to": body["bis"]})


@router.post("/fahrer/{externe_id}/chat/abo")
async def chat_abo(externe_id: str, request: Request, raum: str = Query(...), a: FedRestAnbieter = Depends(anbieter),
                   db: Session = Depends(get_db)) -> Response:
    """{"an": true|false}: Raum abonnieren (im Web die Glocke). Abonnierte Raeume melden neue Nachrichten als
    Ereignis `chat`."""
    _f, u = _fahrer(db, a, externe_id)
    body = await _json(request)
    if not isinstance(body.get("an"), bool):
        raise HTTPException(422, "an: true oder false")
    return await _als(request, u, "POST", "/api/chat/subscribe", {"scope": _raum(raum), "on": body["an"]})


@router.post("/fahrer/{externe_id}/chat/verlassen")
async def chat_verlassen(externe_id: str, request: Request, raum: str = Query(...), a: FedRestAnbieter = Depends(anbieter),
                         db: Session = Depends(get_db)) -> Response:
    """Raum verlassen (taucht nicht mehr in …/chats auf; wer wieder schreibt oder liest, ist wieder drin — wie im Web)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "POST", "/api/chat/leave?" + _q(scope=_raum(raum)))


# ---------------------------------------------------------------------------------------------- Blockieren
@router.get("/fahrer/{externe_id}/blockiert")
async def blockiert(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                    db: Session = Depends(get_db)) -> Response:
    """Vom Fahrer blockierte Konten."""
    _f, u = _fahrer(db, a, externe_id)
    return await _als(request, u, "GET", "/api/chat/blocks")


@router.api_route("/fahrer/{externe_id}/blockiert/{user_id}", methods=["PUT", "DELETE"])
async def blockieren(externe_id: str, user_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> Response:
    """PUT = Konto blockieren (keine DMs, Kommentare, Nachrichten mehr in beide Richtungen sichtbar), DELETE = aufheben."""
    _f, u = _fahrer(db, a, externe_id)
    if request.method == "PUT":
        return await _als(request, u, "POST", "/api/chat/block", {"user_id": user_id})
    return await _als(request, u, "DELETE", f"/api/chat/block/{user_id}")


# ---------------------------------------------------------------------------------------------- Ereignis `chat`
def melden_raeume(db: Session, fahrer: dict, seit, gemeldet: set) -> int:
    """Aus rest_nachrichten._melden (gleiche Sperre, gleiches Fenster, gleiche Merkliste): neue Nachrichten in abonnierten
    Raeumen (global/spot/team) an REST-Fahrer, als Ereignis `chat`. Wie der Web-Push: nur abonniert (push) und nicht
    verlassen, Team-Chat nur aktive Mitglieder, nicht die eigenen, nichts Ausgeblendetes, nichts ueber eine Sperre."""
    from sqlalchemy import or_
    from .. import teams as T
    from ..api.chat import _blocked_between
    from .ereignisse import melden as ereignis
    from .rest_nachrichten import FedRestNachrichtGemeldet, nachricht_out
    M, St = models.ChatMessage, models.ChatRoomState
    abos: dict[str, set[int]] = {}
    for uid, scope in (db.query(St.user_id, St.scope)
                       .filter(St.user_id.in_(list(fahrer)), St.push.is_(True), St.left.isnot(True),
                               or_(*[St.scope.like(x) for x in EREIGNIS_RAEUME]))):
        abos.setdefault(scope, set()).add(uid)
    if not abos:
        return 0
    n = 0
    for m in (db.query(M).filter(M.created_at >= seit, M.scope.in_(list(abos)), M.hidden.isnot(True))
              .order_by(M.id).limit(5000)):
        empf = abos[m.scope] - {m.user_id}
        if m.scope.startswith("team:"):
            empf &= set(T.mitglieder_ids(db, int(m.scope[5:])))
        autor = db.get(models.User, m.user_id)
        if autor is None or autor.blocked or autor.hidden:
            continue
        for uid in empf:
            if (m.id, uid) in gemeldet or _blocked_between(db, uid, m.user_id):
                continue
            aid, eid = fahrer[uid]
            d = nachricht_out(db, m, "ein", "chat")
            d.pop("an_user_id", None)
            d.pop("session_id", None)
            ereignis(db, "chat", {"externe_id": eid, "raum": m.scope, **d}, anbieter_id=aid)
            db.add(FedRestNachrichtGemeldet(message_id=m.id, user_id=uid))
            gemeldet.add((m.id, uid))
            n += 1
    return n
