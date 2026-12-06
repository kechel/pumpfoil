"""Lesende Kopie am Hot-Swap-Ersatz (01.12.2026).

Jan, 01.12.2026: „der Loadbalancer soll davon nichts wissen, die PWA soll einfach genauso funktionieren".

- Ersatz:   `foil-nurlesen` (hotswap-helfer.sh nurlesen-an) laeuft nur lokal auf 127.0.0.1:8091 — eine zweite
            App-Instanz im Nur-Lese-Modus (app/nurlesen.py) auf dem Standby des Originals. foil-node reicht
            `/ersatz-lesen/api/…` und `/ersatz-lesen/media/…` dorthin durch; sonst nichts.
- Original: nennt die Adressen seiner wirksamen Ersatz-Server ueber `/api/ersatz-lesen` (nurlesen.QUELLE) und nimmt sie
            damit in die CSP auf. Web und Apps merken sie sich und schalten selbst um (docs/ERSATZ-SERVER.md).
"""
from __future__ import annotations

import logging
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from .. import nurlesen
from ..db import SessionLocal
from . import hotswap, konfig

log = logging.getLogger(__name__)

router = APIRouter(tags=["federation"])

# Was an die lesende Kopie weitergeht (Anfrage) bzw. zurueckkommt (Antwort). Kein Cookie, kein Host.
_KOPF_HIN = ("authorization", "content-type", "accept", "accept-language", "accept-encoding", "origin", "range",
             "if-none-match", "if-modified-since", "access-control-request-method", "access-control-request-headers",
             "x-refresh-token", "user-agent")
_KOPF_WEG = {"connection", "keep-alive", "transfer-encoding", "server", "date"}
_ERSATZ = {"t": 0.0, "ja": False}
_client: httpx.AsyncClient | None = None


def _bin_ersatz() -> bool:
    """Sind wir gerade wirksamer Ersatz eines Originals (60 s gemerkt)?"""
    if time.time() - _ERSATZ["t"] > 60:
        db = SessionLocal()
        try:
            _ERSATZ["ja"] = hotswap.original_partner(db) is not None
        except Exception as exc:  # noqa: BLE001
            log.info("Rolle fuer lesende Kopie nicht ermittelt: %s", exc)
            _ERSATZ["ja"] = False
        finally:
            db.close()
        _ERSATZ["t"] = time.time()
    return _ERSATZ["ja"]


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=hotswap.NURLESEN_URL, timeout=httpx.Timeout(60, connect=3),
                                    limits=httpx.Limits(max_connections=40))
    return _client


@router.api_route(hotswap.NURLESEN_PFAD + "/{pfad:path}", methods=["GET", "HEAD", "POST", "OPTIONS", "PUT", "PATCH",
                                                                    "DELETE"], include_in_schema=False)
async def durchreichen(pfad: str, request: Request):
    if not konfig.aktiv() or not pfad.startswith(("api/", "media/")) or ".." in pfad.split("/") or not _bin_ersatz():
        raise HTTPException(404, "Not Found")
    kopf = {k: v for k, v in request.headers.items() if k.lower() in _KOPF_HIN}
    if request.client:
        kopf["x-forwarded-for"] = request.client.host        # Rate-Limit der Kopie je Nutzer-IP, nicht je foil-node
    ziel = "/" + pfad + (("?" + request.url.query) if request.url.query else "")
    body = await request.body() if request.method in ("POST", "PUT", "PATCH", "DELETE") else None
    try:
        anfr = _http().build_request(request.method, ziel, headers=kopf, content=body)
        antw = await _http().send(anfr, stream=True)
    except httpx.HTTPError as exc:
        log.info("Lesende Kopie nicht erreichbar: %s", exc)
        raise HTTPException(503, "Lesende Kopie nicht erreichbar") from exc
    raus = {k: v for k, v in antw.headers.items() if k.lower() not in _KOPF_WEG}
    return StreamingResponse(antw.aiter_raw(), status_code=antw.status_code, headers=raus,
                             background=BackgroundTask(antw.aclose))


def _quelle() -> list[str]:
    db = SessionLocal()
    try:
        return hotswap.lesende_kopien(db) if konfig.aktiv() else []
    finally:
        db.close()


# Am Original: Adressliste fuer /api/ersatz-lesen + CSP. In der lesenden Kopie selbst nicht (die zeigt auf niemanden).
if not nurlesen.AKTIV:
    nurlesen.QUELLE = _quelle
