"""Uhren-Ausweichen: erreicht eine Uhr ihre Heimat nicht, laedt sie bei einem Partner hoch.

Jan, 10.11.2026: „was passiert wenn ein user auf node1 mit der uhr hochlaed … weil die uhr beim upload auf node1 kein
netz hatte und beim fallback auf node2 es dann ging". Server-Teil komplett; die Uhren-Apps brauchen spaeter nur:
Ausweis holen und speichern, Partnerliste kennen, bei Fehlern der Heimat dieselben Aufrufe beim Partner unter
/api/fed/ausweich/... mit Kopfzeile X-Fed-Ausweis wiederholen.

  Heimat  POST /api/fed/ausweis (X-Device-Token)   -> Ausweis = JWT (EdDSA, Instanz-Schluessel der Heimat):
          {iss: heimat, sub: device_id, uid: user_id, typ: "ausweis", iat, exp (+365 Tage), jti}
  Partner POST /api/fed/ausweich/session | /session/{uuid}/chunk | /chunks | /complete   (X-Fed-Ausweis)
          prueft die Signatur OFFLINE mit dem Schluessel der Heimat aus fed_partner (die Heimat muss nicht erreichbar
          sein), legt Start, Chunks und Abschluss in DATA_DIR/fed-zwischenlager ab und quittiert wie die Heimat — die
          Uhr darf danach loeschen. Nichts wird ausgewertet oder angezeigt; die Daten gehoeren der Heimat.
  Abgleich  liefert an die Heimat: POST <heimat>/fed/v1/ablieferung (signiert) {geraet, nutzer, start, chunks, complete}
          Die Heimat prueft, dass das Geraet dem Nutzer gehoert und nicht widerrufen ist, und spielt alles ueber ihren
          normalen Ingest-Code ein (idempotent ueber session_uuid + Chunk-Index — hat die Uhr einen Teil direkt
          hochgeladen, ist das kein Problem). Danach loescht der Partner seine Kopie.

Widerruf: ein Ausweis gilt bis exp. Wird das Geraet auf der Heimat entfernt, nimmt die Heimat die Ablieferung nicht
an (403); der Partner verwirft die Kopie dann.
"""
from __future__ import annotations

import json
import logging
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi import BackgroundTasks, HTTPException, Request
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from . import konfig, signatur
from .modelle import FedPartner, FedZwischenlager

log = logging.getLogger(__name__)
GUELTIG = timedelta(days=365)
MAX_JE_ABLIEFERUNG = 200
AUSWEIS_FELD = "_fed_ausweis"      # im gemerkten Start-Body (kein eigenes Schema-Feld)


# ------------------------------------------------------------------ Heimat: Ausweis ausstellen
def ausweis(device: models.DeviceToken) -> dict:
    jetzt = datetime.now(timezone.utc)
    tok = jwt.encode({"iss": konfig.instanz(), "sub": str(device.id), "uid": str(device.user_id), "typ": "ausweis",
                      "iat": jetzt, "exp": jetzt + GUELTIG, "jti": secrets.token_urlsafe(12)},
                     konfig.privat(), algorithm="EdDSA")
    return {"ausweis": tok, "gueltig_bis": (jetzt + GUELTIG).isoformat(), "heimat": konfig.instanz()}


def config_feld(db: Session, device: models.DeviceToken) -> dict | None:
    """Ersatz-Server fuer die Uhren-Konfiguration (`fb`, nur wenn die Uhr mit `fb=1` fragt — devices.device_config).

    Jan, 01.12.2026: „stufe 4 nach zustimmung / stufe 5 immer, aber halt per config dynamisch, aber 100% transparent
    auf den uhren, einfach nur im hintergrund". Generisch fuer die Uhr (kein Federation-Wort in den Uhren-Apps):
      u = Basisadressen, die /api/ingest ersetzen (gleiche Endungen /session, /session/<id>/chunk, /chunks, /complete)
      c = je Ersatz eine Adresse zum Pruefen der Erreichbarkeit (nur ausweichen, wenn die Heimat mehrmals nicht und der
          Ersatz schon antwortet — nie bei ganz fehlendem Netz)
      k, v = Kopfzeile, die die Uhr bei jedem Ersatz-Aufruf mitschickt (Ausweis, offline beim Ersatz pruefbar)
    Ziele: Partner mit Stufe 5 (eigener Betreiber) immer; Stufe 4 nur, wenn dieser Fahrer dem Partner Stufe 4 gegeben
    hat (der Partner sieht beim Zwischenlagern Rohdaten). Unter 16: nie (es verlaesst nichts den Server)."""
    if not konfig.aktiv() or device is None or not device.user_id:
        return None
    from .jugend import jung_ids
    if device.user_id in jung_ids(db):
        return None
    from .modelle import FedFreigabe, wirksame_stufe
    vier = {pid for (pid,) in db.query(FedFreigabe.partner_id).filter(FedFreigabe.user_id == device.user_id,
                                                                       FedFreigabe.stufe >= 4)}
    ziele = []
    for p in (db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True),
                                         FedPartner.gesperrt_liste_at.is_(None)).order_by(FedPartner.eigener_betreiber.desc(),
                                                                                         FedPartner.instanz)):
        if not p.basis_url or not p.basis_url.startswith("https://"):
            continue
        if p.eigener_betreiber or (p.id in vier and wirksame_stufe(p) >= 4):
            ziele.append(p.basis_url.rstrip("/"))
    if not ziele:
        return None
    ziele = ziele[:3]                                  # wenige Ziele: Speicher der Uhr, und reicht als Ausweichen
    return {"u": [z + "/api/fed/ausweich" for z in ziele], "c": [z + "/api/health" for z in ziele],
            "k": "X-Fed-Ausweis", "v": ausweis(device)["ausweis"]}


# ------------------------------------------------------------------ Partner: Ausweis pruefen, zwischenlagern
def pruefe_ausweis(db: Session, request: Request) -> tuple[FedPartner, dict]:
    tok = request.headers.get("X-Fed-Ausweis") or ""
    try:
        roh = jwt.decode(tok, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise HTTPException(401, "Ausweis fehlt oder unlesbar")
    p = db.query(FedPartner).filter_by(instanz=str(roh.get("iss") or "").lower(), aktiv=True).filter(
        FedPartner.nur_relay.isnot(True), FedPartner.zwilling_wartet_seit.is_(None)).first()   # R2-F24
    if p is None:
        raise HTTPException(403, "Heimat ist hier kein Partner")
    try:
        c = jwt.decode(tok, konfig.lade_oeffentlich(p.schluessel), algorithms=["EdDSA"],
                       options={"require": ["exp", "iss", "sub", "uid"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, f"Ausweis ungueltig: {exc}")
    if c.get("typ") != "ausweis":
        raise HTTPException(401, "kein Ausweis")
    c["_tok"] = tok          # R2-F18: der Ausweis reist mit der Ablieferung zur Heimat, die ihn selbst prueft
    return p, c


def _ordner(pid: int, uuid: str) -> Path:
    import re
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", uuid):
        raise HTTPException(400, "session_uuid")
    return get_settings().data_dir / "fed-zwischenlager" / str(pid) / uuid


FORTSETZUNG = "_nur_fortsetzung"   # im gemerkten Start: hier nicht begonnen, die Heimat kennt den Start (01.12.2026)


def _lager(db: Session, p: FedPartner, c: dict, uuid: str) -> FedZwischenlager:
    z = db.query(FedZwischenlager).filter_by(partner_id=p.id, session_uuid=uuid).first()
    if z is None:
        # Ersatz-Server (docs/ERSATZ-SERVER.md): faellt die Heimat mitten im Upload aus, schickt die App einfach den
        # naechsten Aufruf (Chunk/Abschluss) hierher — ohne den Start, den hat die Heimat schon. Als Fortsetzung anlegen;
        # beim Abliefern haengt die Heimat die Teile an ihre vorhandene Session.
        if not uuid or len(uuid) > 80:
            raise HTTPException(404, "Session hier nicht begonnen")
        z = FedZwischenlager(partner_id=p.id, session_uuid=uuid, remote_user=str(c["uid"]), remote_device=str(c["sub"]),
                             start_json=json.dumps({"session_uuid": uuid, FORTSETZUNG: True, AUSWEIS_FELD: c.get("_tok")}))
        db.add(z)
        db.commit()
    if z.remote_user != str(c["uid"]):
        raise HTTPException(403, "Session gehoert jemand anderem")
    return z


def start(db: Session, p: FedPartner, c: dict, body: dict) -> dict:
    uuid = str(body.get("session_uuid") or "")
    d = _ordner(p.id, uuid)
    z = db.query(FedZwischenlager).filter_by(partner_id=p.id, session_uuid=uuid).first()
    if z is None:
        z = FedZwischenlager(partner_id=p.id, session_uuid=uuid, remote_user=str(c["uid"]), remote_device=str(c["sub"]),
                             start_json=json.dumps({**body, AUSWEIS_FELD: c.get("_tok")}))
        db.add(z)
        db.commit()
    elif z.remote_user != str(c["uid"]):
        raise HTTPException(403, "Session gehoert jemand anderem")
    vorhanden = sorted({int(f.stem.split("-")[1]) for f in d.glob("*.json")}) if d.exists() else []
    return {"session_id": 0, "received_chunks": vorhanden, "ausweich": True}


def status(db: Session, p: FedPartner, c: dict, uuid: str) -> dict:
    """Stand-Abfrage der Uhr beim Ersatz (ohne etwas anzulegen)."""
    z = db.query(FedZwischenlager).filter_by(partner_id=p.id, session_uuid=uuid).first()
    if z is None or z.remote_user != str(c["uid"]):
        return {"exists": False, "status": "none"}
    return {"exists": True, "status": "complete" if (z.complete_json or z.fertig_at) else "recording", "ausweich": True}


def chunk(db: Session, p: FedPartner, c: dict, uuid: str, ch: dict) -> int:
    z = _lager(db, p, c, uuid)
    if z.fertig_at is not None:
        raise HTTPException(409, "schon an die Heimat abgeliefert")
    kind = str(ch.get("kind") or "")
    if kind not in ("gps", "accel", "gyro", "mag", "hr"):
        raise HTTPException(400, "kind")
    idx = int(ch.get("index"))
    d = _ordner(p.id, uuid)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{kind}-{idx}.tmp"
    tmp.write_text(json.dumps(ch))
    tmp.replace(d / f"{kind}-{idx}.json")
    return idx


def abschluss(db: Session, p: FedPartner, c: dict, uuid: str, body: dict) -> dict:
    z = _lager(db, p, c, uuid)
    z.complete_json = json.dumps(body)
    db.commit()
    return {"ok": True, "ausweich": True}


# ------------------------------------------------------------------ Partner -> Heimat
def abliefern(db: Session) -> int:
    """Alles Zwischengelagerte an die jeweilige Heimat. Gibt die Zahl der abgelieferten Chunks zurueck."""
    if not konfig.aktiv():
        return 0
    n = 0
    for z in db.query(FedZwischenlager).filter(FedZwischenlager.fertig_at.is_(None)).all():
        p = db.get(FedPartner, z.partner_id)
        if p is None or not p.aktiv:
            continue
        d = _ordner(p.id, z.session_uuid)
        schon = set(json.loads(z.abgeliefert_bis or "[]"))
        dateien = sorted(d.glob("*.json")) if d.exists() else []
        offen = [f for f in dateien if f.stem not in schon][:MAX_JE_ABLIEFERUNG]
        fertig = z.complete_json is not None and len(offen) == len([f for f in dateien if f.stem not in schon])
        if not offen and not fertig:
            continue
        st = json.loads(z.start_json)
        tok = st.pop(AUSWEIS_FELD, None)
        body = json.dumps({"geraet": z.remote_device, "nutzer": z.remote_user, "start": st, "ausweis": tok,
                           "chunks": [json.loads(f.read_text()) for f in offen],
                           "complete": json.loads(z.complete_json) if fertig and z.complete_json else None}).encode()
        try:
            r = signatur.anfrage(p, "POST", "/fed/v1/ablieferung", body, timeout=120)
        except Exception as exc:  # noqa: BLE001 — Heimat (noch) nicht erreichbar: spaeter wieder
            z.fehler = str(exc)[:300]
            db.commit()
            continue
        if r.status_code == 200:
            angenommen = set(r.json().get("received_keys") or [f.stem for f in offen])
            schon |= angenommen
            z.abgeliefert_bis, z.fehler = json.dumps(sorted(schon)), None
            n += len(angenommen)
            if fertig and r.json().get("complete"):
                z.fertig_at = datetime.now(timezone.utc)
                shutil.rmtree(d, ignore_errors=True)          # Kopie weg, die Heimat hat alles
        elif r.status_code == 403:
            z.fehler = f"Heimat lehnt ab: {r.text[:200]}"
            z.fertig_at = datetime.now(timezone.utc)
            shutil.rmtree(d, ignore_errors=True)
        else:
            z.fehler = f"HTTP {r.status_code}: {r.text[:200]}"
        db.commit()
    return n


# ------------------------------------------------------------------ Heimat: Ablieferung annehmen
async def annehmen(request: Request, db: Session) -> dict:
    from ..api import ingest
    from ..schemas import ChunkIn, SessionCompleteIn, SessionStartIn
    from starlette.concurrency import run_in_threadpool
    p = await signatur.pruefe_anfrage(request, db)
    j = json.loads(await request.body())
    bg = BackgroundTasks()
    erg = await run_in_threadpool(_annehmen_sync, db, p, j, bg)
    # Auswertung NICHT in der Anfrage abwarten (10.11.2026: dauerte auf dem Knoten > 1 min, der Partner wartete, und der
    # Knoten war in der Zeit fuer alles andere zaeh) — eigener Thread, die Antwort geht sofort.
    import asyncio
    import threading
    threading.Thread(target=lambda: asyncio.run(bg()), daemon=True, name="fed-ablieferung-analyse").start()
    return erg


def _annehmen_sync(db: Session, p: FedPartner, j: dict, bg: BackgroundTasks) -> dict:
    from ..api import ingest
    from ..schemas import ChunkIn, SessionCompleteIn, SessionStartIn
    # R2-F18 (Review 2): vorher genuegte „Geraet gehoert Nutzer" — Geraete- und Nutzer-IDs sind erratbar, jeder Partner
    # konnte Sessions in beliebige Konten spielen. Jetzt muss der Ausweis mit, den WIR dem Geraet ausgestellt haben
    # (Ablauf egal: er war beim Hochladen gueltig, das hat der Partner geprueft). Fehlt er (aelterer Partner), 428 — der
    # Partner behaelt die Kopie und versucht es spaeter (403 hiesse: verwerfen).
    tok = j.get("ausweis")
    if not tok:
        raise HTTPException(428, "Ausweis fehlt (Partner bitte aktualisieren)")
    try:
        c = jwt.decode(str(tok), konfig.privat().public_key(), algorithms=["EdDSA"],
                       options={"require": ["iss", "sub", "uid"], "verify_exp": False})
    except jwt.PyJWTError:
        raise HTTPException(403, "Ausweis ungueltig")
    if (c.get("typ") != "ausweis" or c.get("iss") != konfig.instanz() or str(c.get("sub")) != str(j.get("geraet"))
            or str(c.get("uid")) != str(j.get("nutzer"))):
        raise HTTPException(403, "Ausweis passt nicht zu Geraet/Nutzer")
    dev = db.get(models.DeviceToken, int(j.get("geraet") or 0))
    if dev is None or str(dev.user_id) != str(j.get("nutzer")) or dev.revoked_at is not None:
        raise HTTPException(403, "Geraet unbekannt, widerrufen oder gehoert jemand anderem")
    if (j.get("start") or {}).get(FORTSETZUNG):
        # Fortsetzung (beim Partner nicht begonnen): die Session muss hier schon existieren — sonst spaeter nochmal
        uuid = str(j["start"].get("session_uuid") or "")
        try:
            s = ingest._get_owned_session(db, dev, uuid)
        except HTTPException:
            raise HTTPException(409, "Session hier (noch) nicht begonnen — spaeter erneut")

        class _S:                                       # nur session_uuid wird unten gebraucht
            session_uuid = uuid
        start = _S()
    else:
        start = SessionStartIn(**j["start"])
        ingest.start_session(body=start, background=bg, device=dev, db=db)
        s = ingest._get_owned_session(db, dev, start.session_uuid)
    keys = []
    for ch in j.get("chunks") or []:
        try:
            ingest._chunk_speichern(db, s, start.session_uuid, ChunkIn(**ch))
            keys.append(f"{ch['kind']}-{ch['index']}")
        except HTTPException as e:
            log.warning("Federation: Ablieferung %s Chunk %s: %s", start.session_uuid, ch.get("index"), e.detail)
    db.commit()
    fertig = False
    if j.get("complete") is not None:
        ingest.complete_session(session_uuid=start.session_uuid, body=SessionCompleteIn(**j["complete"]),
                                background=bg, device=dev, db=db)
        fertig = True
    log.info("Federation: %d Chunks von %s fuer %s eingespielt (ausgewichen)%s", len(keys), p.instanz,
             start.session_uuid, ", abgeschlossen" if fertig else "")
    return {"ok": True, "received_keys": keys, "complete": fertig}
