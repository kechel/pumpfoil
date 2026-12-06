"""REST: einen Anbieter-Fahrer in ein eigenes Konto umwandeln (02.12.2026, Jan: „REST-Erweiterungen bitte machen").

Ein per REST angelegter Fahrer hat kein Login (Platzhalter-Mail @rest.pumpfoil.org, zufaelliges Passwort). Der Anbieter
kann ihm eines verschaffen:

    POST   /fahrer/{externe_id}/konto  {"email"}  -> Einladung: Einmal-Link zum Passwort-Setzen an diese Adresse (202)
    GET    /fahrer/{externe_id}/konto             -> Stand (keins | eingeladen | abgelaufen)
    DELETE /fahrer/{externe_id}/konto             -> Einladung zuruecknehmen (der Link wird ungueltig)

Der Link ist der normale Passwort-Link des Servers (Tabelle password_resets, Seite /reset, POST /api/auth/reset-password),
nur 7 Tage statt 60 min gueltig. Bis der Fahrer dort ein Passwort setzt, bleibt alles wie bisher (der Anbieter handelt
weiter fuer ihn). Beim Setzen (Haken in api/auth.reset_password -> beim_passwort_setzen):
  * die Adresse wird die Anmelde-Adresse des Kontos (Kollision -> 409, nie eine Zusammenfuehrung),
  * die REST-Verknuepfung (Anbieter/externe_id, fremd_id-Zuordnungen) wird geloest — fuer den Anbieter ist der Fahrer weg
    (GET /fahrer/{id} -> 410 „umgewandelt", alle anderen Fahrer-Routen 404, PUT /fahrer/{id} -> 409),
  * Sessions, Einwilligungen (Register bleibt, Weg `rest`), Ausruestung, Teams, Uhren bleiben am Konto (gleiche user_id),
  * die Herkunft der bis dahin hochgeladenen Sessions bleibt „rest" (settings.rest_umgewandelt.bis_session, stufe1.py),
  * Ereignis `fahrer_umgewandelt` an den Anbieter (/ereignisse + Webhook-Anstoss).

Annahmen (02.12.2026, im Bericht an Jan): kopflose Knoten (FED_HEADLESS=1) lassen nur Admins an /api — dort gibt es keine
Anmeldung fuer Fahrer, die Umwandlung antwortet 409. Hoechstens 3 Einladungen je Fahrer und Stunde (Schutz vor Mail-Flut).
Die Adresse steht nur, solange die Einladung offen ist, in fed_rest_umwandlung; danach nur noch im Konto selbst.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base, get_db
from .rest import REST_DOMAIN, FedRestAnbieter, FedRestFahrer, FedRestSession, _fahrer, anbieter

router = APIRouter(tags=["federation-rest"])

GUELTIG = timedelta(days=7)
MAX_JE_STUNDE = 3
_PLATZHALTER = ("@" + REST_DOMAIN, "@gast.pumpfoil.org", "@rest.invalid")


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _utc(t: datetime | None) -> datetime | None:
    return t.replace(tzinfo=timezone.utc) if t is not None and t.tzinfo is None else t


class FedRestUmwandlung(Base):
    """Je Einladung eine Zeile (offen, zurueckgenommen, abgelaufen oder erledigt)."""
    __tablename__ = "fed_rest_umwandlung"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    externe_id: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)     # nur solange offen
    reset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)      # password_resets.id
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    laeuft_ab: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    abgebrochen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    erledigt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def _offen(db: Session, user_id: int) -> FedRestUmwandlung | None:
    return (db.query(FedRestUmwandlung)
            .filter(FedRestUmwandlung.user_id == user_id, FedRestUmwandlung.abgebrochen_at.is_(None),
                    FedRestUmwandlung.erledigt_at.is_(None))
            .order_by(FedRestUmwandlung.id.desc()).first())


def umgewandelt(db: Session, a: FedRestAnbieter, externe_id: str) -> FedRestUmwandlung | None:
    """Erledigte Umwandlung dieser externe_id bei diesem Anbieter (fuer 410/409 in rest.py)."""
    return (db.query(FedRestUmwandlung)
            .filter(FedRestUmwandlung.anbieter_id == a.id, FedRestUmwandlung.externe_id == externe_id,
                    FedRestUmwandlung.erledigt_at.isnot(None))
            .order_by(FedRestUmwandlung.id.desc()).first())


def umgewandelt_antwort(uw: FedRestUmwandlung) -> JSONResponse:
    return JSONResponse({"detail": "Fahrer in ein eigenes Konto umgewandelt", "status": "umgewandelt",
                         "externe_id": uw.externe_id, "fahrer_id": uw.user_id,
                         "umgewandelt": _utc(uw.erledigt_at).isoformat()}, status_code=410)


def _stand(uw: FedRestUmwandlung | None) -> dict:
    if uw is None:
        return {"status": "keins"}
    ab = _utc(uw.laeuft_ab)
    return {"status": "eingeladen" if ab > _jetzt() else "abgelaufen", "email": uw.email,
            "eingeladen": _utc(uw.angelegt_at).isoformat(), "laeuft_ab": ab.isoformat()}


def _zuruecknehmen(db: Session, uw: FedRestUmwandlung) -> None:
    uw.abgebrochen_at, uw.email = _jetzt(), None
    if uw.reset_id and (pr := db.get(models.PasswordReset, uw.reset_id)) is not None and pr.used_at is None:
        pr.used_at = _jetzt()             # Link ungueltig (reset_password nimmt nur unbenutzte)


def _vergeben(db: Session, email: str, user_id: int) -> bool:
    if db.query(models.User.id).filter(func.lower(models.User.email) == email, models.User.id != user_id).first():
        return True
    return db.query(FedRestUmwandlung.id).filter(
        func.lower(FedRestUmwandlung.email) == email, FedRestUmwandlung.user_id != user_id,
        FedRestUmwandlung.abgebrochen_at.is_(None), FedRestUmwandlung.erledigt_at.is_(None),
        FedRestUmwandlung.laeuft_ab > _jetzt()).first() is not None


def _mail(db: Session, u: models.User, email: str, token: str, ab: datetime) -> bool:
    from ..mailer import send_email
    from . import konfig
    link = f"{konfig.basis_url().rstrip('/')}/reset?token={token}"
    bis = ab.strftime("%d.%m.%Y")
    return send_email(
        email, f"Dein Konto bei {konfig.instanz()} — Passwort setzen / Set your password",
        f"Hallo,\n\ndeine Aufnahmen bei {konfig.instanz()} wurden bisher von einer Partner-Plattform fuer dich verwaltet. "
        f"Mit diesem Link (gueltig bis {bis}) setzt du ein Passwort und meldest dich danach selbst mit dieser Adresse an — "
        f"alle Sessions, Einwilligungen, Ausruestung und Teams bleiben erhalten:\n\n{link}\n\n"
        "Wenn du das nicht erwartet hast, ignoriere diese E-Mail; dann aendert sich nichts.\n\n"
        "---\n\n"
        f"Hello,\n\nyour sessions on {konfig.instanz()} have so far been managed for you by a partner platform. "
        f"Use this link (valid until {bis}) to set a password and sign in yourself with this address from then on — all "
        f"sessions, consents, equipment and teams are kept:\n\n{link}\n\n"
        "If you did not expect this, just ignore this e-mail and nothing changes.\n")


class KontoIn(BaseModel):
    email: EmailStr


@router.post("/fahrer/{externe_id}/konto", status_code=202)
def konto_einladen(externe_id: str, body: KontoIn, a: FedRestAnbieter = Depends(anbieter),
                   db: Session = Depends(get_db)) -> dict:
    """Einladung (bzw. neu senden — eine offene Einladung wird dabei ungueltig) an `email`."""
    from ..security import new_token, token_hash
    from . import konfig
    _f, u = _fahrer(db, a, externe_id)
    if konfig.kopflos():
        raise HTTPException(409, "Kopfloser Knoten: hier gibt es keine Anmeldung fuer Fahrer")
    email = str(body.email).strip().lower()
    if email.endswith(_PLATZHALTER):
        raise HTTPException(400, "email: Platzhalter-Adressen gehen nicht")
    if _vergeben(db, email, u.id):
        raise HTTPException(409, "email_vergeben: zu dieser Adresse gibt es schon ein Konto (keine Zusammenfuehrung)")
    juengst = db.query(func.count(FedRestUmwandlung.id)).filter(
        FedRestUmwandlung.user_id == u.id, FedRestUmwandlung.angelegt_at > _jetzt() - timedelta(hours=1)).scalar()
    if juengst >= MAX_JE_STUNDE:
        raise HTTPException(429, f"Hoechstens {MAX_JE_STUNDE} Einladungen je Fahrer und Stunde",
                            headers={"Retry-After": "3600"})
    if (alt := _offen(db, u.id)) is not None:
        _zuruecknehmen(db, alt)
    token, ab = new_token(32), _jetzt() + GUELTIG
    pr = models.PasswordReset(user_id=u.id, token=token_hash(token), expires_at=ab)
    db.add(pr)
    db.flush()
    uw = FedRestUmwandlung(anbieter_id=a.id, user_id=u.id, externe_id=externe_id, email=email, reset_id=pr.id, laeuft_ab=ab)
    db.add(uw)
    db.commit()
    return _stand(uw) | {"mail_versandt": _mail(db, u, email, token, ab)}


@router.get("/fahrer/{externe_id}/konto")
def konto_stand(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    _f, u = _fahrer(db, a, externe_id)
    return _stand(_offen(db, u.id))


@router.delete("/fahrer/{externe_id}/konto")
def konto_zuruecknehmen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    _f, u = _fahrer(db, a, externe_id)
    uw = _offen(db, u.id)
    if uw is not None:
        _zuruecknehmen(db, uw)
        db.commit()
    return {"status": "keins", "zurueckgenommen": uw is not None}


# ------------------------------------------------------------------------- Haken in api/auth.reset_password
def beim_passwort_setzen(db: Session, user: models.User, pr) -> None:
    """Wird beim Passwort-Setzen per Link aufgerufen (vor dem Commit). Gehoert der Link zu einer offenen Einladung, wird
    der REST-Fahrer hier zum normalen Konto. Ohne Einladung: nichts (normales Zuruecksetzen)."""
    uw = (db.query(FedRestUmwandlung)
          .filter(FedRestUmwandlung.reset_id == pr.id, FedRestUmwandlung.user_id == user.id,
                  FedRestUmwandlung.abgebrochen_at.is_(None), FedRestUmwandlung.erledigt_at.is_(None)).first())
    if uw is None or not uw.email:
        return
    if _vergeben(db, uw.email.lower(), user.id):
        raise HTTPException(409, "Zu dieser Adresse gibt es inzwischen ein anderes Konto")
    f = db.query(FedRestFahrer).filter_by(user_id=user.id, anbieter_id=uw.anbieter_id).first()
    a = db.get(FedRestAnbieter, uw.anbieter_id)
    bis = db.query(func.max(models.Session.id)).filter(models.Session.user_id == user.id).scalar() or 0
    s = json.loads(user.settings_json or "{}")
    s.pop("rest_anbieter", None)          # kein „ueber <Anbieter>" mehr; Herkunft alter Sessions bleibt (bis_session)
    s["rest_umgewandelt"] = {"anbieter": a.name if a else None, "bis_session": int(bis), "at": _jetzt().isoformat()}
    user.settings_json = json.dumps(s)
    user.email = uw.email.lower()
    sids = [i for (i,) in db.query(models.Session.id).filter(models.Session.user_id == user.id)]
    if sids:
        db.query(FedRestSession).filter(FedRestSession.anbieter_id == uw.anbieter_id,
                                        FedRestSession.session_id.in_(sids)).delete(synchronize_session=False)
    if f is not None:
        db.delete(f)
    uw.erledigt_at, uw.email = _jetzt(), None
    from .ereignisse import melden
    from .geaendert import nutzer_markieren
    melden(db, "fahrer_umgewandelt", {"externe_id": uw.externe_id, "fahrer_id": user.id,
                                      "zeit": uw.erledigt_at.isoformat()}, anbieter_id=uw.anbieter_id)
    nutzer_markieren(db, [user.id])       # Stufe 1 neu: Kennzeichen „ueber <Anbieter>" faellt weg
