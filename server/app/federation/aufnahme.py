"""Aufnahme in die Federation: Antrag stellen, pruefen, Vereinbarung vermerken, annehmen/ablehnen.

Jan, 10.11.2026: „jeder kann so einen server aufsetzen und eine aufnahme bei uns requesten, dann kann man zustimmen
oder ablehnen, da muss man ja auch datenschutz-vereinbarungen in echt abschliessen … das wird nicht 100%
automatisierbar sein". Also: die Technik laeuft von selbst, die Vereinbarung ist Handarbeit und wird hier vermerkt.

Ablauf (A stellt den Antrag bei B):
  1. A (Admin): Antrag mit Betreiber, Kontakt, Impressum, Datenschutz, gewuenschter Stufe. A holt B's /fed/v1/info,
     merkt sich B's Schluessel und schickt POST B/fed/v1/antrag. Die Anfrage ist mit A's Instanz-Schluessel
     signiert, und der Schluessel steht im Antrag selbst (A beweist damit, dass er ihn besitzt).
  2. B (Admin): sieht den Antrag, gleicht den Schluessel auf anderem Weg ab, schliesst die Vereinbarung von Hand und
     vermerkt sie (Datum, Art, Notiz). Ohne Vermerk kein Annehmen.
  3. B nimmt an (mit vereinbarter Stufe) oder lehnt ab (mit Grund). Annehmen legt A als Partner an. B schickt die
     Antwort signiert an A (POST A/fed/v1/antrag-antwort); A prueft sie mit dem gemerkten Schluessel von B und traegt
     B ein (bzw. vermerkt die Ablehnung). Geht die Antwort nicht durch, kann B sie erneut senden.
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone

import httpx
from cryptography.exceptions import InvalidSignature
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from .. import models
from . import konfig, signatur
from .modelle import FedAntrag, FedAntragAus, FedPartner

FELDER = ("betreiber", "kontakt", "impressum_url", "datenschutz_url", "nachricht")


def host_passt(basis_url: str, instanz: str) -> bool:
    """R2-F28: der Instanzname ist an die Adresse gebunden — basis_url muss https://<instanz>[/…] sein."""
    from urllib.parse import urlparse
    u = urlparse(str(basis_url or ""))
    return u.scheme == "https" and (u.hostname or "").lower() == (instanz or "").lower() and u.port in (None, 443)


def adresse_bestaetigt(url: str, instanz: str, schluessel: str) -> bool:
    """R2-F16: an diese Adresse nur senden, wenn dort wirklich diese Instanz mit diesem Schluessel antwortet."""
    try:
        j = httpx.get(f"{url.rstrip('/')}/fed/v1/info", timeout=10, follow_redirects=False).json()
    except Exception:  # noqa: BLE001
        return False
    return str(j.get("instanz") or "").lower() == instanz.lower() and j.get("schluessel") == schluessel


def _info(url: str) -> dict:
    try:
        return httpx.get(f"{url.rstrip('/')}/fed/v1/info", timeout=10).json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"/fed/v1/info nicht erreichbar: {exc}")


# ------------------------------------------------------------------ A: Antrag stellen
def stellen(db: Session, body: dict) -> dict:
    basis = str(body.get("basis_url") or "").rstrip("/")
    abruf = str(body.get("abruf_url") or "").rstrip("/") or None
    if not basis.startswith("http"):
        raise HTTPException(400, "basis_url fehlt")
    info = _info(abruf or basis)
    ziel = str(info.get("instanz") or "").lower()
    if not ziel or ziel == konfig.instanz():
        raise HTTPException(400, "keine oder die eigene Instanz")
    erwartet = str(body.get("schluessel") or "").strip()
    if erwartet and erwartet != info.get("schluessel"):
        raise HTTPException(409, "Schluessel des Ziels stimmt nicht")
    stufe = max(1, min(4, int(body.get("stufe") or 1)))
    antrag = {"instanz": konfig.instanz(), "basis_url": konfig.basis_url(), "schluessel": konfig.oeffentlich_b64(),
              "stufe_wunsch": stufe, **{k: (str(body.get(k) or "")[:2000] or None) for k in FELDER}}
    roh = json.dumps(antrag).encode()
    pfad = "/fed/v1/antrag"
    h = signatur.kopfzeilen("POST", pfad, roh, an=ziel)
    h["Content-Type"] = "application/json"
    try:
        r = httpx.post((abruf or basis) + pfad, content=roh, headers=h, timeout=15)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Antrag nicht zugestellt: {exc}")
    if r.status_code != 200:
        raise HTTPException(502, f"Antrag abgelehnt: HTTP {r.status_code} {r.text[:200]}")
    db.add(FedAntragAus(instanz=ziel, basis_url=basis, abruf_url=abruf, schluessel=info["schluessel"], stufe_wunsch=stufe))
    db.commit()
    return {"ziel": ziel, "gestellt": True}


# ------------------------------------------------------------------ B: Antrag annehmen (Eingang)
async def eingang(request: Request, db: Session) -> dict:
    """Body in der Ereignisschleife, alles mit DB im Threadpool (Lauf 10, 19.11.2026)."""
    from starlette.concurrency import run_in_threadpool
    roh = await signatur._body_gedeckelt(request)   # gedeckelt (Haertung 11.11.2026)
    return await run_in_threadpool(_eingang_sync, request, db, roh)


def _eingang_sync(request: Request, db: Session, roh: bytes) -> dict:
    try:
        a = json.loads(roh)
        instanz = str(a["instanz"]).lower()
        schluessel = str(a["schluessel"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, "Antrag unvollstaendig")
    if (request.headers.get("Fed-Instanz") or "").lower() != instanz:
        raise HTTPException(401, "Fed-Instanz passt nicht zum Antrag")
    datum = request.headers.get("Fed-Datum") or ""
    try:
        t = datetime.strptime(datum, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if abs(datetime.now(timezone.utc) - t) > signatur.MAX_ABWEICHUNG:
            raise ValueError
        text = signatur.text_eingang(request.headers, "POST", request.url.path, datum, roh)
        konfig.lade_oeffentlich(schluessel).verify(base64.b64decode(request.headers.get("Fed-Signatur") or ""), text)
    except (ValueError, InvalidSignature):
        raise HTTPException(401, "Signatur/Datum ungueltig")
    if instanz == konfig.instanz():
        raise HTTPException(400, "eigene Instanz")
    if not host_passt(str(a.get("basis_url") or ""), instanz):
        raise HTTPException(400, "basis_url muss https://<instanz> sein (R2-F28)")
    if db.query(FedPartner.id).filter_by(instanz=instanz, aktiv=True).filter(FedPartner.nur_relay.isnot(True)).first():   # R2-F4
        return {"ok": True, "hinweis": "schon Partner"}
    offen = db.query(FedAntrag).filter_by(instanz=instanz, status="offen").count()
    if offen >= 3:
        raise HTTPException(429, "schon offene Antraege")
    db.add(FedAntrag(instanz=instanz, basis_url=str(a.get("basis_url") or "")[:255], schluessel=schluessel,
                     stufe_wunsch=max(1, min(4, int(a.get("stufe_wunsch") or 1))),
                     **{k: (str(a.get(k))[:2000] if a.get(k) else None) for k in FELDER}))
    db.commit()
    return {"ok": True}


def vereinbarung(db: Session, antrag_id: int, body: dict, admin_id: int | None = None) -> dict:
    a = db.get(FedAntrag, antrag_id) or _404()
    am = str(body.get("am") or "")[:10]
    try:
        datetime.strptime(am, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "Datum YYYY-MM-DD")
    a.vereinbarung_am, a.vereinbarung_art = am, (str(body.get("art") or "")[:120] or None)
    a.notiz = str(body.get("notiz") or "")[:4000] or a.notiz
    from .modelle import partner_log
    partner_log(db, a.instanz, admin_id, {"vereinbarung": (None, f"{am} {a.vereinbarung_art or ''}".strip())})
    a.vereinbarung_von = admin_id
    db.commit()
    return {"ok": True}


def _404():
    raise HTTPException(404, "Antrag unbekannt")


def entscheiden(db: Session, antrag_id: int, body: dict, admin: models.User) -> dict:
    from .modelle import avv_ok
    a = db.get(FedAntrag, antrag_id) or _404()
    if a.status != "offen" and not body.get("erneut_senden"):
        raise HTTPException(409, f"schon {a.status}")
    if not body.get("erneut_senden"):
        annehmen = bool(body.get("annehmen"))
        if body.get("abruf_url"):
            a.abruf_url = str(body["abruf_url"]).rstrip("/")
        if annehmen:
            if not a.vereinbarung_am:
                raise HTTPException(400, "Erst die Vereinbarung vermerken (Datum, Art)")
            a.stufe = max(1, min(4, int(body.get("stufe") or a.stufe_wunsch)))
            p = db.query(FedPartner).filter_by(instanz=a.instanz).first()
            if p and p.schluessel != a.schluessel:
                raise HTTPException(409, "Instanz schon mit ANDEREM Schluessel eingetragen")
            if p is None:
                p = FedPartner(instanz=a.instanz, basis_url=a.basis_url, schluessel=a.schluessel)
                db.add(p)
            # 01.12.2026 (Review): ohne vermerkten AVV hoechstens Stufe 2 — dieselbe Regel wie modelle.nimmt_an/avv_ok und
            # PUT /admin/partner (409). Vorher setzte die Annahme stufe_max 3/4 ohne AVV; gesendet wurde zwar nichts
            # (wirksame_stufe kappt), aber Admin-Ansicht und Antwort an den Antragsteller nannten Stufe 3/4.
            if a.stufe >= 3 and not avv_ok(p):
                a.stufe = 2
            p.basis_url, p.abruf_url, p.aktiv, p.stufe_max = a.basis_url, a.abruf_url, True, a.stufe
            a.status = "angenommen"
        else:
            a.status, a.grund = "abgelehnt", str(body.get("grund") or "")[:2000] or None
        a.entschieden_von, a.entschieden_at = admin.id, datetime.now(timezone.utc)
        db.commit()
    # Antwort an den Antragsteller
    antwort = json.dumps({"instanz": konfig.instanz(), "status": a.status, "stufe": a.stufe, "grund": a.grund}).encode()
    pfad = "/fed/v1/antrag-antwort"
    h = signatur.kopfzeilen("POST", pfad, antwort, an=a.instanz)
    h["Content-Type"] = "application/json"
    ziel = (a.abruf_url or a.basis_url).rstrip("/")
    # R2-F16: nicht blind an die Adresse aus dem Antrag posten — erst muss dort genau diese Instanz mit genau diesem
    # Schluessel antworten (/fed/v1/info); sonst wird nichts zugestellt (Admin sieht „nicht zugestellt")
    if not adresse_bestaetigt(ziel, a.instanz, a.schluessel):
        a.antwort_zugestellt = False
        db.commit()
        return {"status": a.status, "antwort_zugestellt": False}
    try:
        r = httpx.post(ziel + pfad, content=antwort, headers=h, timeout=15, follow_redirects=False)
        a.antwort_zugestellt = r.status_code == 200
    except Exception:  # noqa: BLE001
        a.antwort_zugestellt = False
    db.commit()
    return {"status": a.status, "antwort_zugestellt": a.antwort_zugestellt}


# ------------------------------------------------------------------ A: Antwort empfangen
async def antwort(request: Request, db: Session) -> dict:
    """Body in der Ereignisschleife, alles mit DB im Threadpool (Lauf 10, 19.11.2026)."""
    from starlette.concurrency import run_in_threadpool
    roh = await signatur._body_gedeckelt(request)   # gedeckelt (Haertung 11.11.2026)
    return await run_in_threadpool(_antwort_sync, request, db, roh)


def _antwort_sync(request: Request, db: Session, roh: bytes) -> dict:
    absender = (request.headers.get("Fed-Instanz") or "").lower()
    aus = (db.query(FedAntragAus).filter_by(instanz=absender).order_by(FedAntragAus.id.desc()).first())
    if aus is None:
        raise HTTPException(403, "kein Antrag bei dieser Instanz")
    datum = request.headers.get("Fed-Datum") or ""
    try:
        t = datetime.strptime(datum, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if abs(datetime.now(timezone.utc) - t) > signatur.MAX_ABWEICHUNG:
            raise ValueError
        text = signatur.text_eingang(request.headers, "POST", request.url.path, datum, roh)
        konfig.lade_oeffentlich(aus.schluessel).verify(base64.b64decode(request.headers.get("Fed-Signatur") or ""), text)
    except (ValueError, InvalidSignature):
        raise HTTPException(401, "Signatur/Datum ungueltig")
    j = json.loads(roh)
    # R2-F2 (Review 2): vorher wirkte JEDE signierte Antwort, auch Wochen spaeter und wiederholt — ein blockierter Partner
    # schaltete sich so selbst wieder frei, Stufe nach Wahl. Jetzt: nur auf einen noch offenen Antrag, Stufe hoechstens
    # wie gewuenscht, ein vorhandener inaktiver (blockierter/gesperrter) Partner wird nie wieder aktiv.
    if aus.status != "gestellt":
        raise HTTPException(409, f"Antrag schon beantwortet ({aus.status})")
    status = j.get("status")
    if status not in ("angenommen", "abgelehnt"):
        raise HTTPException(400, "status")
    try:
        stufe = max(1, min(int(j.get("stufe") or 1), int(aus.stufe_wunsch or 1)))
    except (TypeError, ValueError):
        stufe = 1
    aus.status, aus.stufe, aus.grund = status, stufe, (str(j.get("grund"))[:2000] if j.get("grund") else None)
    aus.antwort_at = datetime.now(timezone.utc)
    if aus.status == "angenommen":
        from .modelle import partner_log
        p = db.query(FedPartner).filter_by(instanz=absender).first()
        if p is not None and not p.aktiv:
            partner_log(db, absender, None, {"antrag_antwort": (None, "angenommen, Partner bleibt inaktiv")})
        else:
            if p is None:
                p = FedPartner(instanz=absender, basis_url=aus.basis_url, schluessel=aus.schluessel)
                db.add(p)
                partner_log(db, absender, None, {"aktiv": (None, True)})
            partner_log(db, absender, None, {"stufe_max": (p.stufe_max, stufe)})
            p.basis_url, p.abruf_url, p.aktiv = aus.basis_url, aus.abruf_url, True
            p.stufe_max = stufe
    db.commit()
    return {"ok": True}


def liste(db: Session) -> dict:
    zeile = lambda x: {c.key: (getattr(x, c.key).isoformat() if isinstance(getattr(x, c.key), datetime) else getattr(x, c.key))  # noqa: E731
                       for c in x.__table__.columns}
    return {"eingang": [zeile(a) for a in db.query(FedAntrag).order_by(FedAntrag.id.desc())],
            "ausgang": [zeile(a) for a in db.query(FedAntragAus).order_by(FedAntragAus.id.desc())]}
