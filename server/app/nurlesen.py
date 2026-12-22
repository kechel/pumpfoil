"""Nur-Lese-Modus (`FOIL_NUR_LESEN=1`, 01.12.2026): der Server zeigt eine Kopie der Daten, aendert aber nichts.

Gedacht fuer eine lesende Instanz auf einer Datenbank-Kopie (z. B. einem Postgres-Standby, der ohnehin keine
Schreibzugriffe annimmt), die die Apps und die Web-App nutzen, solange der Hauptserver nicht erreichbar ist
(docs/ERSATZ-SERVER.md). Jan: „Logins gehen, aber halt keinerlei Aenderungen mit dem Read-only-Hinweis, also auch
keine Likes, Kommentare, Chats".

- Schreibende Aufrufe (POST/PUT/PATCH/DELETE) bekommen 503 `{"nur_lesen": true}` — ausser der Anmeldung mit Passwort.
  Anmeldungen ueber Google/Facebook/Apple gehen nicht (die Anbieter leiten nur auf die eingetragene Adresse zurueck).
- Die Datenbank-Sitzung schickt keine Aenderungen ab: `commit` verwirft, `flush` tut nichts. Nebenbei-Schreiben beim
  Lesen („zuletzt gesehen", Zaehler) faellt so still weg, statt die Seite abzubrechen.
- Anmelden koennen sich nur Admins (Jan, 22.12.2026); wer schon angemeldet ist, liest bei einem Ausfall des Hauptservers
  weiter (die Anmeldung des Hauptservers gilt hier).
- `/fed/…` antwortet 404: die Kopie traegt die Identitaet des Hauptservers und darf im Netz nie fuer ihn sprechen.
- `/ersatz-lesen/api|media/…` = dieselben Pfade ohne Vorsatz (Adresse, die Web und Apps sich gemerkt haben).
- Rate-Limit im Speicher (ratelimit.py), keine Hintergrundarbeit, keine Migrationen beim Start (main.py lifespan).
- Jede Antwort traegt `X-Nur-Lesen: <Stand der Kopie, ISO>` und CORS fuer die Herkunft des Hauptservers
  (`FOIL_NUR_LESEN_HERKUNFT`, sonst BASE_URL), damit die Web-App die Kopie ueber ihren Service Worker nutzen kann.
"""
from __future__ import annotations

import logging
import os
import time

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

AKTIV = os.environ.get("FOIL_NUR_LESEN") == "1"
_SCHREIBEND = {"POST", "PUT", "PATCH", "DELETE"}
# Was trotzdem durchgeht: Anmelden mit Passwort (prueft nur und stellt ein Token aus; schreibt nichts, was zaehlt).
_ERLAUBT = {("POST", "/api/auth/login")}
_VORSATZ = "/ersatz-lesen"
_GESPERRT_GET = ("/api/auth/oauth",)          # Anbieter-Anmeldung: Rueckleitung + Konto anlegen gehen hier nicht
_MELDUNG = "Gerade nur lesend: der Hauptserver ist nicht erreichbar. Aenderungen gehen wieder, sobald er zurueck ist."


def herkunft() -> str:
    from .config import get_settings
    return (os.environ.get("FOIL_NUR_LESEN_HERKUNFT") or get_settings().base_url or "").rstrip("/")


class NurLeseSession(Session):
    """Sitzung, die nichts abschickt: Aenderungen bleiben im Speicher und werden am Ende verworfen."""

    def commit(self) -> None:  # noqa: D401
        self.rollback()

    def flush(self, objects=None) -> None:  # noqa: D401
        return None


def sitzung_einrichten(sessionmaker_) -> None:
    # configure(class_=…) wirkt nicht nachtraeglich (sessionmaker baut seine Klasse beim Anlegen) — direkt ersetzen
    sessionmaker_.class_ = type("NurLeseSession", (NurLeseSession,), {})
    log.warning("Nur-Lese-Modus aktiv: Datenbank-Aenderungen werden verworfen")


_STAND = {"t": 0.0, "wert": ""}


def stand() -> str:
    """Zeitpunkt der zuletzt eingespielten Aenderung der Kopie (Postgres-Standby), hoechstens alle 30 s abgefragt."""
    if time.time() - _STAND["t"] < 30:
        return _STAND["wert"]
    _STAND["t"] = time.time()
    try:
        from .db import engine
        with engine.connect() as c:
            v = c.execute(text("select pg_last_xact_replay_timestamp()")).scalar()
        _STAND["wert"] = v.isoformat() if v is not None else ""
    except Exception as exc:  # noqa: BLE001
        log.info("Stand der Kopie unbekannt: %s", exc)
    return _STAND["wert"]


def _cors(resp: Response, request: Request) -> Response:
    h = herkunft()
    if h and request.headers.get("origin") == h:
        resp.headers["Access-Control-Allow-Origin"] = h
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Expose-Headers"] = "X-Nur-Lesen, X-Nur-Lesen-Von, X-Refresh-Token"
    return resp


class OhneVorsatz:
    """Aeusserste Schicht der Kopie: `/ersatz-lesen/api|media/…` -> `/api|media/…`, BEVOR irgendeine andere Schicht den Pfad sieht —
    sonst griffen Filter, die auf den Pfad schauen (z. B. HeimatFilter), mit Vorsatz nicht (Security-Review 22.12.2026)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        p = scope.get("path", "")
        if scope.get("type") == "http" and p.startswith((_VORSATZ + "/api/", _VORSATZ + "/media/")):
            scope = dict(scope, path=p[len(_VORSATZ):], raw_path=(scope.get("raw_path") or p.encode())[len(_VORSATZ):])
        await self.app(scope, receive, send)


async def middleware(request: Request, call_next):
    pfad, methode = request.scope["path"], request.method.upper()
    if pfad.startswith((_VORSATZ + "/api/", _VORSATZ + "/media/")):
        pfad = pfad[len(_VORSATZ):]
        request.scope["path"], request.scope["raw_path"] = pfad, request.scope["raw_path"][len(_VORSATZ):]
    if pfad == "/fed" or pfad.startswith("/fed/"):
        resp = JSONResponse({"detail": "Not Found"}, status_code=404)
    elif methode == "OPTIONS":
        resp = Response(status_code=204)
        resp.headers["Access-Control-Allow-Methods"] = "GET, HEAD, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = request.headers.get(
            "access-control-request-headers", "Authorization, Content-Type, X-Device-Token")
        resp.headers["Access-Control-Max-Age"] = "600"
    elif (methode in _SCHREIBEND and (methode, pfad) not in _ERLAUBT) or pfad.startswith(_GESPERRT_GET):
        resp = JSONResponse({"nur_lesen": True, "detail": _MELDUNG}, status_code=503)
    else:
        resp = await call_next(request)
    resp.headers["X-Nur-Lesen"] = stand() or "1"
    resp.headers["X-Nur-Lesen-Von"] = herkunft().split("://", 1)[-1]
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"          # dieselben Inhalte wie der Hauptserver
    return _cors(resp, request)


# ------------------------------------------------------------------ Adressen lesender Kopien (fuer Web und Apps)
# Woher die Liste kommt, entscheidet eine Erweiterung (z. B. ein Ersatz-Server mit Datenbank-Kopie): sie setzt
# `QUELLE` auf eine Funktion () -> ["https://…/pfad", …]. Ohne Erweiterung bleibt die Liste leer — dann aendert sich
# fuer Web und Apps nichts.
QUELLE = None
_LISTE = {"t": 0.0, "wert": []}


def lesende_kopien() -> list[str]:
    if QUELLE is None:
        return []
    if time.time() - _LISTE["t"] > 300:
        try:
            _LISTE["wert"] = [str(u).rstrip("/") for u in (QUELLE() or []) if str(u).startswith("https://")][:3]
        except Exception as exc:  # noqa: BLE001
            log.info("Lesende Kopien nicht ermittelt: %s", exc)
            _LISTE["wert"] = []
        _LISTE["t"] = time.time()
    return _LISTE["wert"]


def csp_herkuenfte() -> str:
    """Herkuenfte der lesenden Kopien fuer connect-src (der Service Worker holt dort, wenn der Hauptserver fehlt)."""
    from urllib.parse import urlsplit
    h = []
    for u in lesende_kopien():
        t = urlsplit(u)
        if t.scheme == "https" and t.netloc:
            h.append(f"https://{t.netloc}")
    return " ".join(sorted(set(h)))
