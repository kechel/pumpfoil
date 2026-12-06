"""REST: Teams fuer Anbieter-Fahrer (27.11.2026).

Jan, 27.11.2026: „team-sachen muessen auch per rest-api gehen alle". Statt jede Team-Route nachzubauen, handelt der
Anbieter ALS einer seiner Fahrer: die Anfrage geht intern (ASGI, kein Netz) an dieselben Routen wie im Web, mit einem
kurzlebigen Token dieses Fahrers. So gilt jede Regel der Team-Routen (Rollen, Freigabe, Grenzen) unveraendert, und neue
Team-Funktionen sind ohne weitere Arbeit auch per REST da.

    ANY  /fahrer/{externe_id}/teams[/<pfad>]        -> /api/teams[/<pfad>]   (anlegen, ansehen, beitreten, austreten,
                                                       Einstellungen, Logo, Mitglieder, Rollen, Events, Bestenlisten …)
    GET  /fahrer/{externe_id}/teams/{slug}/bedingung -> Team-Bedingungen (Team im Netz) lesen
    PUT  /fahrer/{externe_id}/teams/{slug}/bedingung -> Leitung: {"an": true|false} (Fassung 2: Team im Netz zeigen)
    GET  /fahrer/{externe_id}/teams/{slug}/netz      -> Stand fuer diesen Fahrer (im_netz, mitglied, zugestimmt)
    PUT  /fahrer/{externe_id}/teams/{slug}/netz      -> Zustimmung „Teamleitung bestimmt die Verteilung im Netz"
                                                       {"textfassung", "zeitpunkt"} — Register, Weg `rest`
    GET  /fahrer/{externe_id}/netz/teams[/{id}]      -> Teams anderer Knoten (Liste / Seite, mit "ich": Status)
    GET  /fahrer/{externe_id}/netz/teams/meine       -> Teams anderer Knoten, denen der Fahrer beigetreten ist
    PUT  /fahrer/{externe_id}/netz/teams/{id}/beitritt -> {"an": true|false} beitreten / austreten (Pflichttext wie
                                                       oben vorher zeigen; Register Weg `rest`)
    POST /teams/{team_id}/freigabe                   -> Betreiber: Auftritt freigeben {"ok": true} bzw. ablehnen
    GET  /event-vorschlaege                          -> Betreiber: offene Vorschlaege globaler Events (02.12.2026)
    POST /event-vorschlaege/{event_id}               -> Betreiber: annehmen/ablehnen — nur Master-Token (Recht
                                                       „Federation-Events verwalten", eventrecht.py)

Der Anbieter muss seinen Fahrern beim Beitritt den Text TEAM_NETZ_TEXT zeigen (Fassung `team-netz-2`, steht in
/info.textfassungen) und die Zustimmung per PUT …/netz melden — ohne sie steht der Fahrer nie in der Mitgliederliste im
Netz (gleiche Regel wie im Web).
"""
from __future__ import annotations

import re
from datetime import datetime

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .rest import FedRestAnbieter, _fahrer, anbieter

router = APIRouter(tags=["federation-rest"])
_FED = re.compile(r"^([^/]+)/(bedingung|netz)$")
_WEITER_KOPF = ("content-type",)


# Interne Marke (01.12.2026, Review A8): die Proxy-Anfrage laeuft durch die ganze App samt Kopflos-Middleware, die auf
# kopflosen Knoten (FED_HEADLESS=1) nur Admin-Token durchlaesst — das Fahrer-Token bekam 401. Die Marke steht im ASGI-Scope
# (nicht in einer Kopfzeile), von aussen also nicht zu setzen; Kopflos laesst damit nur die Team-Ziele durch.
INTERN_MARKE = "pumpfoil.rest_teams_intern"
INTERN_ZIELE = ("/api/teams", "/api/fed/team/", "/api/fed/teams-netz", "/api/fed/team-netz/",
                # 01.12.2026 (rest_stufen.py, Stufe 1/2 vollstaendig): Einstellungen, Profilbild, Ausruestung des Fahrers und
                # die Ansichten, die ein Web-Fahrer von Partner-Inhalten hat. Nur rest_stufen erzeugt diese Ziele (feste Pfade).
                "/api/settings", "/api/auth/me/avatar", "/api/boards", "/api/stabs", "/api/ausruestung",
                "/api/community/sessions-grouped", "/api/community/spots", "/api/community/spot-map",
                "/api/community/performance", "/api/community/foiler/", "/api/fed/foiler/", "/api/fed/session/",
                "/api/fed/spot",
                # 02.12.2026 (rest_nachrichten.py): Nachrichten im Namen des Fahrers schreiben (nur POST /api/chat?scope=…)
                "/api/chat",
                # 03.12.2026 (rest_sozial.py): Likes an Sessions dieses Knotens im Namen des Fahrers
                "/api/community/sessions/",
                # 04.12.2026 (rest_freunde.py): Freundschaften im Namen des Fahrers (hier und mit Partner-Fahrern)
                "/api/friends", "/api/fed/freund/")


def _markiert(app):
    async def inner(scope, receive, send):
        if scope.get("type") == "http":
            scope = {**scope, INTERN_MARKE: True}
        await app(scope, receive, send)
    return inner


async def _intern(request: Request, u: models.User, ziel: str, body: bytes | None = None) -> Response:
    """Anfrage als Fahrer `u` an `ziel` (Pfad mit Query) durchreichen. Antwort ohne Kopfzeilen ausser Content-Type —
    insbesondere kein erneuertes Token des Fahrers."""
    from ..security import create_access_token
    kopf = {"Authorization": f"Bearer {create_access_token(u.id)}"}
    if request.headers.get("content-type"):
        kopf["Content-Type"] = request.headers["content-type"]
    daten = await request.body() if body is None else body
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_markiert(request.app)), base_url="http://intern",
                                 timeout=120) as c:
        r = await c.request(request.method, ziel, content=daten, headers=kopf)
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items() if k.lower() in _WEITER_KOPF})


def _query(request: Request) -> str:
    return f"?{request.url.query}" if request.url.query else ""


@router.api_route("/fahrer/{externe_id}/teams", methods=["GET", "POST"])
async def teams_wurzel(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    """GET = meine Teams (/api/teams/mine), POST = Team anlegen (Fahrer wird Leitung)."""
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, ("/api/teams" if request.method == "POST" else "/api/teams/mine") + _query(request))


@router.put("/fahrer/{externe_id}/teams/{slug}/netz")
def team_netz_rest(externe_id: str, slug: str, body: dict = Body(default={}), a: FedRestAnbieter = Depends(anbieter),
                   db: Session = Depends(get_db)) -> dict:
    """Zustimmung des Fahrers (beim Anbieter gezeigt): Register mit Weg `rest`, Anbieter, Textfassung, Zeitpunkt."""
    from . import abgleich, ausgabe, fedweit
    from .api import _team_per_slug
    from .register import FASSUNGEN
    _f, u = _fahrer(db, a, externe_id)
    t = _team_per_slug(db, slug)
    fassung = str(body.get("textfassung") or "")[:80]
    if fassung and fassung != FASSUNGEN["team_netz"]:
        raise HTTPException(409, f"textfassung veraltet, aktuell {FASSUNGEN['team_netz']}")
    zp = body.get("zeitpunkt")
    try:
        zp = datetime.fromisoformat(str(zp).replace("Z", "+00:00")).isoformat() if zp else None
    except ValueError:
        raise HTTPException(400, "zeitpunkt: ISO-8601")
    fedweit.mitglied_netz_zustimmen(db, t.id, u.id, weg="rest",
                                    extra={"anbieter": a.name, **({"beim_anbieter": zp} if zp else {})})
    db.commit()
    try:
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    except Exception:  # noqa: BLE001 — der naechste Takt holt es nach
        db.rollback()
    m = db.query(models.TeamMitglied).filter_by(team_id=t.id, user_id=u.id).first()
    return {"im_netz": t.id in fedweit.team_netz_teams(db), "mitglied": bool(m and m.status == "aktiv"),
            "zugestimmt": bool(m and (t.id, u.id) in fedweit.mitglied_zustimmungen(db))}


@router.api_route("/fahrer/{externe_id}/teams/{pfad:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def teams_weiter(externe_id: str, pfad: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    _f, u = _fahrer(db, a, externe_id)
    if ".." in pfad or pfad.startswith("/"):
        raise HTTPException(400, "pfad")
    m = _FED.match(pfad)
    ziel = f"/api/fed/team/{pfad}" if m else f"/api/teams/{pfad}"
    return await _intern(request, u, ziel + _query(request))


@router.get("/fahrer/{externe_id}/netz/teams")
async def netz_teams(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> Response:
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, "/api/fed/teams-netz")


@router.get("/fahrer/{externe_id}/netz/teams/meine")
async def netz_teams_meine(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                           db: Session = Depends(get_db)) -> Response:
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, "/api/fed/teams-netz/meine")


@router.put("/fahrer/{externe_id}/netz/teams/{fid}/beitritt")
def netz_team_beitritt(externe_id: str, fid: int, body: dict = Body(...), a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> dict:
    """Beitritt zu einem Team eines anderen Knotens — der Anbieter hat den Pflichttext gezeigt (Weg `rest`)."""
    from . import teams_beitritt
    from .register import FASSUNGEN
    _f, u = _fahrer(db, a, externe_id)
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    fassung = str(body.get("textfassung") or "")[:80]
    if body["an"] and fassung and fassung != FASSUNGEN["team_netz"]:
        raise HTTPException(409, f"textfassung veraltet, aktuell {FASSUNGEN['team_netz']}")
    return teams_beitritt.setzen(db, u, fid, body["an"], weg="rest", extra={"anbieter": a.name})


@router.get("/fahrer/{externe_id}/netz/teams/{fid}")
async def netz_team(externe_id: str, fid: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                    db: Session = Depends(get_db)) -> Response:
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, f"/api/fed/team-netz/{fid}")


@router.post("/teams/{team_id}/freigabe")
def team_freigabe(team_id: int, body: dict = Body(...), a: FedRestAnbieter = Depends(anbieter),
                  db: Session = Depends(get_db)) -> dict:
    """Betreiber (REST = derselbe Betreiber wie der Knoten, Memory federation-rest-gleicher-betreiber): Auftritt eines
    Teams freigeben oder ablehnen — wie Admin › Teams."""
    from ..api.teams import FreigabeIn, admin_entscheiden
    if not isinstance(body.get("ok"), bool):
        raise HTTPException(400, "ok (true/false) fehlt")
    return admin_entscheiden(team_id, FreigabeIn(ok=body["ok"], notiz=body.get("notiz")), None, db)


# ------------------------------------------------------------- Event-Vorschlaege (02.12.2026, „REST-Erweiterungen")
# Events selbst legt der Anbieter ALS Fahrer an (Team-Proxy oben: POST/PUT/DELETE /fahrer/{id}/teams/{slug}/events…,
# Vorschlag als globales Event: POST …/events/{event_id}/vorschlag). Entschieden wird wie im Admin-Bereich; das braucht
# das Recht „Federation-Events verwalten" (eventrecht.py) — ueber REST hat es nur der Master-Token (= Knoten-Inhaber).

@router.get("/event-vorschlaege")
def event_vorschlaege(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> list[dict]:
    """Betreiber: vorgeschlagene globale Events, aeltester zuerst (wie Admin › Teams › Event-Vorschlaege)."""
    from ..api.teams import admin_event_vorschlaege
    return admin_event_vorschlaege(None, db)


@router.post("/event-vorschlaege/{event_id}")
def event_vorschlag_entscheiden(event_id: int, body: dict = Body(...), a: FedRestAnbieter = Depends(anbieter),
                                db: Session = Depends(get_db)) -> dict:
    """{"annehmen": true, "fed_weit": true, "team_wertung_n"?, "notiz"?} bzw. {"annehmen": false, "notiz"}. Annehmen
    macht das Event global (mit `fed_weit` federationsweit, Vorgabe ja) — nur mit dem Master-Token (403
    `fed_events_recht` sonst). Entscheider im Event ist der Knoten-Inhaber."""
    from types import SimpleNamespace
    from ..api.teams import VorschlagEntscheidungIn, admin_event_vorschlag_entscheiden
    from . import eventrecht
    from .rest import MASTER_ANBIETER
    if not isinstance(body.get("annehmen"), bool):
        raise HTTPException(400, "annehmen (true/false) fehlt")
    if a.name != MASTER_ANBIETER:
        raise HTTPException(403, "fed_events_recht")
    try:
        daten = VorschlagEntscheidungIn(**{k: body[k] for k in ("annehmen", "notiz", "team_wertung_n", "fed_weit") if k in body})
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:300])
    wer = eventrecht.inhaber(db) or SimpleNamespace(id=None, is_admin=False)
    if daten.annehmen and getattr(wer, "id", None) is None:
        raise HTTPException(409, "kein Knoten-Inhaber (Admin) angelegt")
    return admin_event_vorschlag_entscheiden(event_id, daten, wer, db)
