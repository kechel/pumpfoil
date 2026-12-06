"""Stufe 4 „Spiegel": alles beim Partner, unverschluesselt — Rohdaten, Medien, Profil, Zugangsdaten.

Jan, 10.11.2026: „bau weiter … bis zur letzten stufe 'alles syncen incl. unverschluesselten rohdaten und medien'".
Gegenueber Stufe 3 braucht der Partner hier keine Passphrase: er kann den Fahrer bei Ausfall der Heimat mit dessen
eigenen Zugangsdaten anmelden, Fotos zeigen und alles ohne Zutun des Browsers uebernehmen (Umzug serverseitig).

VOLLES VERTRAUEN: der Partner bekommt auch den Passwort-Hash (PBKDF2) — nur fuer Partner, denen der Betreiber Stufe 4
erlaubt (vertraglich: Auftragsverarbeitung) UND die der Nutzer selbst gewaehlt hat. Offene Entscheidung.

Block = Session (Zeile + Rohdaten-Ordner + Fotos) oder `_profil` (Profil + E-Mail + Passwort-Hash + Profilbild).
  Heimat  PUT/DELETE <partner>/fed/v1/spiegel/<nutzer>/<block>   (signiert, Body JSON)
  Partner POST /api/fed/spiegel/login {heimat, email, password}  -> Gast-Anmeldung ohne Heimat
          GET  /api/fed/spiegel/foto/<uuid>/<n>                    -> Foto aus dem Spiegel (angemeldet)
          POST /api/fed/umzug/aus-spiegel                          -> Gast wird eigenes Konto (gleiche Zugangsdaten),
                                                                      Sessions + Fotos werden uebernommen
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from . import konfig, signatur
from .modelle import gegen_lernen, stufe_mindestens, wirksame_stufe  # noqa: E402
from .modelle import FedFreigabe, FedFremdNutzer, FedPartner, FedSpiegelAus, FedSpiegelEin, FedSpiegelKonto, FedUmzug
from .stufe3 import _block_ok, _dateien, _session_stand, _zeile

log = logging.getLogger(__name__)
_sperre = threading.Lock()


def _fotos(db: Session, s: models.Session) -> list[models.SessionPhoto]:
    from .stufe2 import medien_frei          # AUFTRAG-1 S3: wie Stufe 2 — auch ungepruefte (Warteraum) nicht
    return db.query(models.SessionPhoto).filter_by(session_id=s.id).filter(*medien_frei(models.SessionPhoto)).all()


def _media_bytes(url: str | None) -> bytes | None:
    if not url or not url.startswith("/media/"):
        return None
    p = get_settings().media_dir / url[len("/media/"):]
    return p.read_bytes() if p.is_file() else None


def _session_block(db: Session, s: models.Session) -> dict:
    from .. import storage
    basis = storage.session_dir(s.session_uuid)
    fotos = []
    for f in _fotos(db, s):
        b = _media_bytes(f.url)
        if b is not None:
            fotos.append({"name": Path(f.url).name, "daten": base64.b64encode(b).decode()})
    return {"art": "session", "zeile": _zeile(s),
            "dateien": {str(p.relative_to(basis)): base64.b64encode(p.read_bytes()).decode() for p in _dateien(s.session_uuid)},
            "fotos": fotos}


def _session_stand_mit_fotos(db: Session, s: models.Session) -> str:
    return hashlib.sha256((_session_stand(s) + "|" + ",".join(f.url for f in _fotos(db, s))).encode()).hexdigest()


def _profil_block(u: models.User) -> dict:
    av = _media_bytes(u.avatar_url)
    return {"art": "profil", "zeile": {"display_name": u.display_name, "language": u.language, "settings_json": u.settings_json,
                                       "email": u.email, "password_hash": u.password_hash},
            "avatar": {"name": Path(u.avatar_url).name, "daten": base64.b64encode(av).decode()} if av else None}


# ------------------------------------------------------------------ Heimat -> Partner
class _Ziel:
    def __init__(self, user_id: int, partner_id: int):
        self.user_id, self.partner_id = user_id, partner_id


def _ziele(db: Session) -> list[tuple[object, FedPartner]]:
    """(Freigabe-artig, Partner): Nutzer, die Stufe 4 bei einem fremden Partner gewaehlt haben (und der Betreiber
    erlaubt sie), dazu die Ziele aus Stufe 5 (eigener Betreiber: alle Nutzer, s. stufe5.py)."""
    from . import stufe5
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1)
    _jung = jung_ids(db, ohne_ja=False) or {-1}   # AUFTRAG-5 E5; Spiegel ist eigene Wahl je Partner, kein Ranglisten-Ja noetig
    aus = [(f, p) for f, p in db.query(FedFreigabe, FedPartner).join(FedPartner, FedPartner.id == FedFreigabe.partner_id)
           .filter(FedFreigabe.stufe >= 4, FedPartner.aktiv.is_(True), stufe_mindestens(4), FedFreigabe.user_id.notin_(_jung),
                   FedPartner.eigener_betreiber.isnot(True)).all()]
    from .zwilling import mit_vertretern     # Stufe 5 neu: Zwillinge des Ziels spiegeln mit
    aus = [(f, q) for f, p in aus for q in mit_vertretern(db, p) if not q.eigener_betreiber and wirksame_stufe(q) >= 4]
    return aus + stufe5.ziele(db)



def spiegeln(db: Session, max_bloecke: int = 50) -> int:
    if not konfig.aktiv():
        return 0
    with _sperre:
        n = 0
        ziele = _ziele(db)
        for f, p in ziele:
            alt = {a.block: a for a in db.query(FedSpiegelAus).filter_by(partner_id=p.id, user_id=f.user_id)}
            try:
                u = db.get(models.User, f.user_id)
                soll: dict[str, tuple[str, object]] = {
                    "_profil": (hashlib.sha256(json.dumps(_profil_block(u), sort_keys=True).encode()).hexdigest(), u)}
                for s in db.query(models.Session).filter(models.Session.user_id == f.user_id,
                                                         models.Session.deleted.isnot(True),
                                                         models.Session.merged_into.is_(None)):
                    # Blockname = Netz-Kennung (Protokoll 6): der Partner findet den Spiegel ueber die Stufe-1-Kennung
                    # (Fotos auf der Session-Seite, Spiegel-Foto). Der Inhalt traegt die echte Kennung (Rohdaten, Uebernahme).
                    from . import kennung
                    soll[kennung.netz(s.id)] = (_session_stand_mit_fotos(db, s), s)
                if p.eigener_betreiber:      # Stufe 5: Uhren, Verknuepfungen, DMs (zwilling.py, liegt dort nur ruhend)
                    from . import zwilling
                    kb = zwilling.konto_block(db, u)
                    soll[zwilling.KONTO_BLOCK] = (hashlib.sha256(json.dumps(kb, sort_keys=True, default=str).encode()).hexdigest(), kb)
                for block, (h, obj) in soll.items():
                    if n >= max_bloecke:
                        break
                    if alt.get(block) is not None and alt[block].hash == h:
                        continue
                    daten = (_profil_block(obj) if block == "_profil" else obj if isinstance(obj, dict)
                             else _session_block(db, obj))
                    r = signatur.anfrage(p, "PUT", f"/fed/v1/spiegel/{f.user_id}/{block}", json.dumps(daten).encode(), timeout=120)
                    if r.status_code != 200 and not p.eigener_betreiber:
                        gegen_lernen(db, p, r, 4)
                    if r.status_code != 200:
                        raise RuntimeError(f"{block}: HTTP {r.status_code} {r.text[:200]}")
                    a = alt.get(block) or FedSpiegelAus(partner_id=p.id, user_id=f.user_id, block=block, hash=h)
                    a.hash, a.at = h, datetime.now(timezone.utc)
                    db.add(a)
                    db.commit()
                    alt[block] = a
                    n += 1
                for block, a in list(alt.items()):
                    if block not in soll:
                        r = signatur.anfrage(p, "DELETE", f"/fed/v1/spiegel/{f.user_id}/{block}")
                        if r.status_code in (200, 404):
                            db.delete(a)
                            db.commit()
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                log.warning("Federation: Spiegel fuer u%s an %s: %s", f.user_id, p.instanz, exc)
        # Freigabe weg -> Spiegel beim Partner loeschen (alles)
        aktiv = {(f.partner_id, f.user_id) for f, _p in ziele}
        for a in db.query(FedSpiegelAus).all():
            if (a.partner_id, a.user_id) in aktiv:
                continue
            p = db.get(FedPartner, a.partner_id)
            try:
                if p is None or signatur.anfrage(p, "DELETE", f"/fed/v1/spiegel/{a.user_id}/{a.block}").status_code in (200, 404):
                    db.delete(a)
            except Exception:  # noqa: BLE001
                pass
        db.commit()
        return n


# ------------------------------------------------------------------ Partner: ablegen
def _ordner(pid: int, remote_user: str) -> Path:
    if not remote_user.isdigit():
        raise HTTPException(400, "Nutzer-ID")
    return get_settings().data_dir / "fed-spiegel" / str(pid) / remote_user


def ablegen(db: Session, p: FedPartner, remote_user: str, block: str, roh: bytes) -> dict:
    _block_ok(block)
    j = json.loads(roh)
    inhalt = roh
    if block == "_zwilling":
        # AUFTRAG-1 S2 (Befund 7): Uhren-Kennungen + Plattform-Tokens nur vom Zwilling desselben Betreibers annehmen
        # und ruhend VERSCHLUESSELT ablegen (FOIL_TOKEN_KEY wie die Tokens in der DB), nie als Klartext-Datei.
        if not p.eigener_betreiber:
            raise HTTPException(403, "Konto-Block nur von einem Zwilling (gleicher Betreiber)")
        from .. import geheim
        inhalt = (geheim.verschluesseln(roh.decode()) or "").encode()
    d = _ordner(p.id, remote_user)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{block}.tmp"
    tmp.write_bytes(inhalt)
    os.replace(tmp, d / f"{block}.json")
    e = db.query(FedSpiegelEin).filter_by(partner_id=p.id, remote_user=remote_user, block=block).first()
    if e is None:
        e = FedSpiegelEin(partner_id=p.id, remote_user=remote_user, block=block, groesse=0)
        db.add(e)
    e.groesse, e.at = len(roh), datetime.now(timezone.utc)
    if block == "_profil":
        z = j.get("zeile") or {}
        k = db.query(FedSpiegelKonto).filter_by(partner_id=p.id, remote_user=remote_user).first()
        if k is None:
            k = FedSpiegelKonto(partner_id=p.id, remote_user=remote_user, email="", password_hash="")
            db.add(k)
        k.email, k.password_hash, k.at = (z.get("email") or "").lower(), z.get("password_hash") or "", datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


def entfernen(db: Session, p: FedPartner, remote_user: str, block: str) -> dict:
    _block_ok(block)
    e = db.query(FedSpiegelEin).filter_by(partner_id=p.id, remote_user=remote_user, block=block).first()
    if e is None:
        raise HTTPException(404, "unbekannt")
    f = _ordner(p.id, remote_user) / f"{block}.json"
    if f.exists():
        f.unlink()
    db.delete(e)
    if block == "_profil":
        db.query(FedSpiegelKonto).filter_by(partner_id=p.id, remote_user=remote_user).delete()
    db.commit()
    return {"ok": True}


def _lesen(pid: int, remote_user: str, block: str) -> dict:
    f = _ordner(pid, remote_user) / f"{block}.json"
    if not f.is_file():
        raise HTTPException(404, "nicht im Spiegel")
    roh = f.read_bytes()
    if block == "_zwilling":
        from .. import geheim
        roh = (geheim.entschluesseln(roh.decode()) or "").encode()      # Altbestand im Klartext geht weiter
    return json.loads(roh)


# ------------------------------------------------------------------ Partner: Anmeldung, Fotos, Uebernahme
def login(db: Session, heimat: str, email: str, password: str) -> dict:
    from ..security import create_access_token, verify_password
    from . import anmeldung
    p = db.query(FedPartner).filter_by(instanz=(heimat or "").lower(), aktiv=True).filter(FedPartner.nur_relay.isnot(True)).first()   # R2-F24
    k = db.query(FedSpiegelKonto).filter_by(partner_id=p.id, email=(email or "").strip().lower()).first() if p else None
    if k is None or not verify_password(password or "", k.password_hash):
        raise HTTPException(401, "E-Mail oder Passwort falsch (oder kein Spiegel hier)")
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=k.remote_user).first()
    prof = (_lesen(p.id, k.remote_user, "_profil").get("zeile") or {})
    user = anmeldung.schatten_konto(db, p, k.remote_user, (n.display_name if n else None) or prof.get("display_name"),
                                    n.land if n else None, n.avatar_url if n else None)
    if user.blocked:
        raise HTTPException(403, "Konto gesperrt")
    db.commit()
    return {"token": create_access_token(user.id), "heimat": p.instanz}


def darf_spiegel_sehen(db: Session, user: models.User, partner_id: int, remote_user: str) -> bool:
    """AUFTRAG-1 S3: Spiegel-Inhalte (Fotos in voller Groesse) nur fuer den Fahrer selbst (sein Gast-/Schatten-Konto
    hier) und Admins — alle anderen sehen die Stufe-2-Fotos wie bei jedem Partner."""
    if user.is_admin:
        return True
    return db.query(FedFremdNutzer.id).filter_by(partner_id=partner_id, remote_id=str(remote_user), user_id=user.id).first() is not None


def foto(db: Session, uuid: str, nr: int, user: models.User | None = None) -> tuple[bytes, str]:
    from .modelle import FedFremdSession
    f = db.query(FedFremdSession).filter_by(session_uuid=uuid).first()
    if f is None or (user is not None and not darf_spiegel_sehen(db, user, f.partner_id, f.remote_user_id)):
        raise HTTPException(404, "Session unbekannt")
    blk = _lesen(f.partner_id, f.remote_user_id, uuid)
    fotos = blk.get("fotos") or []
    if not 0 <= nr < len(fotos):
        raise HTTPException(404, "Foto unbekannt")
    name = fotos[nr]["name"]
    typ = "image/webp" if name.endswith(".webp") else "image/png" if name.endswith(".png") else "image/jpeg"
    return base64.b64decode(fotos[nr]["daten"]), typ


def fotos_anzahl(db: Session, partner_id: int, remote_user: str, uuid: str) -> int:
    try:
        return len(_lesen(partner_id, remote_user, uuid).get("fotos") or [])
    except HTTPException:
        return 0


def _medien_schreiben(subdir: str, name: str, b64: str) -> str:
    """Wie ein normaler Upload (save_image: WebP + Vorschaubild), damit alle Anzeigen funktionieren."""
    from ..media import save_image
    raw = base64.b64decode(b64)
    if subdir == "avatars":
        return save_image(raw, subdir="avatars", max_dim=256, square=True)
    return save_image(raw, subdir="photos", max_dim=1600, thumb_dim=480)


def uebernehmen(db: Session, user: models.User) -> dict:
    """Gast -> eigenes Konto mit seinen Heimat-Zugangsdaten, alle Sessions + Fotos aus dem Spiegel uebernehmen."""
    from . import stufe3 as sicherung
    n = db.query(FedFremdNutzer).filter_by(user_id=user.id).first()
    if n is None:
        raise HTTPException(400, "Kein Gast-Konto")
    k = db.query(FedSpiegelKonto).filter_by(partner_id=n.partner_id, remote_user=n.remote_id).first()
    if k is None:
        raise HTTPException(404, "Kein Spiegel (Stufe 4) hier")
    if db.query(models.User.id).filter(models.User.email == k.email, models.User.id != user.id).first():
        raise HTTPException(409, "E-Mail ist hier schon ein anderes Konto")
    prof = _lesen(n.partner_id, n.remote_id, "_profil")
    user.email, user.password_hash = k.email, k.password_hash
    z = prof.get("zeile") or {}
    if z.get("settings_json"):
        user.settings_json = z["settings_json"]
    if prof.get("avatar"):
        user.avatar_url = _medien_schreiben("avatars", prof["avatar"]["name"], prof["avatar"]["daten"])
    db.add(FedUmzug(user_id=user.id, partner_id=n.partner_id, remote_id=n.remote_id))
    pid, remote = n.partner_id, n.remote_id
    n.user_id = None
    db.commit()
    ergebnis = {"sessions": 0, "fotos": 0, "uebersprungen": 0}
    for e in db.query(FedSpiegelEin).filter_by(partner_id=pid, remote_user=remote):
        if e.block in ("_profil", "_zwilling"):      # _zwilling: Uhren/Verknuepfungen, macht zwilling.uebernehmen
            continue
        blk = _lesen(pid, remote, e.block)
        r = sicherung.importieren(db, user, {"art": "session", "zeile": blk["zeile"], "dateien": blk.get("dateien") or {}})
        if r.get("id"):
            ergebnis["sessions"] += 1
            for f in blk.get("fotos") or []:
                db.add(models.SessionPhoto(session_id=r["id"], user_id=user.id,
                                           url=_medien_schreiben("photos", f["name"], f["daten"])))
                ergebnis["fotos"] += 1
            db.commit()
        else:
            ergebnis["uebersprungen"] += 1
    return ergebnis
