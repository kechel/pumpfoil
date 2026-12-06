"""REST: Freundschaften im Namen des Fahrers — wie im Web (04.12.2026).

Jan: Freunde auch per REST, damit eine Plattform die Bestenlisten ihrer Fahrer auf deren Freunde filtern kann
(`/bestenlisten?fahrer=…&freunde=true`, und `listen.freunde` unter Platz 10) — „ohne alle preiszugeben".

Weg wie rest_sozial: jede Anfrage geht ALS dieser Fahrer an dieselbe Web-Route (rest_teams._intern), mit denselben Regeln
(ab 16 fuer Fahrer anderer Server, Tageslimit fuer Anfragen, Ablehnen still, Sperre nach Ablehnung).
Ziel `{ziel}`: Zahl = Fahrer DIESES Knotens (`user_id` aus Bestenlisten/Feed), `p<zahl>` = Partner-Fahrer (`fid` aus der
Personensuche, Feed, Bestenlisten der Netz-Ansichten).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from .rest import FedRestAnbieter, _fahrer, anbieter
from .rest_teams import _WEITER_KOPF, _intern, _markiert

router = APIRouter(tags=["federation-rest"])
AKTIONEN = {"anfragen": ("POST", "request"), "annehmen": ("POST", "accept"), "ablehnen": ("POST", "decline"),
            "beenden": ("DELETE", "")}


@router.get("/fahrer/{externe_id}/freunde")
async def freunde_liste(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                        db: Session = Depends(get_db)) -> Response:
    """Freunde, Anfragen an den Fahrer (`eingehend`), seine offenen Anfragen (`ausgehend`), wer gerade pumpt (`aktiv`)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, "/api/friends")


async def _rufen(request: Request, u, methode: str, ziel: str) -> Response:
    import httpx
    from ..security import create_access_token
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_markiert(request.app)), base_url="http://intern",
                                 timeout=60) as c:
        r = await c.request(methode, ziel, headers={"Authorization": f"Bearer {create_access_token(u.id)}"})
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items() if k.lower() in _WEITER_KOPF})


@router.post("/fahrer/{externe_id}/freunde/{ziel}/{aktion}")
async def freund_handeln(externe_id: str, ziel: str, aktion: str, request: Request,
                         a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> Response:
    """anfragen | annehmen | ablehnen | beenden (beenden zieht auch die eigene offene Anfrage zurueck)."""
    _f, u = _fahrer(db, a, externe_id)
    if aktion not in AKTIONEN:
        raise HTTPException(400, "aktion: " + " | ".join(AKTIONEN))
    if ziel.startswith("p") and ziel[1:].isdigit():
        return await _rufen(request, u, "POST", f"/api/fed/freund/{int(ziel[1:])}/{aktion}")
    if not ziel.isdigit():
        raise HTTPException(400, "ziel: Zahl (Fahrer dieses Knotens) oder p<zahl> (Partner-Fahrer)")
    if int(ziel) == u.id:
        raise HTTPException(400, "nicht mit sich selbst")
    methode, pfad = AKTIONEN[aktion]
    return await _rufen(request, u, methode, f"/api/friends/{int(ziel)}" + (f"/{pfad}" if pfad else ""))
