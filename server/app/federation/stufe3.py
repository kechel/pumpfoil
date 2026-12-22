"""Stufe 3: Ende-zu-Ende-verschluesseltes Backup bei einem Partner und Umzug dorthin.

Schluessel: der Nutzer erzeugt im Browser ein RSA-OAEP-3072-Paar (WebCrypto). Der oeffentliche Teil (SPKI, Base64)
liegt auf der Heimat; der private Teil nur mit der Passphrase verpackt (PBKDF2-SHA256 600 000 Runden -> AES-256-GCM).
Die Heimat kann damit verschluesseln, aber nichts lesen; der Partner speichert nur.

Block = eine Session (Rohdaten-Ordner + die Zeile aus `sessions`) oder das Profil. Format:
    b"PFB1" + 4 Byte Laenge Kopf + Kopf-JSON {v, schluessel (AES-Key, RSA-OAEP-SHA256-verpackt, B64), iv (B64)}
    + AES-256-GCM-Chiffrat des Klartext-JSON {art, zeile, dateien: {pfad: B64}}
Der Browser entschluesselt beim Umzug und schickt den Klartext an die NEUE Heimat (die dann ja Heimat ist).

Seit 12.11.2026 (Baustein 4): Session-Bloecke mit Fotos und Ausruestung (nach Katalogname, nicht ID), Block `_konto`
mit Brettern, Direktnachrichten (<= 500) und Team-Mitgliedschaften; Wiederherstellung auch auf der ALTEN Heimat
(sie holt ihre Bloecke signiert beim Partner zurueck, der Browser entschluesselt). DMs/Teams werden nur dort
wiederhergestellt, wo die IDs gelten (alte Heimat); beim Umzug kommen Bretter + Ausruestung mit.
Bewusst noch nicht: Videos; eine Nachricht an die alte Heimat nach dem Umzug (der Nutzer loescht dort selbst). Schluessel/Passphrase verloren
= Backup unbrauchbar (offene Entscheidung).

06.12.2026 (Review H1, Aufraeumen vor dem Livegang): das BACKUP selbst ist ausgebaut — Stufe 3 ist seit 01.12.2026 keine
Fahrer-Wahl mehr (Schluessel 410, Freigaben je Partner >= 2 auf allen Knoten 0 Zeilen). Entfallen: `ausliefern` (Sync-
Schritt 4), die Partner-Endpunkte /fed/v1/sicherung/<Konto-Nummer>/… (Ablegen, Liste, Block, Loeschen) und
/api/fed/wiederherstellen*. Was bleibt, nutzen andere Wege: `importieren` (Umzug, Zwilling, Weiterleitung), die
Block-Bausteine (`_zeile`, `_dateien`, `_session_stand`, `_block_ok` fuer den Stufe-4-Spiegel; `_session_klartext`,
`_konto_klartext`, `_siegeln` als Gegenstueck von `importieren`) und `block_lesen` fuer frueher abgelegte Bloecke (Umzug).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import struct
import queue
import threading
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from .. import models, storage
from ..config import get_settings
from . import konfig
from .modelle import FedPartner, FedSicherungEin

log = logging.getLogger(__name__)
MAGIC = b"PFB1"
MAX_BLOCK = 200 * 1024 * 1024
# Spalten, die beim Umzug NICHT mitgehen (verweisen auf Zeilen der alten Instanz)
_OHNE = {"id", "user_id", "device_id", "foil_id", "board_id", "stab_id", "merged_into", "spot_id", "pos_spot_id",
         "perf_ausnahme", "perf_ausnahme_notiz"}      # Entscheidung der Admins DIESES Servers
# R2-F1 (Security-Review 2, 22.11.2026): der Browser schickt den Klartext — der Nutzer kann ihn frei aendern. Diese Spalten
# uebernimmt der Import nur aus einem Block, den die Heimat signiert hat (`sig`, s. _siegeln); sonst bleiben sie leer.
_NUR_SIGNIERT = {"share_token", "share_created_at", "flagged", "mod_ok", "appeal_text", "appeal_at", "auswertung_fest",
                 "auswertung_fest_notiz", "split_from", "content_hash", "eingang_at"}
_SIG_ZWECK = b"pumpfoil-sicherung-v1\n"


def _siegeln(blk: dict) -> dict:
    """Heimat signiert den Block (Ed25519, kanonisch nach RFC 8785): der Browser entschluesselt und schickt JSON weiter,
    JCS macht die Bytes trotz JS-Rundlauf gleich. Schlaegt die Kanonisierung fehl (NaN o. ae.), bleibt der Block ohne."""
    from . import kanon
    try:
        roh = _SIG_ZWECK + kanon.jcs({k: v for k, v in blk.items() if k != "sig"}).encode()
    except (ValueError, TypeError):
        return blk
    blk["sig"] = base64.b64encode(konfig.privat().sign(roh)).decode()
    return blk


def _signiert_von_heimat(db: Session, blk: dict) -> bool:
    """True = `sig` stammt von der Heimat, die der Block nennt (wir selbst oder ein bekannter Partner)."""
    from . import kanon
    sig, heimat = blk.get("sig"), str(blk.get("heimat") or "")
    if not isinstance(sig, str) or not heimat:
        return False
    if heimat == konfig.instanz():
        pub = konfig.privat().public_key()
    else:
        p = db.query(FedPartner).filter_by(instanz=heimat).first()
        if p is None or not p.schluessel or getattr(p, "zwilling_wartet_seit", None) is not None:
            return False
        pub = konfig.lade_oeffentlich(p.schluessel)
    try:
        pub.verify(base64.b64decode(sig), _SIG_ZWECK + kanon.jcs({k: v for k, v in blk.items() if k != "sig"}).encode())
        return True
    except Exception:  # noqa: BLE001 — falsch signiert, kaputtes Base64, nicht kanonisierbar
        return False


# ------------------------------------------------------------------ Verschluesseln (Heimat)
def verschluesseln(oeffentlich_b64: str, klartext: bytes) -> bytes:
    pub = serialization.load_der_public_key(base64.b64decode(oeffentlich_b64))
    key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
    verpackt = pub.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    kopf = json.dumps({"v": 1, "schluessel": base64.b64encode(verpackt).decode(), "iv": base64.b64encode(iv).decode()}).encode()
    return MAGIC + struct.pack(">I", len(kopf)) + kopf + AESGCM(key).encrypt(iv, klartext, None)


def _zeile(s: models.Session) -> dict:
    aus = {}
    for c in sa_inspect(models.Session).columns:
        if c.key in _OHNE:
            continue
        v = getattr(s, c.key)
        aus[c.key] = v.isoformat() if isinstance(v, datetime) else v
    return aus


def _dateien(uuid: str) -> list[Path]:
    d = storage.session_dir(uuid)
    return sorted(p for p in d.rglob("*") if p.is_file()) if d.exists() else []


def _session_stand(s: models.Session) -> str:
    h = hashlib.sha256(json.dumps(_zeile(s), sort_keys=True, default=str).encode())
    for p in _dateien(s.session_uuid):
        st = p.stat()
        h.update(f"{p.name}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()


def _ausruestung(db: Session, s: models.Session) -> dict:
    """Foil/Stab nach Katalog (Marke, Modell, Groesse), Brett nach Name — IDs gelten nur auf dieser Instanz."""
    out = {}
    if s.foil_id and (f := db.get(models.Foil, s.foil_id)) is not None:
        out["foil"] = {"brand": f.brand, "model": f.model, "size": f.size}
    if s.stab_id and (st := db.get(models.Stab, s.stab_id)) is not None:
        out["stab"] = {"brand": st.brand, "model": st.model, "size": st.size, "span_cm": st.span_cm,
                       "area_cm2": st.area_cm2, "eigen": st.user_id is not None}
    if s.board_id and (b := db.get(models.Board, s.board_id)) is not None:
        out["board"] = {"name": b.name, "volume_l": b.volume_l, "length_cm": b.length_cm}
    return out


def _session_klartext(db: Session, s: models.Session) -> bytes:
    from .stufe4 import _session_block
    blk = _session_block(db, s)                 # Zeile, Rohdaten, Fotos (wie der Stufe-4-Spiegel)
    blk.update({"heimat": konfig.instanz(), "ausruestung": _ausruestung(db, s)})
    blk = json.loads(json.dumps(blk, default=str))      # wie beim Empfaenger (Datumswerte als Text), dann signieren
    return json.dumps(_siegeln(blk)).encode()


def _konto_klartext(db: Session, u: models.User) -> bytes:
    bretter = [{"name": b.name, "volume_l": b.volume_l, "length_cm": b.length_cm}
               for b in db.query(models.Board).filter_by(user_id=u.id).order_by(models.Board.id)]
    dms = [{"scope": m.scope, "text": m.text, "created_at": m.created_at.isoformat(), "hidden": bool(m.hidden)}
           for m in db.query(models.ChatMessage).filter(models.ChatMessage.user_id == u.id,
                                                        models.ChatMessage.scope.like("dm:%"))
           .order_by(models.ChatMessage.id.desc()).limit(500)][::-1]
    teams = [{"slug": t.slug, "name": t.name, "rolle": m.rolle, "seit": m.seit.isoformat() if m.seit else None,
              "primaer": bool(m.primaer)}
             for m, t in db.query(models.TeamMitglied, models.Team).join(models.Team, models.Team.id == models.TeamMitglied.team_id)
             .filter(models.TeamMitglied.user_id == u.id, models.TeamMitglied.status == "aktiv", models.Team.geloescht_am.is_(None))]
    blk = json.loads(json.dumps({"art": "konto", "heimat": konfig.instanz(), "uid": u.id, "bretter": bretter, "dms": dms,
                                 "teams": teams}, default=str))
    return json.dumps(_siegeln(blk)).encode()


# ------------------------------------------------------------------ Abgelegte Bloecke (Partner, Altbestand)
def _ordner(pid: int, remote_user: str) -> Path:
    if not remote_user.isdigit():
        raise HTTPException(400, "Nutzer-ID")
    return get_settings().data_dir / "fed-sicherung" / str(pid) / remote_user


def _block_ok(block: str) -> str:
    if not block or len(block) > 80 or "/" in block or block.startswith(".") or ".." in block:
        raise HTTPException(400, "Blockname")
    return block


def block_lesen(db: Session, pid: int, remote_user: str, block: str) -> bytes:
    _block_ok(block)
    if not db.query(FedSicherungEin.id).filter_by(partner_id=pid, remote_user=remote_user, block=block).first():
        raise HTTPException(404, "unbekannt")
    return (_ordner(pid, remote_user) / f"{block}.bin").read_bytes()


# ------------------------------------------------------------------ Umzug (Partner wird Heimat)
def _datum(v):
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            return v
    return v


# Analyse nach dem Import: EIN Arbeiter, eine Warteschlange (12.11.2026). Vorher je Session ein eigener Thread mit
# eigener DB-Verbindung — Fall 7 (Zwillings-Uebernahme, viele Sessions) lief damit in die Pool-Grenze (QueuePool 5+10)
# und haette im Skript die Analysen beim Prozessende abgebrochen.
_ANALYSE_Q: "queue.Queue[int]" = queue.Queue()
_ANALYSE_T: list = []


def _analyse_arbeiter() -> None:
    from ..analysis import run_analysis
    from ..db import SessionLocal
    while True:
        sid = _ANALYSE_Q.get()
        d2 = SessionLocal()
        try:
            s = d2.get(models.Session, sid)
            if s is not None:
                run_analysis(d2, s)
        except Exception:  # noqa: BLE001
            log.exception("Federation: Analyse nach Import fuer Session %s", sid)
        finally:
            d2.close()
            _ANALYSE_Q.task_done()


def analyse_einreihen(sid: int) -> None:
    if not _ANALYSE_T or not _ANALYSE_T[0].is_alive():
        t = threading.Thread(target=_analyse_arbeiter, daemon=True, name="fed-import-analyse")
        t.start()
        _ANALYSE_T[:] = [t]
    _ANALYSE_Q.put(sid)


def analysen_abwarten(max_s: float) -> int:
    """Hoechstens max_s warten, bis alle eingereihten Analysen fertig sind; gibt die Zahl der noch offenen zurueck."""
    import time
    ende = time.time() + max_s
    while _ANALYSE_Q.unfinished_tasks and time.time() < ende:
        time.sleep(0.5)
    return _ANALYSE_Q.unfinished_tasks


def importieren(db: Session, user: models.User, klartext: dict) -> dict:
    """Entschluesselten Block uebernehmen (Browser hat entschluesselt). Session -> Rohdaten + Zeile, dann Analyse."""
    from .modelle import FedFremdSession
    art = klartext.get("art")
    z = klartext.get("zeile") or {}
    if art == "profil":
        if z.get("settings_json") and not user.settings_json:
            user.settings_json = z["settings_json"]
        if z.get("language"):
            user.language = z["language"]
        db.commit()
        return {"art": "profil", "ok": True}
    if art == "konto":
        return _konto_importieren(db, user, klartext)
    if art != "session":
        raise HTTPException(400, "unbekannte Art")
    uuid = str(z.get("session_uuid") or "")
    if not storage.uuid_erlaubt(uuid):
        raise HTTPException(400, "session_uuid")
    if db.query(models.Session.id).filter_by(session_uuid=uuid, user_id=user.id).first():
        return {"art": "session", "session_uuid": uuid, "uebersprungen": "schon da"}
    if db.query(models.Session.id).filter_by(session_uuid=uuid).first():
        return {"art": "session", "session_uuid": uuid, "uebersprungen": "anderes Konto"}
    # R2-F1: ein Ordner unter data/ ohne Session-Zeile ist kein Ziel (Systemordner wie feedback/, heatmap/, cache/ …
    # oder Reste) — der Import schreibt nur in einen NEUEN Ordner.
    basis_roh = storage.session_dir(uuid)
    if basis_roh.exists() and any(basis_roh.iterdir()):
        raise HTTPException(409, "Ordner belegt")
    signiert = _signiert_von_heimat(db, klartext)
    spalten = {c.key: c for c in sa_inspect(models.Session).columns}
    s = models.Session(user_id=user.id)
    for k, v in z.items():
        if k in spalten and k not in _OHNE and (signiert or k not in _NUR_SIGNIERT):
            setattr(s, k, _datum(v) if "DateTime" in type(spalten[k].type).__name__ else v)
    s.session_uuid = uuid
    if not signiert:                 # created_at kam aus dem Browser -> Einreichfrist ab jetzt (perf_frist.py)
        s.eingang_at = datetime.now(timezone.utc)
    basis = storage.ensure_session_dir(uuid).resolve()
    for rel, b64 in (klartext.get("dateien") or {}).items():
        teile = Path(str(rel)).parts
        if not teile or Path(str(rel)).is_absolute() or any(t in ("..", ".", "") for t in teile):
            raise HTTPException(400, "Pfad")
        ziel = (basis / rel).resolve()
        if not ziel.is_relative_to(basis) or ziel == basis:
            raise HTTPException(400, "Pfad")
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_name(ziel.name + ".imp-tmp")      # neu schreiben + tauschen (Hardlinks der Backups)
        tmp.write_bytes(base64.b64decode(b64))
        os.replace(tmp, ziel)
    _ausruestung_setzen(db, user, s, klartext.get("ausruestung") or {})
    db.add(s)
    db.query(FedFremdSession).filter_by(session_uuid=uuid).delete()   # war bisher als Partner-Session hier
    db.commit()
    sid = s.id
    fotos = 0
    if klartext.get("fotos"):
        from .stufe4 import _medien_schreiben
        for f in klartext["fotos"]:
            db.add(models.SessionPhoto(session_id=sid, user_id=user.id, url=_medien_schreiben("photos", f["name"], f["daten"])))
            fotos += 1
        db.commit()

    analyse_einreihen(sid)
    return {"art": "session", "session_uuid": uuid, "id": sid, "fotos": fotos}


def _ausruestung_setzen(db: Session, user: models.User, s: models.Session, a: dict) -> None:
    f = a.get("foil")
    if f:
        x = db.query(models.Foil).filter_by(brand=f["brand"], model=f["model"], size=f["size"]).first()
        s.foil_id = x.id if x else None
    st = a.get("stab")
    if st:
        q = db.query(models.Stab).filter_by(brand=st["brand"], model=st["model"], size=st["size"])
        x = q.filter(models.Stab.user_id.is_(None)).first() or q.filter_by(user_id=user.id).first()
        if x is None and st.get("eigen"):
            x = models.Stab(user_id=user.id, brand=st["brand"], model=st["model"], size=st["size"],
                            span_cm=st.get("span_cm"), area_cm2=st.get("area_cm2"))
            db.add(x)
            db.flush()
        s.stab_id = x.id if x else None
    b = a.get("board")
    if b and b.get("name"):
        x = db.query(models.Board).filter_by(user_id=user.id, name=b["name"]).first()
        if x is None:
            x = models.Board(user_id=user.id, name=b["name"], volume_l=b.get("volume_l"), length_cm=b.get("length_cm"))
            db.add(x)
            db.flush()
        s.board_id = x.id


def _konto_importieren(db: Session, user: models.User, k: dict) -> dict:
    """Bretter immer; DMs und Team-Mitgliedschaften nur auf der alten Heimat desselben Kontos (dort gelten die IDs)."""
    erg = {"art": "konto", "bretter": 0, "dms": 0, "teams": 0}
    for b in k.get("bretter") or []:
        if b.get("name") and not db.query(models.Board.id).filter_by(user_id=user.id, name=b["name"]).first():
            db.add(models.Board(user_id=user.id, name=b["name"], volume_l=b.get("volume_l"), length_cm=b.get("length_cm")))
            erg["bretter"] += 1
    # R2-F1: DMs und Rollen nur aus einem von UNS signierten Konto-Block (sonst schreibt sich jeder als Leiter in fremde
    # Teams oder Nachrichten in fremde DMs) — und eine DM nur in einen Verlauf, an dem der Nutzer beteiligt ist.
    alte_heimat = (k.get("heimat") == konfig.instanz() and str(k.get("uid")) == str(user.id)
                   and _signiert_von_heimat(db, k))
    erg["alte_heimat"] = alte_heimat
    if alte_heimat:
        for m in k.get("dms") or []:
            sc = str(m.get("scope") or "")
            if not sc.startswith("dm:") or str(user.id) not in sc[3:].split("-"):
                continue
            t = _datum(m.get("created_at"))
            if db.query(models.ChatMessage.id).filter_by(scope=sc, user_id=user.id, created_at=t).first():
                continue
            db.add(models.ChatMessage(scope=sc, user_id=user.id, text=m.get("text") or "", hidden=bool(m.get("hidden")), created_at=t))
            erg["dms"] += 1
        for tm in k.get("teams") or []:
            t = db.query(models.Team).filter_by(slug=tm.get("slug")).filter(models.Team.geloescht_am.is_(None)).first()
            if t is None or db.query(models.TeamMitglied.id).filter_by(team_id=t.id, user_id=user.id).first():
                continue
            db.add(models.TeamMitglied(team_id=t.id, user_id=user.id, rolle=tm.get("rolle") or "mitglied", status="aktiv",
                                       seit=_datum(tm.get("seit")) or datetime.now(timezone.utc)))
            erg["teams"] += 1
    db.commit()
    return erg
