"""Anmeldung ueber die Heimat-Instanz (wie „Mit Google anmelden", nur zwischen Pumpfoil-Instanzen).

Ablauf (Beispiel: Konto auf node1, Anmeldung auf node2):
  1. node2  GET /api/fed/anmelden/start?heimat=node1.pumpfoil.org
            -> Zustand im Cookie, Weiterleitung auf node1/federation/anmelden?ziel=node2.pumpfoil.org&state=…
  2. node1  Web-Seite /federation/anmelden: Nutzer ist dort angemeldet (sonst erst Login), sieht „node2 moechte dich
            anmelden" und bestaetigt -> POST /api/fed/anmelden/bestaetigen liefert eine von node1 signierte, 2 Minuten
            gueltige Bestaetigung (JWT, EdDSA) mit aud=node2 und dem state; die Seite springt zu node2 zurueck.
  3. node2  GET /api/fed/anmelden/rueckkehr?bestaetigung=… prueft Signatur (Schluessel aus fed_partner), aud, Ablauf,
            state gegen das Cookie und jti (nur einmal). Dann Gast-Konto suchen/anlegen und eigenes Token ausstellen.

Das Passwort kennt nur die Heimat. Das Gast-Konto hat kein Passwort (nicht anmeldbar ausser ueber diesen Weg) und eine
Platzhalter-Mail unter gast.pumpfoil.org. Uploads und Pairing gehoeren an die Heimat (Sperre: `ist_gast`).

Abschaltbar (Jan 20.11.2026: „die gast-anmeldung muss abschaltbar sein, weiss garnicht ob das ueberhaupt sinn macht" —
„oder je node oder so einstellbar"): Vorgabe je Richtung (`fed_gast_rein` = Fahrer anderer Knoten duerfen sich HIER
anmelden, `fed_gast_raus` = UNSERE Fahrer duerfen sich bei Partnern anmelden), Vorgabe AUS (Umgebung FED_GAST_VORGABE=1
schaltet beide an, z. B. im Testnetz); je Partner ueberschreibbar (fed_partner.gast_anmeldung: leer = Vorgabe, ja, nein).
Bestehende Gast-Konten bleiben; abgeschaltet gibt es nur keine neue Anmeldung.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import jwt
from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..security import create_access_token
from . import konfig
from .modelle import FedAnmeldeNonce, FedFremdNutzer, FedGastBei, FedPartner

GUELTIG = timedelta(minutes=2)
COOKIE = "fed_anmelde_state"


def _partner(db: Session, instanz: str) -> FedPartner:
    p = db.query(FedPartner).filter_by(instanz=(instanz or "").strip().lower(), aktiv=True).filter(FedPartner.nur_relay.isnot(True)).first()   # R2-F4/F24
    if not p:
        raise HTTPException(404, "Diese Instanz ist hier nicht als Partner eingetragen")
    return p


SCHALTER = {"rein": "fed_gast_rein", "raus": "fed_gast_raus"}


def vorgabe(db: Session, richtung: str) -> bool:
    import os
    from .auftritt import _lesen
    v = _lesen(db, SCHALTER[richtung], None)
    return bool(v) if v is not None else os.environ.get("FED_GAST_VORGABE") == "1"


def vorgabe_setzen(db: Session, richtung: str, an: bool, admin_id: int | None = None) -> bool:
    import json as _json
    from .auftritt import InstEinstellung, _jetzt
    e = db.get(InstEinstellung, SCHALTER[richtung]) or InstEinstellung(schluessel=SCHALTER[richtung], wert_json="null")
    e.wert_json, e.geaendert_at = _json.dumps(bool(an)), _jetzt()
    if hasattr(e, "geaendert_von"):
        e.geaendert_von = admin_id
    db.add(e)
    db.commit()
    return bool(an)


def erlaubt(db: Session, p: FedPartner, richtung: str) -> bool:
    """Gast-Anmeldung mit Partner p in dieser Richtung (rein: Fahrer von p hier; raus: unsere Fahrer bei p)?"""
    eigen = getattr(p, "gast_anmeldung", None)
    return bool(eigen) if eigen is not None else vorgabe(db, richtung)


def start(db: Session, heimat: str) -> RedirectResponse:
    p = _partner(db, heimat)
    if not erlaubt(db, p, "rein"):
        raise HTTPException(403, f"Anmeldung ueber {p.instanz} ist auf diesem Knoten abgeschaltet")
    state = secrets.token_urlsafe(24)
    ziel = f"{p.basis_url.rstrip('/')}/federation/anmelden?{urlencode({'ziel': konfig.instanz(), 'state': state})}"
    r = RedirectResponse(ziel, status_code=303)
    r.set_cookie(COOKIE, state, max_age=600, httponly=True, secure=konfig.basis_url().startswith("https"), samesite="lax")
    return r


def info(db: Session, ziel: str, user: models.User) -> dict:
    p = _partner(db, ziel)
    return {"ziel": p.instanz, "ziel_url": p.basis_url, "name": user.display_name, "heimat": konfig.instanz()}


def bestaetigen(db: Session, ziel: str, state: str, user: models.User) -> dict:
    from .jugend import interaktion_sperre
    # AUFTRAG-5 E5: keine Gast-Anmeldung unter 16 (Name/Bild gingen an den Partner). 01.12.2026 (Jan, drei Wahlen: „ohne
    # Einwilligung geht nichts raus, keine serveruebergreifende Interaktion"): auch nicht ohne Ja (fed_global True) —
    # vorher reichte die Altersgrenze, ein Fahrer ohne Einwilligung gab per Gast-Anmeldung Name, Land und Bild heraus.
    interaktion_sperre(user)
    if ist_gast(db, user):
        raise HTTPException(403, "Gast-Konten koennen sich nicht weiter anmelden — bitte ueber die Heimat")
    p = _partner(db, ziel)
    if not erlaubt(db, p, "raus"):
        raise HTTPException(403, f"Anmeldung bei {p.instanz} ist von hier aus abgeschaltet")
    if not state or len(state) > 100:
        raise HTTPException(400, "state fehlt")
    jetzt = datetime.now(timezone.utc)
    import json as _json
    try:
        land = ((_json.loads(user.settings_json) if user.settings_json else {}).get("land") or "").upper() or None
    except (ValueError, TypeError):
        land = None
    avatar = user.avatar_url
    if avatar and not avatar.startswith("http"):
        avatar = konfig.basis_url() + avatar
    claims = {"iss": konfig.instanz(), "sub": str(user.id), "aud": p.instanz, "iat": jetzt, "exp": jetzt + GUELTIG,
              "jti": secrets.token_urlsafe(24), "state": state,
              "name": user.display_name, "land": land, "avatar": avatar,
              # 01.12.2026: die Heimat bestaetigt die Einwilligung (oben geprueft). Der Partner merkt sie am Gast-Konto
              # (GAST_JA); ohne den Claim lehnt er die Anmeldung ab (seit 06.12.2026, alle Knoten schicken ihn).
              "ja": True}
    token = jwt.encode(claims, konfig.privat(), algorithm="EdDSA")
    gb = db.query(FedGastBei).filter_by(user_id=user.id, partner_id=p.id).first()
    if gb is None:
        db.add(FedGastBei(user_id=user.id, partner_id=p.id))
    else:
        gb.at = jetzt                     # AUFTRAG-3 L5: erneuert; nach haushalt.GAST_BEI_TAGE ohne Anmeldung weg
    db.commit()
    return {"weiter": f"{p.basis_url.rstrip('/')}/api/fed/anmelden/rueckkehr?{urlencode({'bestaetigung': token})}"}


def _freier_name(db: Session, name: str, heimat: str) -> str:
    basis = (name or "Foiler").strip()[:40]
    # Ohne Instanz im Namen (Jan 11.11.2026: wo jemand zuhause ist, sehen nur Admins)
    kandidaten = [basis] + [f"{basis[:34]}#{i}" for i in range(2, 50)]
    for k in kandidaten:
        if not db.query(models.User.id).filter(func.lower(models.User.display_name) == k.lower()).first():
            return k
    return f"Gast{secrets.randbelow(10**8)}"


def rueckkehr(db: Session, bestaetigung: str, cookie_state: str | None) -> RedirectResponse:
    try:
        roh = jwt.decode(bestaetigung, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise HTTPException(400, "Bestaetigung unlesbar")
    p = _partner(db, roh.get("iss") or "")
    try:
        c = jwt.decode(bestaetigung, konfig.lade_oeffentlich(p.schluessel), algorithms=["EdDSA"],
                       audience=konfig.instanz(), options={"require": ["exp", "iat", "jti", "sub", "aud", "iss"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, f"Bestaetigung ungueltig: {exc}")
    if not erlaubt(db, p, "rein"):
        raise HTTPException(403, f"Anmeldung ueber {p.instanz} ist auf diesem Knoten abgeschaltet")
    if not cookie_state or c.get("state") != cookie_state:
        raise HTTPException(401, "Anmeldung nicht von hier gestartet (state)")
    if db.get(FedAnmeldeNonce, c["jti"]):
        raise HTTPException(401, "Bestaetigung schon benutzt")
    if c.get("ja") is not True:
        # 06.12.2026 (Aufraeumen vor dem Livegang): vorher durften sich Gaeste aelterer Heimaten ohne Claim anmelden
        # (ohne Interaktion) — die gibt es nicht mehr; ohne bestaetigte Einwilligung kein Gast-Konto.
        raise HTTPException(403, "Heimat bestaetigt keine Einwilligung")
    db.add(FedAnmeldeNonce(jti=c["jti"]))

    user = schatten_konto(db, p, str(c["sub"]), c.get("name"), c.get("land"), c.get("avatar"))
    if user.blocked:
        raise HTTPException(403, "Konto gesperrt")
    gast_ja_setzen(user, True)
    db.commit()
    r = RedirectResponse(f"{konfig.basis_url()}/#token={create_access_token(user.id)}", status_code=303)
    r.delete_cookie(COOKIE)
    return r


GAST_DOMAIN = "gast.pumpfoil.org"


def gast_mail(remote: str, instanz: str) -> str:
    """Platzhalter-Mail des Gast-Kontos. Muss als E-Mail gueltig sein (ProfileOut prueft das; .invalid wird
    abgelehnt). Die Domain empfaengt nichts; Mails an GAST_DOMAIN nie verschicken."""
    # R2-F20 (Review 2): vorher f"fed-{remote}-{instanz . -> -}" — nicht eindeutig (node1.x / node1-x, remote "7-a"),
    # ein Partner mit passend gewaehltem Namen traf fremde Gast-/Schattenkonten (Loeschmarke loescht, Anmeldung
    # uebernimmt). Jetzt ein Hash ueber (Instanz, remote); Konten mit der alten Form werden beim naechsten Kontakt
    # ueber fed_fremd_nutzer (eindeutig je Partner + remote) umbenannt, nie mehr per Mail gesucht.
    import hashlib
    h = hashlib.sha256(f"{instanz.lower()}\n{remote}".encode()).hexdigest()[:32]
    return f"fed-{h}@{GAST_DOMAIN}"


def schatten_konto(db: Session, p: FedPartner, remote: str, name: str | None, land: str | None,
                   avatar: str | None) -> models.User:
    """Zeile in users fuer einen Fahrer einer Partner-Instanz (Gast-Login oder Chat-Gegenueber). Ohne Passwort,
    Platzhalter-Mail; Verbindung zur Heimat in fed_fremd_nutzer. Legt an oder aktualisiert Name/Land/Bild."""
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=remote).first()
    if n is None:
        n = FedFremdNutzer(partner_id=p.id, remote_id=remote)
        db.add(n)
    n.display_name = (name or "")[:80] or n.display_name
    n.land = (land or "")[:8] or n.land
    from .avatare import lokal
    n.avatar_url = lokal(db, (avatar or "")[:400] or None) or n.avatar_url   # Bild lokal (avatare.py)
    user = db.get(models.User, n.user_id) if n.user_id else None
    if user is not None and user.email != gast_mail(remote, p.instanz) and user.email.endswith("@" + GAST_DOMAIN):
        user.email = gast_mail(remote, p.instanz)      # R2-F20: alte, mehrdeutige Platzhalter-Mail ersetzen
    if user is None:
        # Gab es den Fahrer schon einmal (Loeschmarke entfernte nur fed_fremd_nutzer, das Gast-Konto blieb gesperrt
        # stehen)? Dann dieses Konto wieder nehmen — sonst scheitert die Platzhalter-Mail am Unique-Index. Die Mail ist
        # seit R2-F20 eindeutig je (Instanz, remote).
        user = db.query(models.User).filter_by(email=gast_mail(remote, p.instanz)).first()
        if user is not None:
            n.user_id = user.id         # Sperre bleibt, wie sie ist (koennte auch eine Moderation sein)
    if user is not None and n.avatar_url and user.avatar_url != n.avatar_url:
        user.avatar_url = n.avatar_url  # neues Profilbild der Heimat auch am Schatten-Konto (Jan 11.11.2026)
    if user is None:
        user = models.User(email=gast_mail(remote, p.instanz), password_hash="!",
                           display_name=_freier_name(db, n.display_name or "", p.instanz),
                           avatar_url=n.avatar_url or None)
        if n.land:
            import json as _json
            user.settings_json = _json.dumps({"land": n.land})
        db.add(user)
        db.flush()
        n.user_id = user.id
    return user


# 01.12.2026: Einwilligung eines Gasts, wie sie seine Heimat bei der letzten Anmeldung bestaetigt hat (Claim „ja").
# Bewusst NICHT fed_global: das Gast-Konto ist kein eigener Fahrer (ohne_ja_ids/raus_ids zaehlen nur eigene). Ein Widerruf
# daheim kommt als loeschung_konto (stufe1.konten_stand fuehrt nur Konten mit Ja) und loescht das Gast-Konto hier ganz.
GAST_JA = "fed_gast_ja"


def gast_ja_setzen(user: models.User, ja: bool) -> None:
    import json as _json
    try:
        s = _json.loads(user.settings_json or "{}")
    except ValueError:
        s = {}
    s[GAST_JA] = bool(ja)
    user.settings_json = _json.dumps(s)


def gast_ja(user) -> bool:
    import json as _json
    try:
        return _json.loads(getattr(user, "settings_json", None) or "{}").get(GAST_JA) is True
    except (ValueError, AttributeError):
        return False


def ist_gast(db: Session, user: models.User) -> bool:
    return db.query(FedFremdNutzer.id).filter_by(user_id=user.id).first() is not None


def gast_heimat(db: Session, user: models.User) -> dict | None:
    row = (db.query(FedFremdNutzer, FedPartner).join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id)
           .filter(FedFremdNutzer.user_id == user.id).first())
    if not row:
        return None
    n, p = row
    return {"heimat": p.instanz, "heimat_url": p.basis_url, "remote_id": n.remote_id,
            # Protokoll 9: Fahrer-Kennungen sind keine Seiten-Adressen mehr — nur alte Nummern verlinken
            "profil": f"{p.basis_url.rstrip('/')}/foiler/{n.remote_id}" if str(n.remote_id).isdigit() else None}
