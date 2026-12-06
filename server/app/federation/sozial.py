"""Interaktion ueber Instanzen. Seit 02.12.2026 reisen Likes, Kommentare und Meldungen synchronisiert
(sozial_netz.py); hier bleiben das Pseudonym des Melders (_melder) und Like/Meldung an Spot-Beschreibungen (live). Geschichte:

Jan, 11.11.2026: „liken und kommentieren will ich auch node uebergreifend natuerlich … das muss je node zumindest
einstellbar sein oder zu einem der level gehoeren".

ENTSCHEIDUNG: kein eigener Level, sondern ein Schalter je Partner (fed_partner.interaktionen, Vorgabe an, Admin ›
Partner). Wie Stufe 1 gilt er fuer alle Nutzer ohne Einzelwahl — wer liken/kommentieren nicht will, schaltet wie
lokal die Kommentare fuer seine Sessions ab (comments_off) bzw. sperrt einzelne.

WO ES LIEGT: immer auf der HEIMAT der Session — dort gelten Moderation, Sperren, „Kommentare aus" und der Push an den
Inhaber genau wie lokal. Der Partner leitet nur weiter (signiert, /fed/v1/sozial/<uuid>/<aktion>); auf der Heimat
handelt ein Schatten-Konto des Fahrers (anmeldung.schatten_konto), und dafuer laufen die normalen Endpunkt-Funktionen
(community.toggle_like, chat.post_message, chat.list_messages). Die Zahlen (like_count, comment_count) reisen mit
Stufe 1, die Kommentare selbst holt die Detailseite live.
"""
from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from . import anmeldung, konfig, signatur
from .modelle import FedPartner

# 02.12.2026: Likes, Kommentare (sozial_netz kommentar_in/like_in) und Meldungen (sozial_netz meldung_in: „nicht
# Pumpfoil", „unangemessen", Kommentar melden) reisen synchronisiert ueber Abgleich + Relay (Jan: „melden auch ueber das
# netzwerk nicht direkt"). Live bei der Heimat bleiben nur Like/Meldung an Spot-Beschreibungen (notiz_*).
NOTIZ_AKTIONEN = ("like", "melden")


# ------------------------------------------------------------------ Partner-Seite: eigener Nutzer handelt
def _akteur(u: models.User) -> dict:
    from .stufe1 import _abs, _land
    from . import kennung
    return {"id": kennung.fahrer(u.id), "name": u.display_name or "Foiler", "land": _land(u), "avatar": _abs(u.avatar_url)}


def _AUS_TEXT(p) -> str:
    """28.11.2026: bei einer Relay-Herkunft ist nichts „abgeschaltet" — es gibt nur keinen direkten Weg zur Heimat."""
    if getattr(p, "nur_relay", False):
        return "Likes und Kommentare gehen nur mit Servern, die direkt mit diesem verbunden sind — diese Session kam ueber einen anderen Server"
    return "Likes und Kommentare mit dieser Instanz sind abgeschaltet"


def _melder(user: models.User) -> dict:
    """Pseudonym des Melders je Knoten (stabil, nicht umkehrbar ohne unseren privaten Schluessel)."""
    import hashlib
    import hmac
    from cryptography.hazmat.primitives import serialization
    roh = konfig.privat().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                        serialization.NoEncryption())
    return {"id": "m-" + hmac.new(roh, f"melder:{user.id}".encode(), hashlib.sha256).hexdigest()[:24]}


def notiz_weiterleiten(db: Session, user: models.User, notiz_id: int, aktion: str) -> dict:
    """Like/Meldung eines eigenen Nutzers an einer Partner-Spot-Beschreibung an deren Heimat."""
    from .modelle import FedFremdSpotNotiz, FedNotizMein
    if aktion not in NOTIZ_AKTIONEN:
        raise HTTPException(404, "Not Found")
    n = db.get(FedFremdSpotNotiz, notiz_id)
    p = db.get(FedPartner, n.partner_id) if n else None
    if n is None or p is None or not p.aktiv:
        raise HTTPException(404, "unbekannt")
    if p.interaktionen is False:
        raise HTTPException(403, _AUS_TEXT(p))
    if user.social_allowed is False:
        raise HTTPException(403, "social_disabled")
    from .jugend import interaktion_sperre
    interaktion_sperre(user)                 # Review A13 (01.12.2026): ohne „Ja" / unter 16 nicht
    body = json.dumps({"akteur": _akteur(user)}).encode()
    try:
        r = signatur.anfrage(p, "POST", f"/fed/v1/spotnotiz/{n.schluessel}/{aktion}", body, timeout=15)
    except Exception:  # noqa: BLE001
        raise HTTPException(502, "Die andere Instanz ist gerade nicht erreichbar")
    if r.status_code != 200:
        raise HTTPException(r.status_code if r.status_code in (400, 403, 404) else 502, f"HTTP {r.status_code}")
    out = r.json()
    art = "like" if aktion == "like" else "melden"
    an = bool(out.get("liked") if aktion == "like" else out.get("reported"))
    row = db.query(FedNotizMein).filter_by(user_id=user.id, notiz_id=n.id, art=art).first()
    if an and row is None:
        db.add(FedNotizMein(user_id=user.id, notiz_id=n.id, art=art))
    elif not an and row is not None:
        db.delete(row)
    if aktion == "like" and out.get("like_count") is not None:
        n.likes = int(out["like_count"])
    db.commit()
    return out


def notiz_ausfuehren(db: Session, p: FedPartner, schluessel: str, aktion: str, d: dict) -> dict:
    """Heimat: Like/Meldung eines Partner-Fahrers an einer EIGENEN Spot-Beschreibung (Schatten-Konto handelt)."""
    from ..api import spotnotes
    if p.interaktionen is False:
        raise HTTPException(403, _AUS_TEXT(p))
    if aktion not in NOTIZ_AKTIONEN:
        raise HTTPException(404, "Not Found")
    try:
        spot_id, user_id = (int(x) for x in schluessel.split(":", 1))
    except ValueError:
        raise HTTPException(400, "schluessel")
    n = db.query(models.SpotNote).filter_by(spot_id=spot_id, user_id=user_id).first()
    if n is None or n.hidden:
        raise HTTPException(404, "unbekannt")
    from .jugend import interaktion_erlaubt
    if not interaktion_erlaubt(db.get(models.User, user_id)):
        raise HTTPException(404, "unbekannt")   # Review A13 (01.12.2026): nur an Verfasser mit „Ja", nie unter 16
    a = d.get("akteur") or {}
    if not a.get("id"):
        raise HTTPException(400, "akteur fehlt")
    gast = anmeldung.schatten_konto(db, p, str(a["id"]), a.get("name"), a.get("land"), a.get("avatar"))
    db.commit()
    if gast.blocked:
        raise HTTPException(403, "gesperrt")
    if aktion == "like":
        return spotnotes.like_note(n.id, user=gast, db=db)
    return spotnotes.report_note(n.id, user=gast, db=db)
