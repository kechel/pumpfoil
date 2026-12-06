"""Knotenuebergreifende Uhren-Kopplung (Jan 20.11.2026; KONZEPT Abschnitt I).

Jan: „die uhren-apps sollten … nach start _immer_ nur den pairing code in einer neutralen farbe anzeigen und die gesamte
funktionalitaet erst _nach_ dem pairing freigeschaltet werden … dafuer waere es 'verkaufbar'".

Ablauf (W = Knoten, bei dem die Uhr wartet; H = Heimat des Fahrers; W == H ist der Normalfall eines einzelnen Knotens):

  1. Uhr  -> W  POST /api/fed/uhr/init {label, platform, geheim_hash}
                -> {code "ABC234", nr 3, anzeige "ABC234-3", claim_token}. `geheim_hash` = sha256(hex) eines Zufalls, den
                nur die Uhr kennt — damit kann W (oder wer W's Datenbank liest) das Token bei H nicht selbst abholen.
  2. Fahrer gibt "ABC234-3" bei H ein: Web (POST /api/fed/uhr/koppeln) oder REST (POST …/fahrer/{id}/uhr).
       nr == eigene: wie das bisherige pair-claim (W == H).
       sonst: H -> W signiert POST /fed/v1/uhr/anspruch {code, heimat, abhol} — W nimmt das nur von Instanzen der
       Knotenliste an (Schluessel: Partner-Eintrag, sonst Serverliste, sonst /fed/v1/info) und antwortet
       {label, platform, geheim_hash}. H legt das Geraet an (Token noch unbenutzbar) und merkt sich abhol + geheim_hash.
  3. Uhr  -> W  GET /api/fed/uhr/poll?claim_token=…
                -> {heimat: {nr, id}, device_token} (W == H) oder {heimat: {nr, id}, abhol} (fremde Heimat).
                Die Uhr nimmt die Heimat NUR an, wenn sie in ihrer eingebauten Liste steht, und nimmt die Adresse aus
                dieser Liste — W kann sie also nicht auf einen fremden Server umlenken.
  4. Uhr  -> H  POST /api/fed/uhr/abholen {abhol, geheim} -> {device_token, heimat, auftritt}. Erst hier entsteht das
                echte Token (H speichert nur den Hash), einmalig, 15 min.
  5. Danach spricht die Uhr nur mit H (Uploads, /api/devices/config, Layouts); GET /api/fed/uhr/auftritt = Name + Farbe.

W sieht nie das Token, H nie den Code-Klartext einer fremden Uhr ausser dem eingegebenen. Alte Community-Uhren sind
nicht betroffen: sie nutzen weiter /api/devices/pair-init (6 Zeichen ohne Kennziffer = W == H).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base, get_db
from . import konfig

log = logging.getLogger(__name__)
TTL = timedelta(minutes=15)
_LISTE = Path(__file__).with_name("uhr_knoten.json")
_ANSPRUCH_VERSUCHE: dict[str, list[float]] = {}      # Heimat -> Zeitpunkte falscher Codes (W, je Prozess)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# ------------------------------------------------------------------------------------------------------- Tabellen
class FedUhrWarten(Base):
    """Auf W: eine wartende Federation-Uhr (zum DevicePairing) und — nach dem Anspruch — ihre Heimat."""
    __tablename__ = "fed_uhr_warten"
    pairing_id: Mapped[int] = mapped_column(ForeignKey("device_pairings.id", ondelete="CASCADE"), primary_key=True)
    geheim_hash: Mapped[str] = mapped_column(String(64))
    heimat: Mapped[str | None] = mapped_column(String(120), nullable=True)
    abhol: Mapped[str | None] = mapped_column(String(80), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedUhrAbholung(Base):
    """Auf H: ein angelegtes Geraet, dessen Token die Uhr noch abholen muss (abhol nur als Hash)."""
    __tablename__ = "fed_uhr_abholung"
    abhol_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("device_tokens.id", ondelete="CASCADE"))
    geheim_hash: Mapped[str] = mapped_column(String(64))
    warte_knoten: Mapped[str] = mapped_column(String(120))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    abgeholt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ------------------------------------------------------------------------------------------------------- Knotenliste
def knoten() -> list[dict]:
    """[{nr, id, url}] — eingebaute Liste (oder FED_UHR_KNOTEN_DATEI); Eintraege der signierten Serverliste mit `nr`
    ersetzen gleichnamige bzw. gleich nummerierte."""
    pfad = Path(os.environ.get("FED_UHR_KNOTEN_DATEI") or _LISTE)
    try:
        liste = [dict(k) for k in json.loads(pfad.read_text())["knoten"]]
    except (OSError, ValueError, KeyError):
        liste = []
    from . import serverliste
    sl = serverliste.aktuell() or {}
    for s in sl.get("server") or []:
        if isinstance(s.get("nr"), int) and s.get("id") and s.get("url"):
            liste = [k for k in liste if k["nr"] != s["nr"] and k["id"] != s["id"]]
            liste.append({"nr": s["nr"], "id": s["id"], "url": s["url"]})
    return sorted(({"nr": int(k["nr"]), "id": str(k["id"]).lower(), "url": str(k["url"]).rstrip("/")} for k in liste),
                  key=lambda k: k["nr"])


def knoten_nr(nr: int) -> dict | None:
    return next((k for k in knoten() if k["nr"] == nr), None)


def knoten_id(instanz: str) -> dict | None:
    return next((k for k in knoten() if k["id"] == (instanz or "").lower()), None)


def eigene_nr() -> int | None:
    k = knoten_id(konfig.instanz())
    return k["nr"] if k else None


def code_zerlegen(eingabe: str) -> tuple[str, int | None]:
    """'abc234-3' / 'ABC234 3' / 'ABC2343' -> ('ABC234', 3); 6 Zeichen ohne Ziffer dahinter -> (code, None)."""
    s = re.sub(r"[\s\-_.·]", "", (eingabe or "").upper())
    if len(s) < 6:
        raise HTTPException(400, "Ungültiger oder abgelaufener Code")
    code, rest = s[:6], s[6:]
    if rest and not rest.isdigit():
        raise HTTPException(400, "Ungültiger oder abgelaufener Code")
    return code, (int(rest) if rest else None)


def anzeige(code: str, nr: int) -> str:
    return f"{code}-{nr}"


# ------------------------------------------------------------------------------------------------------- 1. Uhr wartet (W)
def init(db: Session, label: str | None, platform: str | None, geheim_hash: str) -> dict:
    from ..security import new_pairing_code, new_token
    nr = eigene_nr()
    if nr is None:
        raise HTTPException(503, "Dieser Knoten steht nicht in der Knotenliste der Uhren")
    if not re.fullmatch(r"[0-9a-f]{64}", geheim_hash or ""):
        raise HTTPException(400, "geheim_hash: sha256 hex")
    for _ in range(10):
        code = new_pairing_code()
        if not db.query(models.DevicePairing).filter_by(code=code).first():
            break
    else:
        raise HTTPException(500, "Could not allocate code")
    p = models.DevicePairing(code=code, claim_token=new_token(), expires_at=_jetzt() + TTL,
                             label=(label or "")[:120] or None, platform=(platform or "")[:16] or None)
    db.add(p)
    db.flush()
    db.add(FedUhrWarten(pairing_id=p.id, geheim_hash=geheim_hash))
    db.commit()
    return {"code": code, "nr": nr, "anzeige": anzeige(code, nr), "claim_token": p.claim_token,
            "expires_at": p.expires_at.isoformat(), "gueltig_s": int(TTL.total_seconds())}


def poll(db: Session, claim_token: str) -> dict:
    p = db.query(models.DevicePairing).filter_by(claim_token=claim_token).first()
    if p is None or _aware(p.expires_at) < _jetzt():
        raise HTTPException(404, "Pairing nicht gefunden/abgelaufen")
    w = db.get(FedUhrWarten, p.id)
    if p.device_token is not None:              # hier eingeloest (W == H): Abholen wie pair-poll (setzt last_seen usw.)
        from ..api.devices import pair_poll
        tok = pair_poll(claim_token=claim_token, db=db).device_token
        k = knoten_id(konfig.instanz()) or {}
        return {"fertig": True, "heimat": {"nr": k.get("nr"), "id": konfig.instanz()}, "device_token": tok}
    if w is not None and w.heimat:
        k = knoten_id(w.heimat) or {}
        return {"fertig": True, "heimat": {"nr": k.get("nr"), "id": w.heimat}, "abhol": w.abhol}
    return {"fertig": False}


# ------------------------------------------------------------------------------------------------------- 2. Heimat koppelt (H)
def koppeln(db: Session, user: models.User, eingabe: str) -> dict:
    """Web und REST: Code mit Kennziffer einloesen. Rueckgabe wie /api/devices/pair-claim (die Weboberflaeche wartet
    danach per /pair-confirmed/{device_id}, bis die Uhr abgeholt hat)."""
    # 01.12.2026 (Review A12): Gaeste koppeln keine Uhr (Aufnahmen gehoeren an die Heimat). Die Middleware GastSperre
    # deckt nur den Web-Weg ab; hier zusaetzlich fuer REST (…/fahrer/{id}/uhr) und jeden weiteren Aufrufer.
    from . import anmeldung, weiterleitung
    if anmeldung.ist_gast(db, user) and not weiterleitung.gast_darf_aufnehmen(db, user.id):
        h = anmeldung.gast_heimat(db, user) or {}
        raise HTTPException(403, f"Gast-Konto: Uhren bitte bei deiner Heimat {h.get('heimat') or ''} koppeln")
    code, nr = code_zerlegen(eingabe)
    if nr is None or nr == eigene_nr():         # W == H: das bisherige pair-claim (zaehlt selbst die Versuche)
        from ..api.devices import pair_claim
        from ..schemas import PairClaimIn
        return pair_claim(PairClaimIn(code=code), user=user, db=db, _rl=None)
    from ..ratelimit import enforce_user_tiers
    enforce_user_tiers(db, user.id, [(10, 900), (20, 3600)], "pair-claim",
                       "Zu viele Versuche. Bitte kurz warten und erneut versuchen.")
    ziel = knoten_nr(nr)
    if ziel is None:
        raise HTTPException(400, "Unbekannte Kennziffer hinter dem Code")
    from . import serverliste
    if serverliste.gesperrt(ziel["id"]):
        raise HTTPException(400, "Ungültiger oder abgelaufener Code")
    abhol = secrets.token_urlsafe(24)
    pfad = "/fed/v1/uhr/anspruch"
    body = json.dumps({"code": code, "heimat": konfig.instanz(), "abhol": abhol}).encode()
    try:
        r = _an_knoten(ziel, "POST", pfad, body)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Knoten {ziel['id']} nicht erreichbar ({type(exc).__name__})")
    if r.status_code == 404 or r.status_code == 400:
        raise HTTPException(400, "Ungültiger oder abgelaufener Code")
    if r.status_code != 200:
        raise HTTPException(502, f"Knoten {ziel['id']}: HTTP {r.status_code}")
    a = r.json()
    if not re.fullmatch(r"[0-9a-f]{64}", str(a.get("geheim_hash") or "")):
        raise HTTPException(502, "Antwort des Knotens unvollstaendig")
    from ..api.devices import _gps_only_wenn_speicherarm
    from ..security import new_token, token_hash
    d = models.DeviceToken(token=token_hash(new_token()),           # unbenutzbar, bis die Uhr abholt (4.)
                           user_id=user.id, label=(a.get("label") or "Garmin")[:120],
                           platform=(a.get("platform") or None))
    db.add(d)
    db.flush()
    _gps_only_wenn_speicherarm(db, d)
    db.add(FedUhrAbholung(abhol_hash=_sha(abhol), device_id=d.id, geheim_hash=a["geheim_hash"],
                          warte_knoten=ziel["id"], expires_at=_jetzt() + TTL))
    db.commit()
    log.info("Uhren-Kopplung: Geraet #%s (Nutzer %s) wartet bei %s", d.id, user.id, ziel["id"])
    return {"ok": True, "label": d.label, "platform": d.platform, "device_id": d.id, "warte_knoten": ziel["id"]}


def _an_knoten(ziel: dict, methode: str, pfad: str, body: bytes) -> httpx.Response:
    from . import signatur
    from .modelle import FedPartner
    from ..db import SessionLocal
    with SessionLocal() as s:
        p = s.query(FedPartner).filter_by(instanz=ziel["id"]).first()
        basis = ((p.abruf_url or p.basis_url) if p is not None else ziel["url"]).rstrip("/")
    h = signatur.kopfzeilen(methode, pfad, body, mit_nonce=True, an=ziel["id"])
    h["Content-Type"] = "application/json"
    return httpx.request(methode, basis + pfad, content=body, headers=h, timeout=15)


# ------------------------------------------------------------------------------------------------------- Anspruch (W)
def _schluessel_der_heimat(db: Session, instanz: str) -> str | None:
    from . import serverliste
    from .modelle import FedPartner
    gepinnt = serverliste.schluessel_von(instanz)
    if gepinnt:
        return gepinnt
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    if p is not None and p.schluessel:
        return p.schluessel
    k = knoten_id(instanz)
    try:
        r = httpx.get(k["url"] + "/fed/v1/info", timeout=10)
        d = r.json()
        return d.get("schluessel") if d.get("instanz") == instanz else None
    except Exception:  # noqa: BLE001
        return None


def anspruch_pruefen(db: Session, headers: dict, pfad: str, body: bytes) -> str:
    """Signatur einer Heimat pruefen, die hier kein Partner sein muss — aber in der Knotenliste stehen."""
    import base64
    from cryptography.exceptions import InvalidSignature
    from . import serverliste, signatur
    absender = (headers.get("fed-instanz") or "").lower()
    if knoten_id(absender) is None or absender == konfig.instanz():
        raise HTTPException(403, "Heimat steht nicht in der Knotenliste")
    if serverliste.gesperrt(absender):
        raise HTTPException(403, "Instanz steht auf der Sperrliste")
    datum = headers.get("fed-datum") or ""
    try:
        t = datetime.strptime(datum, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(401, "Fed-Datum fehlt oder falsch")
    if abs(_jetzt() - t) > signatur.MAX_ABWEICHUNG:
        raise HTTPException(401, "Fed-Datum ausserhalb von 5 Minuten")
    k = _schluessel_der_heimat(db, absender)
    if not k:
        raise HTTPException(403, "Schluessel der Heimat unbekannt")
    sig = headers.get("fed-signatur") or ""
    try:
        konfig.lade_oeffentlich(k).verify(base64.b64decode(sig),
                                          signatur.text_eingang(headers, "POST", pfad, datum, body))
    except (InvalidSignature, ValueError):
        raise HTTPException(401, "Signatur ungueltig")
    if signatur._schon_gesehen(db, sig):
        raise HTTPException(409, "Anfrage schon verarbeitet (Wiederholung)")
    return absender


def anspruch(db: Session, heimat: str, daten: dict) -> dict:
    jetzt = time.monotonic()
    falsch = [t for t in _ANSPRUCH_VERSUCHE.get(heimat, []) if jetzt - t < 900]
    if len(falsch) >= 30:
        raise HTTPException(429, "Zu viele falsche Codes")
    code = str(daten.get("code") or "").upper()[:16]
    abhol = str(daten.get("abhol") or "")[:80]
    if daten.get("heimat") != heimat or len(abhol) < 20:
        raise HTTPException(400, "heimat/abhol")
    p = db.query(models.DevicePairing).filter_by(code=code).first()
    w = db.get(FedUhrWarten, p.id) if p is not None else None
    if p is None or w is None or _aware(p.expires_at) < _jetzt() or p.device_token is not None or w.heimat:
        _ANSPRUCH_VERSUCHE[heimat] = falsch + [jetzt]
        raise HTTPException(404, "Ungültiger oder abgelaufener Code")
    w.heimat, w.abhol = heimat, abhol
    db.commit()
    log.info("Uhren-Kopplung: Code beansprucht von %s", heimat)
    return {"label": p.label, "platform": p.platform, "geheim_hash": w.geheim_hash}


# ------------------------------------------------------------------------------------------------------- 4. Abholen (H)
def abholen(db: Session, abhol: str, geheim: str) -> dict:
    from ..security import new_token, token_hash
    a = db.get(FedUhrAbholung, _sha(abhol or ""))
    if a is None or a.abgeholt_at is not None or _aware(a.expires_at) < _jetzt() or _sha(geheim or "") != a.geheim_hash:
        raise HTTPException(404, "Abholung nicht gefunden/abgelaufen")
    d = db.get(models.DeviceToken, a.device_id)
    if d is None or d.revoked_at is not None:
        raise HTTPException(404, "Abholung nicht gefunden/abgelaufen")
    roh = new_token()
    d.token = token_hash(roh)
    d.last_seen_at = _jetzt()                                   # Website: „verbunden" (pair-confirmed)
    a.abgeholt_at = _jetzt()
    db.add(models.DeviceContact(device_id=d.id, user_id=d.user_id, kind="pair"))
    db.commit()
    k = knoten_id(konfig.instanz()) or {}
    return {"device_token": roh, "user_id": d.user_id,
            "heimat": {"nr": k.get("nr"), "id": konfig.instanz(), "url": k.get("url") or konfig.basis_url()},
            "auftritt": auftritt_fuer_uhr(db)}


def auftritt_fuer_uhr(db: Session) -> dict:
    """Was eine Uhr vom Auftritt braucht: Name und Akzentfarbe als 0xRRGGBB (Garmin-Graphics.COLOR_*-Format)."""
    from .auftritt import _lesen
    d = _lesen(db, "design", {}) or {}
    akzent = (d.get("akzent") or {})
    farbe = None
    for stufe in ("400", "500", "300"):
        try:
            r, g, b = (int(x) for x in str(akzent.get(stufe) or "").split())
            farbe = (r << 16) | (g << 8) | b
            break
        except ValueError:
            continue
    return {"name": (_lesen(db, "name", "") or konfig.instanz())[:30], "akzent": farbe if farbe is not None else 0x22D3EE}


def aufraeumen(db: Session) -> None:
    grenze = _jetzt() - timedelta(days=1)
    db.query(FedUhrAbholung).filter(FedUhrAbholung.expires_at < grenze).delete(synchronize_session=False)
    db.commit()


# ------------------------------------------------------------------------------------------------------- Routen
router = APIRouter(prefix="/uhr")
fed_router = APIRouter(prefix="/uhr")


def _rl(n: int, s: int, name: str):
    from ..ratelimit import rate_limit
    return rate_limit(n, s, name)


@router.get("/knoten")
def route_knoten() -> dict:
    return {"knoten": knoten(), "eigen": eigene_nr()}


@router.post("/init")
def route_init(body: dict = Body(default={}), db: Session = Depends(get_db),
               _r: None = Depends(_rl(20, 300, "pair_init"))) -> dict:
    return init(db, body.get("label"), body.get("platform"), str(body.get("geheim_hash") or ""))


@router.get("/poll")
def route_poll(claim_token: str, db: Session = Depends(get_db)) -> dict:
    return poll(db, claim_token)


def _user_dep():
    from ..api.deps import current_user
    return current_user


@router.post("/koppeln")
def route_koppeln(body: dict = Body(...), user: models.User = Depends(_user_dep()), db: Session = Depends(get_db),
                  _r: None = Depends(_rl(30, 900, "pair-claim-ip"))) -> dict:
    return koppeln(db, user, str(body.get("code") or ""))


@router.post("/abholen")
def route_abholen(body: dict = Body(...), db: Session = Depends(get_db),
                  _r: None = Depends(_rl(30, 300, "uhr-abholen"))) -> dict:
    return abholen(db, str(body.get("abhol") or ""), str(body.get("geheim") or ""))


def _device_dep():
    from ..api.deps import current_device
    return current_device


@router.get("/auftritt")
def route_auftritt(device: models.DeviceToken = Depends(_device_dep()), db: Session = Depends(get_db)) -> dict:
    return auftritt_fuer_uhr(db)


@fed_router.post("/anspruch")
async def route_anspruch(request: Request, db: Session = Depends(get_db)) -> dict:
    from starlette.concurrency import run_in_threadpool
    from . import signatur
    roh = await signatur._body_gedeckelt(request, 4096)   # R2-F9: vorher erst ganz gelesen, dann gemessen

    def _tun():
        heimat = anspruch_pruefen(db, {k.lower(): v for k, v in request.headers.items()}, request.url.path, roh)
        return anspruch(db, heimat, json.loads(roh or b"{}"))
    return await run_in_threadpool(_tun)
