"""REST-Schnittstelle Stufe 1 fuer Anbieter-Knoten (AUFTRAG-6, Jan 19.11.2026).

Ein Anbieter betreibt seinen eigenen Knoten headless: seine Plattform legt Fahrer an (Konten OHNE Login), laedt FIT/GPX/
TCX hoch, der Knoten wertet mit dem gemeinsamen Algorithmus aus und gibt die Stufe-1-Werte signiert ins Netz. Abrufen:
Auswertung je Session, Bestenlisten und Rekorde des Netzes (mit Partner-Zeilen), ETag fuer regelmaessiges Abholen.

Basis `/api/fed/rest/v1` (haengt am Federation-Router). Zugang: `Authorization: Bearer pfk_<praefix>_<geheim>`, je
Anbieter bis zu zwei gueltige Schluessel (Rotation), nur als SHA-256 gespeichert. Ein Anbieter sieht nur seine Fahrer.

Doku: server/app/federation/rest_doku.md. Rohdaten bleiben auf diesem Knoten; hinaus geht nur, was Stufe 1 ohnehin
ausgibt (stufe1.aktueller_stand, Erlaubt-Liste), mit Widerspruch, Netz-Privatsphaere und `netzweit` wie bei jedem Fahrer.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Query, APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models, regionen
from ..db import Base, get_db
from . import ereignisse as _ereignisse  # noqa: F401  Tabellen fed_rest_ereignis/-webhook beim Start anlegen

router = APIRouter(tags=["federation-rest"])

PRAEFIX = "pfk_"
MASTER_ANBIETER = "Betreiber"
MAX_SCHLUESSEL = 2


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------------------------------------------- Tabellen
class FedRestAnbieter(Base):
    __tablename__ = "fed_rest_anbieter"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    # Begrenzung je Anbieter (19.11.2026): Anfragen und Uploads je Minute; 0 = unbegrenzt
    max_anfragen_min: Mapped[int] = mapped_column(Integer, default=600, server_default="600")
    max_uploads_min: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    # (Spalte stufe2 vom 19.11.2026 ungenutzt — Stufe 2 ist ueber REST immer verfuegbar)
    stufe2: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class FedRestSchluessel(Base):
    __tablename__ = "fed_rest_schluessel"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), index=True)
    praefix: Mapped[str] = mapped_column(String(16), unique=True)
    hash: Mapped[str] = mapped_column(String(64))
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    laeuft_ab: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    zuletzt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    widerrufen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FedRestFahrer(Base):
    __tablename__ = "fed_rest_fahrer"
    __table_args__ = (UniqueConstraint("anbieter_id", "externe_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), index=True)
    externe_id: Mapped[str] = mapped_column(String(120))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedRestSession(Base):
    __tablename__ = "fed_rest_session"
    __table_args__ = (UniqueConstraint("anbieter_id", "fremd_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), index=True)
    fremd_id: Mapped[str] = mapped_column(String(160))
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)


class FedRestUpload(Base):
    """Upload-Auftrag: die Auswertung laeuft im Hintergrund (sie kann Minuten dauern, z. B. wenn Overpass haengt —
    Lauf 9, 19.11.2026: 70 s je Upload auf den Testknoten). Der Anbieter fragt `GET /uploads/{id}` ab."""
    __tablename__ = "fed_rest_upload"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    anbieter_id: Mapped[int] = mapped_column(ForeignKey("fed_rest_anbieter.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    fremd_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="wartet")   # wartet | laeuft | fertig | uebersprungen | fehler
    session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fehler_json: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    fertig_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ------------------------------------------------------------------------------------------- Schluessel (fed.py)
def _hash(schluessel: str) -> str:
    return hashlib.sha256(schluessel.encode()).hexdigest()


def anbieter_anlegen(db: Session, name: str) -> FedRestAnbieter:
    a = db.query(FedRestAnbieter).filter_by(name=name).first()
    if a is None:
        a = FedRestAnbieter(name=name, aktiv=True)
        db.add(a)
        db.flush()
    return a


def schluessel_anlegen(db: Session, anbieter: FedRestAnbieter, tage: int | None = 365) -> str:
    """Neuen Schluessel ausgeben (nur einmal im Klartext). Mehr als MAX_SCHLUESSEL gueltige -> der aelteste faellt weg."""
    gueltig = (db.query(FedRestSchluessel).filter_by(anbieter_id=anbieter.id, widerrufen_at=None)
               .order_by(FedRestSchluessel.angelegt_at).all())
    for alt in gueltig[:max(0, len(gueltig) - MAX_SCHLUESSEL + 1)]:
        alt.widerrufen_at = _jetzt()
    praefix = secrets.token_hex(4)
    klar = f"{PRAEFIX}{praefix}_{secrets.token_urlsafe(32)}"
    db.add(FedRestSchluessel(anbieter_id=anbieter.id, praefix=praefix, hash=_hash(klar),
                             laeuft_ab=(_jetzt() + timedelta(days=tage)) if tage else None))
    return klar


def schluessel_widerrufen(db: Session, praefix: str) -> bool:
    k = db.query(FedRestSchluessel).filter_by(praefix=praefix, widerrufen_at=None).first()
    if k is None:
        return False
    k.widerrufen_at = _jetzt()
    return True


_DROSSEL: dict[tuple[int, str], list[float]] = {}
_DROSSEL_LOCK = __import__("threading").Lock()


def drosseln(a: FedRestAnbieter, art: str = "anfrage") -> None:
    """Gleitendes 60-s-Fenster je Anbieter und Art (anfrage | upload), je Prozess. Zu viel -> 429 mit Retry-After."""
    grenze = int((a.max_uploads_min if art == "upload" else a.max_anfragen_min) or 0)
    if grenze <= 0:
        return
    jetzt = time.monotonic()
    with _DROSSEL_LOCK:
        liste = _DROSSEL.setdefault((a.id, art), [])
        while liste and jetzt - liste[0] > 60:
            liste.pop(0)
        if len(liste) >= grenze:
            warten = max(1, int(60 - (jetzt - liste[0])) + 1)
            raise HTTPException(429, f"Grenze erreicht: {grenze} {'Uploads' if art == 'upload' else 'Anfragen'} je Minute",
                                headers={"Retry-After": str(warten)})
        liste.append(jetzt)


def anbieter(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> FedRestAnbieter:
    a = _anbieter_pruefen(authorization, db)
    drosseln(a)
    return a


def _anbieter_pruefen(authorization: str | None, db: Session) -> FedRestAnbieter:
    """Zugang je Anfrage: Bearer-Schluessel -> Anbieter. Fehler sagen nicht, welcher Teil falsch war."""
    roh = (authorization or "").removeprefix("Bearer ").strip()
    # Master-Token des Betreibers (Jan 19.11.2026: „ein Betreiber verbindet sich mit seinem eigenen Node … einfach ein
    # Master-Token statt OAuth"): FED_REST_MASTER in .env, mindestens 32 Zeichen; Anbieter „Betreiber" (wird angelegt).
    import os
    master = os.environ.get("FED_REST_MASTER", "")
    if len(master) >= 32 and roh and hmac.compare_digest(roh.encode(), master.encode()):
        a = db.query(FedRestAnbieter).filter_by(name=MASTER_ANBIETER).first()
        if a is None:
            a = anbieter_anlegen(db, MASTER_ANBIETER)
            db.commit()
        if not a.aktiv:
            raise HTTPException(403, "Anbieter abgeschaltet")
        return a
    teile = roh.split("_")
    if not roh.startswith(PRAEFIX) or len(teile) < 3:
        raise HTTPException(401, "API-Schluessel fehlt oder ungueltig")
    k = db.query(FedRestSchluessel).filter_by(praefix=teile[1]).first()
    if (k is None or k.widerrufen_at is not None or not hmac.compare_digest(k.hash, _hash(roh))
            or (k.laeuft_ab is not None and k.laeuft_ab < _jetzt())):
        raise HTTPException(401, "API-Schluessel fehlt oder ungueltig")
    a = db.get(FedRestAnbieter, k.anbieter_id)
    if a is None or not a.aktiv:
        raise HTTPException(403, "Anbieter abgeschaltet")
    if k.zuletzt_at is None or _jetzt() - k.zuletzt_at > timedelta(minutes=5):
        k.zuletzt_at = _jetzt()          # nicht bei jeder Anfrage schreiben
        db.commit()
    return a


# ---------------------------------------------------------------------------------------------------- Fahrer
def _fahrer(db: Session, a: FedRestAnbieter, externe_id: str) -> tuple[FedRestFahrer, models.User]:
    f = db.query(FedRestFahrer).filter_by(anbieter_id=a.id, externe_id=externe_id).first()
    u = db.get(models.User, f.user_id) if f else None
    if f is None or u is None:
        raise HTTPException(404, "Fahrer unbekannt")
    return f, u


def ist_rest_fahrer(db: Session, user_id: int) -> bool:
    return db.query(FedRestFahrer.id).filter_by(user_id=user_id).first() is not None


ALTERSGRUPPEN = ("under13", "13-15", "16-17", "18+", "undisclosed")


class FahrerIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    # Land (ISO, 2 Buchstaben); fehlt = unveraendert, "" = entfernen (04.12.2026, Wunsch eines Plattform-Partners: vorher 422)
    land: str | None = Field(default=None, max_length=2)
    # Altersangabe (01.12.2026, Audit REST L9): wie die Alters-Abfrage der Apps (users.age_bracket). under13/13-15 =
    # unter 16 -> nichts verlaesst den Knoten (jugend.py), auch keine Zustimmung (403). Fehlt = unveraendert; ohne je eine
    # Angabe gilt die Sperre nicht (wie bei Web-Konten ohne Angabe). "" = Angabe entfernen.
    altersgruppe: str | None = Field(default=None, max_length=16)
    # Testfahrer (04.12.2026): wie die Testkonten des Knotens (users.hidden) — fuer alle anderen unsichtbar (Feed,
    # Bestenlisten, Rekorde, Performance Board, Karte, Chat) und nie im Netz. Fehlt = unveraendert.
    test: bool | None = None


# Platzhalter-Mail der REST-Fahrer (Konten ohne Anmeldung). Wie die Gaeste (anmeldung.GAST_DOMAIN) eine echte Domain, die
# nichts empfaengt: `@rest.invalid` (bis 21.11.2026) lehnt die E-Mail-Pruefung von ProfileOut ab (reservierte Endung) —
# /api/auth/me brach fuer diese Konten mit 500 ab. Der Mailversand schickt an beide Domains nie etwas (mailer.py).
REST_DOMAIN = "rest.pumpfoil.org"


def alte_mails_umstellen(db: Session) -> int:
    """Einmal beim Start: `…@rest.invalid` -> `…@rest.pumpfoil.org` (idempotent)."""
    n = 0
    for u in db.query(models.User).filter(models.User.email.like("%@rest.invalid")):
        u.email = u.email[: -len("rest.invalid")] + REST_DOMAIN
        n += 1
    if n:
        db.commit()
        import logging
        logging.getLogger(__name__).info("REST: %d Platzhalter-Mails von @rest.invalid auf @%s umgestellt", n, REST_DOMAIN)
    return n


def _fahrer_out(db: Session, f: FedRestFahrer, u: models.User) -> dict:
    from . import details_netz, jugend, netzprivat, relay2
    from .stufe1 import netz_privat
    n = db.query(models.Session.id).filter(models.Session.user_id == u.id, models.Session.deleted.isnot(True)).count()
    s = json.loads(u.settings_json or "{}")
    from .modelle import FedFreigabe, FedPartner
    freigaben = [{"instanz": p.instanz, "stufe": fg.stufe, "puls": bool(fg.puls)}
                 for fg, p in db.query(FedFreigabe, FedPartner).join(FedPartner, FedPartner.id == FedFreigabe.partner_id)
                 .filter(FedFreigabe.user_id == u.id, FedFreigabe.stufe >= 2)]
    return {"externe_id": f.externe_id, "fahrer_id": u.id, "name": u.display_name, "land": s.get("land"),
            "freigaben": freigaben,
            "netzweit": relay2.zustimmung(u) is True,
            "details_netzweit": bool(s.get("fed_details_netzweit")),
            "netz_privat": netz_privat(u), "sessions": n, "angelegt": f.angelegt_at.isoformat(),
            # 01.12.2026 (Stufe 1/2 vollstaendig): gewaehlte Stufe (0 = nicht teilnehmen, 1, 2), Netz-Privatsphaere getrennt
            # nach Wahl des Fahrers und Sperre des Knotens (`netz_privat` = wirksam, beides zusammen), Altersangabe
            "stufe": (2 if details_netz.zustimmung(u) else 1) if relay2.zustimmung(u) is True else 0,
            "netz_privat_fahrer": netzprivat.fahrer(u), "netz_privat_knoten": netzprivat.knoten(db),
            "altersgruppe": u.age_bracket, "unter_16": jugend.ist_jung(u), "test": bool(u.hidden)}


@router.get("/info")
def info(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    from . import konfig, netzprivat, sportarten
    from .register import FASSUNGEN
    from .stufe1 import NETZ_FELDER
    return {"sportarten": sportarten.lesen(db), "knoten": konfig.instanz(), "basis_url": konfig.basis_url(), "anbieter": a.name, "version": 1,
            "formate": ["fit", "gpx", "tcx", "fit.gz", "gpx.gz", "tcx.gz", "zip"],
            # 01.12.2026 (Review A8): nur, was /einwilligung wirklich annimmt (vorher netz:caption/foil -> 400)
            "einwilligung_arten": ["netzweit", "details_netzweit"] + [f"netz:{f}" for f in NETZ_FELDER] + ["netz:fahrtbild"],
            "textfassungen": FASSUNGEN,
            # 01.12.2026: was dieser Knoten ueberhaupt ins Netz laesst (gesperrte Felder kann kein Fahrer einschalten),
            # Vorgabe je Feld fuer Fahrer ohne eigene Wahl (an), die Texte selbst und die Altersgruppen
            "netz_privat_knoten": netzprivat.knoten(db), "netz_privat_vorgabe": dict(netzprivat.VORGABE_FAHRER),   # 01.12.2026: Puls aus (Art. 9)
            "stufen": [0, 1, 2], "texte": "/texte?sprache=<code>|alle", "altersgruppen": list(ALTERSGRUPPEN)}


@router.put("/fahrer/{externe_id}")
def fahrer_setzen(externe_id: str, body: FahrerIn, a: FedRestAnbieter = Depends(anbieter),
                  db: Session = Depends(get_db)) -> dict:
    from sqlalchemy.exc import IntegrityError
    if not (1 <= len(externe_id) <= 120):
        raise HTTPException(400, "externe_id 1-120 Zeichen")
    if body.land and not (len(body.land) == 2 and body.land.isascii() and body.land.isalpha()):
        raise HTTPException(400, "land: ISO-Code aus 2 Buchstaben, \"\" = entfernen")
    if body.altersgruppe and body.altersgruppe not in ALTERSGRUPPEN:
        raise HTTPException(400, "altersgruppe: " + " | ".join(ALTERSGRUPPEN))
    from .rest_konto import umgewandelt
    if (db.query(FedRestFahrer.id).filter_by(anbieter_id=a.id, externe_id=externe_id).first() is None
            and umgewandelt(db, a, externe_id) is not None):
        # 02.12.2026: der Fahrer hat ein eigenes Konto (rest_konto.py) — nicht still einen zweiten anlegen
        raise HTTPException(409, "Fahrer wurde in ein eigenes Konto umgewandelt")
    # Gleichzeitige Anfragen mit demselben Namen koennen dieselbe freie Nummer waehlen (Lauf 10: ein 500 von 995) ->
    # bei Kollision neu versuchen; dieselbe externe_id gleichzeitig = der zweite findet den ersten.
    for versuch in range(4):
        try:
            return _fahrer_setzen(db, a, externe_id, body)
        except IntegrityError:
            db.rollback()
            if versuch == 3:
                raise HTTPException(409, "Fahrer konnte nicht angelegt werden (Namenskollision), bitte erneut versuchen")
    raise HTTPException(500)


def _fahrer_setzen(db: Session, a: FedRestAnbieter, externe_id: str, body: FahrerIn) -> dict:
    from ..api.auth import next_free_display_name
    from ..security import hash_password
    f = db.query(FedRestFahrer).filter_by(anbieter_id=a.id, externe_id=externe_id).first()
    if f is None:
        # Anzeigenamen sind je Knoten eindeutig: bei Kollision durchnummerieren wie die Registrierung (Lauf 10)
        u = models.User(email=f"rest-{a.id}-{secrets.token_hex(8)}@{REST_DOMAIN}",
                        password_hash=hash_password(secrets.token_urlsafe(32)),
                        display_name=next_free_display_name(db, body.name.strip()))
        db.add(u)
        db.flush()
        f = FedRestFahrer(anbieter_id=a.id, externe_id=externe_id, user_id=u.id)
        db.add(f)
    else:
        u = db.get(models.User, f.user_id)
        if (u.display_name or "").lower() != body.name.strip().lower():
            u.display_name = next_free_display_name(db, body.name.strip())
    s = json.loads(u.settings_json or "{}")
    if body.land == "":
        s.pop("land", None)
    elif body.land:
        s["land"] = body.land.upper()
    s["rest_anbieter"] = a.name           # Kennzeichen „ueber <Anbieter>"
    u.settings_json = json.dumps(s)
    alter_neu = body.altersgruppe is not None and (body.altersgruppe or None) != u.age_bracket
    test_neu = body.test is not None and bool(body.test) != bool(u.hidden)
    if test_neu:
        u.hidden = bool(body.test)
    if alter_neu:
        # wie die Alters-Abfrage der Apps (api/auth.set_age_range): unter 13 zusaetzlich ohne Social-Funktionen
        u.age_bracket = body.altersgruppe or None
        u.social_allowed = u.age_bracket != "under13"
    db.commit()
    if alter_neu or test_neu:
        from . import abgleich, ausgabe
        from .geaendert import nutzer_markieren
        nutzer_markieren(db, [u.id])      # age_bracket/hidden: Ausgabe (Jugendsperre, Testfahrer) neu rechnen
        db.commit()
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    return _fahrer_out(db, f, u)


@router.get("/fahrer/{externe_id}")
def fahrer_lesen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)):
    if db.query(FedRestFahrer.id).filter_by(anbieter_id=a.id, externe_id=externe_id).first() is None:
        from .rest_konto import umgewandelt, umgewandelt_antwort
        if (uw := umgewandelt(db, a, externe_id)) is not None:
            return umgewandelt_antwort(uw)        # 410: eigenes Konto (02.12.2026)
    f, u = _fahrer(db, a, externe_id)
    return _fahrer_out(db, f, u)


@router.delete("/fahrer/{externe_id}")
def fahrer_loeschen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Kontoloeschung wie „Konto loeschen" (DSGVO absolut); das Netz bekommt die Loeschmarken im naechsten Takt."""
    from .. import loeschung
    _f, u = _fahrer(db, a, externe_id)
    loeschung.konto_loeschen(db, u)
    return {"geloescht": True}


class EinwilligungIn(BaseModel):
    art: str
    wert: str                     # erteilt | widerrufen
    zeitpunkt: datetime | None = None      # beim Anbieter (wann der Fahrer zugestimmt hat)
    textfassung: str | None = Field(default=None, max_length=80)   # welchen Text der Fahrer gesehen hat
    # 01.12.2026: Netz-Privatsphaere, die der Fahrer mit dem Ja gewaehlt hat ({ort, uhrzeit, puls}: bool), nur bei art
    # netzweit/details_netzweit + erteilt. Beim ERSTEN Ja werden alle Felder wie im Web-Zustimmungsdialog ausdruecklich
    # ins Register eingetragen, vom Knoten gesperrte als aus; fehlt das Feld, gilt die bisherige Wahl (Vorgabe an).
    netz_privat: dict[str, bool] | None = None


def textfassung_pruefen(art: str, textfassung: str | None) -> None:
    from .register import FASSUNGEN
    aktuell = FASSUNGEN.get(art.split(":", 1)[0])
    if textfassung and textfassung != aktuell:
        raise HTTPException(409, f"textfassung veraltet, aktuell {aktuell}")


def einwilligung_anwenden(db: Session, a: FedRestAnbieter, u: models.User, art: str, an: bool,
                          zeitpunkt: datetime | None, netz_privat: dict | None = None) -> None:
    """Eine Zustimmung bzw. einen Widerruf wirksam machen — dieselben Funktionen wie im Web, Register mit Weg `rest`,
    Anbieter und Zeitpunkt beim Anbieter (keine IP). Committet und stoesst die Ausgabe an.

    01.12.2026: Jugendsperre wie im Web (unter 16 kein Ja, 403), vom Knoten gesperrte Netz-Felder lassen sich nicht
    einschalten (409 `knoten_gesperrt:<feld>`), und beim ersten Ja wird die Netz-Privatsphaere ausdruecklich festgehalten
    (netzprivat.fahrer_setzen mit beim_ja) — Einwilligung und Technik stimmen damit ueberein wie im Web."""
    from . import abgleich, ausgabe, details_netz, jugend, netzprivat, relay2
    from .geaendert import nutzer_markieren
    from .register import eintragen, neu_ja_pruefen
    from .stufe1 import NETZ_FELDER
    feld = art[5:] if art.startswith("netz:") else None
    if feld == "fahrtbild":                    # Bild der Fahrtform (03.12.2026): eigene Wahl, kein Netz-Feld des Knotens
        from . import formbild
        formbild.fahrer_setzen(db, u, bool(an), weg="rest",
                               details={"anbieter": a.name, "zeitpunkt_anbieter": zeitpunkt.isoformat() if zeitpunkt else None})
        return {"art": art, "wert": "erteilt" if an else "widerrufen"}
    if art not in ("netzweit", "details_netzweit") and feld not in NETZ_FELDER:
        raise HTTPException(400, "art unbekannt")
    details = {"anbieter": a.name, "zeitpunkt_anbieter": zeitpunkt.isoformat() if zeitpunkt else None}
    s = json.loads(u.settings_json or "{}")
    war_ja = s.get("fed_global") is True
    if an:
        jugend.sperre(u)
    if an and feld and not netzprivat.knoten(db)[feld]:
        raise HTTPException(409, f"knoten_gesperrt:{feld}")
    # erneutes Ja hoechstens 1 h nach dem letzten Widerruf (21.11.2026)
    if an and art == "netzweit" and not war_ja:
        neu_ja_pruefen(db, u.id, "netzweit")
    if an and art == "details_netzweit" and s.get("fed_details_netzweit") is not True:
        neu_ja_pruefen(db, u.id, "details_netzweit", *(() if war_ja else ("netzweit",)))
    if art == "netzweit":
        # 21.11.2026: „Ja, ich nehme an den weltweiten Ranglisten teil" — ohne dieses Ja geht nichts vom Fahrer raus
        relay2.zustimmung_setzen(db, u, an, weg="rest", details=details)
    elif art == "details_netzweit":
        if an or details_netz.zustimmung(u):        # Widerruf ohne Ja: nichts zu tun (wie das Register)
            details_netz.zustimmung_setzen(db, u, an, weg="rest", details=details)
    else:
        np_ = s.get("netz_privat") or {}
        np_[feld] = an
        s["netz_privat"] = np_
        u.settings_json = json.dumps(s)
        eintragen(db, u.id, art, "erteilt" if an else "widerrufen", details, weg="rest")
    if an and feld is None and (not war_ja or netz_privat is not None):
        db.refresh(u)
        netzprivat.fahrer_setzen(db, u, netz_privat or {}, beim_ja=not war_ja, weg="rest", details=details)
    nutzer_markieren(db, [u.id])          # Ausgabe fuer diesen Fahrer neu rechnen
    db.commit()
    if ausgabe.aktualisieren(db):
        abgleich.anstossen(db)


@router.post("/fahrer/{externe_id}/einwilligung")
def einwilligung(externe_id: str, body: EinwilligungIn, a: FedRestAnbieter = Depends(anbieter),
                 db: Session = Depends(get_db)) -> dict:
    """Zustimmung oder Widerruf melden. Nur anhaengen (Register, Weg `rest`) — mit Anbieter und Zeitpunkt beim Anbieter.

    01.12.2026 (Review A1/A8): „netzweit" und „details_netzweit" laufen ueber dieselben Funktionen wie im Web
    (relay2/details_netz.zustimmung_setzen) — ein Widerruf hat damit dieselben Folgen (Abmelden von Events, Austritt aus
    Teams anderer Knoten, automatische Event-Teilnahmen enden). Keine IP mehr im Register (register.py: datensparsam).
    Eine angegebene `textfassung` muss die aktuelle sein (409 wie bei den Teams)."""
    from . import relay2
    f, u = _fahrer(db, a, externe_id)
    if body.wert not in ("erteilt", "widerrufen"):
        raise HTTPException(400, "wert: erteilt | widerrufen")
    from .stufe1 import NETZ_FELDER
    if body.art not in ("netzweit", "details_netzweit", "netz:fahrtbild") and body.art.removeprefix("netz:") not in NETZ_FELDER:
        raise HTTPException(400, "art unbekannt")
    textfassung_pruefen(body.art, body.textfassung)
    einwilligung_anwenden(db, a, u, body.art, body.wert == "erteilt", body.zeitpunkt, body.netz_privat)
    db.refresh(u)
    return _fahrer_out(db, f, u) | {"netzweit": relay2.zustimmung(u) is True}


@router.get("/fahrer/{externe_id}/einwilligungen")
def einwilligungen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    from . import register
    _f, u = _fahrer(db, a, externe_id)
    return register.verlauf(db, u.id)


class UhrIn(BaseModel):
    code: str


@router.post("/fahrer/{externe_id}/uhr")
def uhr_koppeln(externe_id: str, body: UhrIn, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Federation-Uhr koppeln (20.11.2026): der Fahrer liest den Code von der Uhr ab (z. B. ABC234-3), der Anbieter
    reicht ihn durch. Die Uhr bekommt diesen Knoten als Heimat und laedt danach hierher hoch."""
    from . import uhr_kopplung
    _f, u = _fahrer(db, a, externe_id)
    r = uhr_kopplung.koppeln(db, u, body.code)
    return {"ok": True, "geraet_id": r.get("device_id"), "label": r.get("label"), "platform": r.get("platform")}


@router.get("/fahrer/{externe_id}/uhren")
def uhren(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Gekoppelte Uhren des Fahrers; `verbunden` = die Uhr hat ihr Token abgeholt bzw. sich schon gemeldet."""
    _f, u = _fahrer(db, a, externe_id)
    q = (db.query(models.DeviceToken).filter(models.DeviceToken.user_id == u.id, models.DeviceToken.revoked_at.is_(None))
         .order_by(models.DeviceToken.id).all())
    return {"uhren": [{"geraet_id": d.id, "label": d.label, "platform": d.platform, "verbunden": d.last_seen_at is not None,
                       "zuletzt": d.last_seen_at.isoformat() if d.last_seen_at else None} for d in q]}


@router.delete("/fahrer/{externe_id}/uhren/{geraet_id}")
def uhr_entfernen(externe_id: str, geraet_id: int, a: FedRestAnbieter = Depends(anbieter),
                  db: Session = Depends(get_db)) -> dict:
    """Uhr abkoppeln (Widerruf wie im Web: Token ungueltig, alte Sessions behalten die Zuordnung)."""
    from datetime import datetime, timezone
    _f, u = _fahrer(db, a, externe_id)
    d = db.get(models.DeviceToken, geraet_id)
    if d is None or d.user_id != u.id:
        raise HTTPException(404, "Uhr nicht gefunden")
    if d.revoked_at is None:
        d.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------------------------------- Sessions
def _netz_eintrag(db: Session, s: models.Session) -> dict | None:
    """Was Stufe 1 fuer diese Session gerade ins Netz gibt (genau die Erlaubt-Liste), oder None (nicht im Austausch)."""
    from .stufe1 import ERLAUBT, aktueller_stand
    sessions, _n = aktueller_stand(db, nur_nutzer={s.user_id})
    from . import kennung
    d = sessions.get(kennung.netz(s.id))                 # Protokoll 6: Schluessel sind Netz-Kennungen
    return {k: v for k, v in d.items() if k in ERLAUBT["session"]} if d else None


def _session_out(db: Session, s: models.Session, fremd_id: str | None) -> dict:
    ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    return {"id": s.id, "session_uuid": s.session_uuid, "fremd_id": fremd_id,
            "start": s.started_at.isoformat() if s.started_at else None, "sport": s.sport_class,
            "status": s.status, "erkennung": ar.detection if ar else None,
            "laeufe": ar.num_runs if ar else None, "netz": _netz_eintrag(db, s),
            # 02.12.2026 (rest_messung.py): nur Kennzahlen des Betreibers, nie in Wertungen oder im Netz
            "eigene_messung": (s.data_quality or "ok") == "betreiber",
            # 01.12.2026: was der Anbieter per PATCH /sessions/{id} setzen kann (wie die Session-Seite im Web)
            "meta": _session_meta(s)}


def _session_meta(s: models.Session) -> dict:
    from ..api.ausruestung import ids_lesen
    return {"caption": s.caption, "foil_id": s.foil_id, "board_id": s.board_id, "stab_id": s.stab_id,
            "mast_len_cm": s.mast_len_cm, "shim_deg": s.shim_deg, "ausruestung_ids": ids_lesen(s.ausruestung_json),
            "rider_weight_kg": s.rider_weight_kg, "ort_sichtbarkeit": s.ort_sichtbarkeit, "placement": s.placement,
            "sport": s.sport_class, "sport_quelle": s.sport_source, **_nennung_meta(s), **_fremdpumps_meta(s)}


def _fremdpumps_meta(s: models.Session) -> dict:
    from sqlalchemy.orm import object_session
    from . import fremdpumps
    db = object_session(s)
    e = fremdpumps.je_session(db, [s.id]).get(s.id) if db is not None else None
    return {"pumps_laut_anbieter": e["runden"] if e else None}


def _nennung_meta(s: models.Session) -> dict:
    """Herkunft + Geraet (Stufe 1, nennung.py, 03.12.2026) — so, wie der Anbieter sie gesetzt hat."""
    from sqlalchemy.orm import object_session
    from . import nennung
    db = object_session(s)
    n = nennung.je_session(db, [s.id]).get(s.id) if db is not None else None
    return {"quelle": (n or {}).get("quelle"), "geraet": (n or {}).get("geraet"), "gps": (n or {}).get("gps")}


def _eigene_session(db: Session, a: FedRestAnbieter, sid: int) -> models.Session:
    s = db.get(models.Session, sid)
    if (s is None or s.deleted or not db.query(FedRestFahrer.id).filter_by(anbieter_id=a.id, user_id=s.user_id).first()):
        raise HTTPException(404, "Session unbekannt")
    return s


_ARBEITER = None
HAENGT_NACH = timedelta(minutes=30)        # laeuft ein Auftrag laenger (Neustart mittendrin), gilt er als abgebrochen


def _arbeiter():
    """Auswertungen gleichzeitig je Prozess: FED_REST_ARBEITER, Vorgabe 2 (kleine Knoten, 2 vCPU). Lauf 10 mit Accel-FIT:
    ~8–9 Sessions/min je Knoten mit 2 — mehr Arbeiter lohnen nur mit mehr Kernen."""
    global _ARBEITER
    if _ARBEITER is None:
        import os
        from concurrent.futures import ThreadPoolExecutor
        _ARBEITER = ThreadPoolExecutor(max_workers=max(1, int(os.environ.get("FED_REST_ARBEITER", "2"))),
                                       thread_name_prefix="rest-upload")
    return _ARBEITER


def _auswerten(upload_id: int, data: bytes, dateiname: str | None, nenn: dict | None = None) -> None:
    """Im Hintergrund: Import + Auswertung wie beim Datei-Upload der Web-Seite, eigene DB-Verbindung."""
    from ..api.sessions import _upload_fit_sync
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        j = db.get(FedRestUpload, upload_id)
        u = db.get(models.User, j.user_id) if j else None
        if j is None or u is None:
            return
        j.status = "laeuft"
        db.commit()
        try:
            r = _upload_fit_sync(data, dateiname, u, db, None, False, False, None)
        except HTTPException as exc:
            j.status, j.fehler_json = "fehler", json.dumps({"status": exc.status_code, "detail": exc.detail})[:2000]
        except Exception as exc:  # noqa: BLE001 - der Auftrag meldet den Fehler, statt still zu verschwinden
            db.rollback()
            j = db.get(FedRestUpload, upload_id)
            j.status, j.fehler_json = "fehler", json.dumps({"detail": f"{type(exc).__name__}: {exc}"})[:2000]
        else:
            if isinstance(r, dict):
                j.status, j.fehler_json = "uebersprungen", json.dumps(r, default=str)[:2000]
            else:
                j.status, j.session_id = "fertig", r.id
                if nenn:
                    from . import nennung
                    nennung.setzen(db, r.id, **nenn)
                try:                                     # Pumps laut Uhr der Plattform (FIT-Runden), 03.12.2026
                    from . import fremdpumps
                    a_ = db.get(FedRestAnbieter, j.anbieter_id)
                    fremdpumps.aus_fit(db, r.id, data, a_.name if a_ else "?")
                except Exception:  # noqa: BLE001
                    __import__("logging").getLogger(__name__).info("Fremdpumps fuer Session %s nicht gelesen", r.id, exc_info=True)
                if j.fremd_id:
                    db.query(FedRestSession).filter_by(anbieter_id=j.anbieter_id, fremd_id=j.fremd_id).delete()
                    db.add(FedRestSession(anbieter_id=j.anbieter_id, fremd_id=j.fremd_id, session_id=r.id))
        j.fertig_at = _jetzt()
        from .ereignisse import melden
        melden(db, "upload.fertig" if j.status == "fertig" else "upload.fehler",
               {"upload_id": j.id, "fremd_id": j.fremd_id, "status": j.status, "session_id": j.session_id},
               anbieter_id=j.anbieter_id)
        db.commit()
    finally:
        db.close()
    from .ereignisse import zustellen                # Webhook sofort anstossen (sonst spaetestens im naechsten Takt)
    zustellen()


def _upload_out(db: Session, j: FedRestUpload) -> dict:
    if j.status in ("wartet", "laeuft") and _jetzt() - j.angelegt_at > HAENGT_NACH:
        j.status, j.fehler_json, j.fertig_at = "fehler", json.dumps({"detail": "abgebrochen (Neustart?)"}), _jetzt()
        db.commit()
    out = {"upload_id": j.id, "status": j.status, "fremd_id": j.fremd_id, "angelegt": j.angelegt_at.isoformat(),
           "fertig": j.fertig_at.isoformat() if j.fertig_at else None}
    if j.fehler_json:
        out["fehler"] = json.loads(j.fehler_json)
    if j.session_id and (s := db.get(models.Session, j.session_id)) is not None and not s.deleted:
        out["session"] = _session_out(db, s, j.fremd_id)
    return out


def _upload_anlegen(authorization: str | None, externe_id: str, fid: str | None, data: bytes,
                    dateiname: str | None, nenn: dict | None = None) -> tuple[int, dict, int | None]:
    """Im Threadpool, eigene kurze DB-Sitzung: Zugang, Fahrer, Idempotenz, Auftrag anlegen. -> (HTTP-Status, Antwort, id)."""
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        a = anbieter(authorization, db)
        drosseln(a, "upload")
        _f, u = _fahrer(db, a, externe_id)
        if fid:
            alt = db.query(FedRestSession).filter_by(anbieter_id=a.id, fremd_id=fid).first()
            if alt is not None and (s := db.get(models.Session, alt.session_id)) is not None and not s.deleted:
                if nenn:                        # wiederholter Upload: Herkunft/Geraet nachziehen
                    from . import nennung
                    nennung.setzen(db, s.id, **nenn)
                    db.commit()
                return 200, {"status": "fertig", "neu": False, "session": _session_out(db, s, fid)}, None
            offen = (db.query(FedRestUpload).filter(FedRestUpload.anbieter_id == a.id, FedRestUpload.fremd_id == fid,
                                                    FedRestUpload.status.in_(("wartet", "laeuft"))).first())
            if offen is not None:
                return 202, _upload_out(db, offen) | {"neu": False}, None
        j = FedRestUpload(anbieter_id=a.id, user_id=u.id, fremd_id=fid, status="wartet")
        db.add(j)
        db.commit()
        jid = j.id
    finally:
        db.close()
    _arbeiter().submit(_auswerten, jid, data, dateiname, nenn or None)
    return 202, {}, jid


def _upload_stand(jid: int) -> tuple[bool, int, dict]:
    """Im Threadpool, eigene kurze DB-Sitzung: (fertig?, HTTP-Status, Antwort)."""
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        j = db.get(FedRestUpload, jid)
        out = _upload_out(db, j) | {"neu": True}
        if j.status in ("wartet", "laeuft"):
            return False, 202, out
        if j.status == "fehler":
            return True, (422 if (out.get("fehler") or {}).get("status") in (400, 413) else 500), out
        return True, (422 if j.status == "uebersprungen" else 200), out
    finally:
        db.close()


def _zugang_vorab(authorization: str | None) -> None:
    """Im Threadpool, eigene kurze DB-Sitzung: nur den Schluessel pruefen (401/403), ohne die Grenzen zu zaehlen — das
    macht _upload_anlegen wie bisher."""
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        _anbieter_pruefen(authorization, db)
    finally:
        db.close()


_UPLOAD_FORM = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["datei"], "properties": {
        "datei": {"type": "string", "format": "binary"}, "fremd_id": {"type": "string"},
        "warten": {"type": "integer", "default": 0},
        "quelle": {"type": "string", "maxLength": 40}, "geraet": {"type": "string", "maxLength": 40},
        "gps": {"type": "boolean", "description": "false = nichts von der Spur ins Netz (auch kein Bild der Fahrtform)"}}}}}}}


@router.post("/fahrer/{externe_id}/sessions", openapi_extra=_UPLOAD_FORM)
async def session_hochladen(externe_id: str, request: Request, response: Response,
                            authorization: str | None = Header(None)) -> dict:
    """FIT/GPX/TCX (auch .gz/.zip) hochladen. Ausgewertet wird im Hintergrund: Antwort 202 mit `upload_id`, Stand ueber
    `GET /uploads/{upload_id}`. `warten` (0–120 s): so lange auf das Ergebnis warten, dann 200 mit Session — oder 202.
    `fremd_id` (Session-ID beim Anbieter) macht den Aufruf wiederholbar: dieselbe fremd_id = dieselbe Session.

    Lauf 10 (19.11.2026): die Ereignisschleife fasst die DB NIE an — vorher hielten angehaltene Anfragen offene
    Transaktionen, waehrend eine synchrone Abfrage in der Schleife auf eine freie Verbindung wartete; node1 hing."""
    import asyncio
    from starlette.concurrency import run_in_threadpool
    from starlette.datastructures import UploadFile as _Datei
    from ..api.sessions import MAX_FIT_BYTES
    # 01.12.2026 (Review A8): erst der Schluessel, dann die Datei — vorher las FastAPI das Formular (bis 25 MB) schon vor
    # jeder Pruefung, also auch fuer Anfragen ohne gueltigen Schluessel. Deshalb Formular hier von Hand statt File()/Form().
    await run_in_threadpool(_zugang_vorab, authorization)
    try:
        if int(request.headers.get("content-length") or 0) > MAX_FIT_BYTES + 64 * 1024:
            raise HTTPException(413, "Datei zu gross")
    except ValueError:
        raise HTTPException(400, "Content-Length")
    try:
        form = await request.form(max_files=1, max_fields=10)
    except Exception:  # noqa: BLE001 — kaputtes/fehlendes multipart
        raise HTTPException(422, "multipart/form-data mit Feld `datei` erwartet")
    datei = form.get("datei")
    if not isinstance(datei, _Datei):
        raise HTTPException(422, "Feld `datei` fehlt")
    try:
        warten = int(form.get("warten") or 0)
    except (TypeError, ValueError):
        raise HTTPException(422, "warten: Zahl")
    fremd_id = form.get("fremd_id")
    from . import nennung                     # Herkunft + Geraet (Stufe 1, 03.12.2026) — vor dem Auftrag pruefen
    nenn = {}
    for feld in ("quelle", "geraet"):
        if isinstance(form.get(feld), str):
            try:
                nenn[feld] = nennung.pruefen(form.get(feld), feld)
            except ValueError as exc:
                await form.close()
                raise HTTPException(422, str(exc))
    if isinstance(form.get("gps"), str):
        g = form.get("gps").strip().lower()
        if g not in ("true", "false", "1", "0"):
            await form.close()
            raise HTTPException(422, "gps: true oder false")
        nenn["gps"] = g in ("true", "1")
    data = await datei.read(MAX_FIT_BYTES + 1)
    await form.close()
    if not data:
        raise HTTPException(400, "Datei leer")
    if len(data) > MAX_FIT_BYTES:
        raise HTTPException(413, "Datei zu gross")
    fid = (str(fremd_id) if isinstance(fremd_id, str) else "").strip()[:160] or None
    status_, out, jid = await run_in_threadpool(_upload_anlegen, authorization, externe_id, fid, data, datei.filename, nenn)
    if jid is not None:
        ende = asyncio.get_running_loop().time() + max(0, min(int(warten or 0), 120))
        while True:
            fertig, status_, out = await run_in_threadpool(_upload_stand, jid)
            if fertig or asyncio.get_running_loop().time() >= ende:
                break
            await asyncio.sleep(0.5)
    response.status_code = status_
    return out


@router.get("/uploads/{upload_id}")
def upload_lesen(upload_id: int, response: Response, a: FedRestAnbieter = Depends(anbieter),
                 db: Session = Depends(get_db)) -> dict:
    j = db.get(FedRestUpload, upload_id)
    if j is None or j.anbieter_id != a.id:
        raise HTTPException(404, "Upload unbekannt")
    out = _upload_out(db, j)
    if j.status in ("wartet", "laeuft"):
        response.status_code = 202
    return out


@router.get("/fahrer/{externe_id}/sessions")
def sessions_liste(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> list[dict]:
    _f, u = _fahrer(db, a, externe_id)
    fremd = {sid: fid for sid, fid in db.query(FedRestSession.session_id, FedRestSession.fremd_id).filter_by(anbieter_id=a.id)}
    out = []
    for s in (db.query(models.Session).filter(models.Session.user_id == u.id, models.Session.deleted.isnot(True))
              .order_by(models.Session.started_at.desc()).limit(500)):
        ar = db.query(models.AnalysisResult.num_runs, models.AnalysisResult.foiling_distance_m).filter_by(session_id=s.id).first()
        out.append({"id": s.id, "fremd_id": fremd.get(s.id), "start": s.started_at.isoformat() if s.started_at else None,
                    "sport": s.sport_class, "status": s.status, "laeufe": ar[0] if ar else None,
                    "foil_strecke_m": ar[1] if ar else None, "eigene_messung": (s.data_quality or "ok") == "betreiber"})
    return out


@router.get("/sessions/{sid}")
def session_lesen(sid: int, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    s = _eigene_session(db, a, sid)
    fid = db.query(FedRestSession.fremd_id).filter_by(anbieter_id=a.id, session_id=s.id).scalar()
    return _session_out(db, s, fid)


@router.delete("/sessions/{sid}")
def session_loeschen(sid: int, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    from ..api.sessions import _loeschen
    s = _eigene_session(db, a, sid)
    _loeschen(db, s)
    db.query(FedRestSession).filter_by(anbieter_id=a.id, session_id=s.id).delete()
    db.commit()
    return {"geloescht": True}


_ERSATZ_FORM = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["datei"], "properties": {
        "datei": {"type": "string", "format": "binary"},
        "gps": {"type": "boolean", "default": True,
                "description": "false = nur die Zeichnung ins Netz, ohne Spur/Laufspuren/Punkte"}}}}}}}


def _ersatz_setzen(authorization: str | None, sid: int, roh: bytes, gps: bool) -> dict:
    from ..db import SessionLocal
    from . import ersatzbild
    db = SessionLocal()
    try:
        a = _anbieter_pruefen(authorization, db)
        s = _eigene_session(db, a, sid)
        try:
            return {"session_id": s.id, **ersatzbild.setzen(db, s.id, roh, gps)}
        except ValueError as ex:
            raise HTTPException(422, str(ex))
    finally:
        db.close()


@router.put("/sessions/{sid}/ersatzbild", openapi_extra=_ERSATZ_FORM)
async def ersatzbild_hochladen(sid: int, request: Request, authorization: str | None = Header(None)) -> dict:
    """Ersatzzeichnung fuer eine eigene Session (03.12.2026): PNG, JPEG oder WebP bis 5 MB, ersetzt eine vorhandene.
    Die Session-Seite zeigt sie statt der Karte bzw. umschaltbar zur Karte; im Netz reist sie mit den Stufe-2-Details.
    `gps=false`: nur die Zeichnung geht ins Netz, ohne Spur, Laufspuren und Punkte (Kennzahlen wie immer)."""
    from starlette.concurrency import run_in_threadpool
    from starlette.datastructures import UploadFile as _Datei
    from .ersatzbild import MAX_EINGABE
    await run_in_threadpool(_zugang_vorab, authorization)     # erst der Schluessel, dann das Formular (wie beim Upload)
    try:
        if int(request.headers.get("content-length") or 0) > MAX_EINGABE + 64 * 1024:
            raise HTTPException(413, "Datei zu gross")
    except ValueError:
        raise HTTPException(400, "Content-Length")
    try:
        form = await request.form(max_files=1, max_fields=5)
    except Exception:  # noqa: BLE001
        raise HTTPException(422, "multipart/form-data mit Feld `datei` erwartet")
    datei = form.get("datei")
    if not isinstance(datei, _Datei):
        raise HTTPException(422, "Feld `datei` fehlt")
    gps = str(form.get("gps") if form.get("gps") is not None else "true").strip().lower() not in ("false", "0", "nein", "no")
    roh = await datei.read(MAX_EINGABE + 1)
    await form.close()
    return await run_in_threadpool(_ersatz_setzen, authorization, sid, roh, gps)


@router.delete("/sessions/{sid}/ersatzbild")
def ersatzbild_loeschen(sid: int, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Ersatzzeichnung entfernen; im Netz geht wieder der GPS-Teil (falls vorhanden) ohne Zeichnung."""
    from . import ersatzbild
    s = _eigene_session(db, a, sid)
    return {"session_id": s.id, "geloescht": ersatzbild.entfernen(db, s.id)}


# -------------------------------------------------------------------------------------- Netz: Bestenlisten etc.
def _ohne_schluessel(d, ohne: tuple):
    if isinstance(d, dict):
        return {k: _ohne_schluessel(v, ohne) for k, v in d.items() if k not in ohne}
    if isinstance(d, list):
        return [_ohne_schluessel(v, ohne) for v in d]
    return d


def _mit_etag(daten: dict, if_none_match: str | None, response: Response, ohne: tuple = ()):
    """`ohne` (01.12.2026): Schluessel, die nicht ins ETag eingehen (z. B. `stand` = Rechenzeit der Event-Tafeln)."""
    basis = _ohne_schluessel(daten, ohne) if ohne else daten
    tag = '"' + hashlib.sha256(json.dumps(basis, sort_keys=True, default=str).encode()).hexdigest()[:32] + '"'
    if if_none_match and if_none_match.strip() == tag:
        return Response(status_code=304, headers={"ETag": tag})
    response.headers["ETag"] = tag
    return daten


_LISTEN_CACHE: dict[tuple, tuple[float, dict]] = {}
LISTEN_TTL = 30.0      # s — Lauf 10: Bestenlisten-Abruf p95 2,6 s unter Leselast, Anbieter fragen dieselben Listen ab


def _gemerkt(schluessel: tuple, rechnen) -> dict:
    """Ergebnis je Parametersatz LISTEN_TTL Sekunden merken (je Prozess). Neue Werte erscheinen spaetestens danach."""
    import time
    jetzt = time.monotonic()
    hit = _LISTEN_CACHE.get(schluessel)
    if hit and jetzt - hit[0] < LISTEN_TTL:
        return hit[1]
    daten = rechnen()
    if len(_LISTEN_CACHE) > 200:
        _LISTEN_CACHE.clear()
    _LISTEN_CACHE[schluessel] = (jetzt, daten)
    return daten


def _betrachter(db: Session) -> models.User:
    """Bestenlisten/Rekorde rechnen wie fuer einen Gast ohne eigene Zeile: irgendein Konto als Betrachter-Argument."""
    return models.User(id=0, display_name="rest")


@router.get("/bestenlisten")
def bestenlisten(response: Response, period: str = "all", sport: str = "pumpfoil", accel_only: bool = False,
                 foil_band: str = "all", fahrer: str | None = Query(None, max_length=120),
                 freunde: bool = False, region: str = Query("all", max_length=8),
                 if_none_match: str | None = Header(None),
                 a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)):
    """`fahrer=<externe_id>` (04.12.2026, Wunsch eines Plattform-Partners): dieselben Listen aus Sicht dieses Fahrers —
    `listen.me` traegt je Liste seinen Platz und Wert, `listen.freunde` die seiner Freunde (auch auf anderen Knoten),
    wenn sie nicht unter den ersten 10 stehen (wie im Web). `freunde=true` (braucht `fahrer`): nur er und seine Freunde.
    `region`: Nationalitaet der Fahrer (Laendercode wie `PL` oder Kontinent `k:eu`), wie der Filter im Web."""
    from ..api import community
    if period not in ("all", "year", "month", "week", "today", "yesterday"):
        raise HTTPException(400, "period")
    if freunde and not fahrer:
        raise HTTPException(400, "freunde=true braucht fahrer=<externe_id>")
    betrachter = _fahrer(db, a, fahrer)[1] if fahrer else _betrachter(db)
    reg = regionen.pruefen(region)
    daten = _gemerkt(("b", period, sport, accel_only, foil_band, betrachter.id, bool(freunde), reg),
                     lambda: _mit_ansicht(freunde, reg, lambda: community.leaders(
                         period=period, accel_only=accel_only, sport=sport, foil_band=foil_band, spot=None,
                         _user=betrachter, db=db)))
    return _mit_etag({"period": period, "sport": sport, "accel_only": accel_only, "freunde": bool(freunde), "region": reg,
                      "listen": daten}, if_none_match, response)


def _mit_ansicht(freunde: bool, region: str, rechnen):
    """Ansicht „Freunde" und Regions-Filter wie im Web: dieselben Kontextvariablen, die dort die Middleware setzt
    (app/freunde.FreundeFilter) — community._community und die Partner-Zeilen lesen sie."""
    from .. import freunde as F
    t1, t2 = F._NUR_FREUNDE.set(bool(freunde)), regionen.setzen(region)
    try:
        return rechnen()
    finally:
        F._NUR_FREUNDE.reset(t1)
        regionen.zuruecksetzen(t2)


@router.get("/rekorde")
def rekorde(response: Response, sport: str = "pumpfoil", period: str | None = None, accel_only: bool = False,
            foil_band: str = "all", region: str = Query("all", max_length=8), if_none_match: str | None = Header(None),
            a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)):
    from ..api import community
    reg = regionen.pruefen(region)
    daten = _gemerkt(("r", period, sport, accel_only, foil_band, reg),
                     lambda: _mit_ansicht(False, reg, lambda: community.community_records(
                         accel_only=accel_only, sport=sport, foil_band=foil_band, spot=None, period=period,
                         _user=_betrachter(db), db=db)))
    return _mit_etag({"sport": sport, "period": period, "accel_only": accel_only, "rekorde": daten}, if_none_match, response)


@router.get("/heatmap")
def heatmap(response: Response, period: str = "all", z: int = Query(10, ge=0, le=22), w: float = -180.0,
            s: float = -85.0, e: float = 180.0, n: float = 85.0, art: str = "foil", sport: str = Query("all", max_length=40),
            if_none_match: str | None = Header(None), a: FedRestAnbieter = Depends(anbieter)):
    """Heatmap wie auf der Spot-Karte des Knotens (Stufe 1): Zahl der Sessions je Zelle im Ausschnitt, mit den Zellen
    aller Partner, die Stufe-1-Zellen liefern (heatmap_netz). Keine Session, keine Spur, kein Fahrer. Einmal taeglich
    vorgerechnet (app/heatmap.rechnen). Wunsch eines REST-Anbieters, 27.11.2026."""
    from ..heatmap import ARTEN, abfragen
    if art not in ARTEN:
        raise HTTPException(400, "art")
    if period not in ("all", "30d"):
        raise HTTPException(400, "period")
    return _mit_etag(abfragen(period, z, w, s, e, n, art, sport), if_none_match, response)


@router.get("/netz/session/{session_uuid}")
def netz_session(session_uuid: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Kennt dieser Knoten die Session — lokal oder von welchem Partner (direkt oder weitergereicht)?"""
    from .modelle import FedFremdSession, FedPartner
    s = db.query(models.Session.id).filter(models.Session.session_uuid == session_uuid,
                                           models.Session.deleted.isnot(True)).first()
    if s:
        return {"bekannt": True, "lokal": True}
    f = (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
         .filter(FedFremdSession.session_uuid == session_uuid).first())
    if f is None:
        return {"bekannt": False}
    fs, p = f
    return {"bekannt": True, "lokal": False, "von": p.instanz, "nur_relay": bool(getattr(p, "nur_relay", False)),
            "aktualisiert": fs.aktualisiert_at.isoformat() if fs.aktualisiert_at else None}


# ------------------------------------------------------------------------------------------------ Admin-Seite (19.11.)
admin_router = APIRouter(tags=["federation-rest-admin"])


def _admin_out(db: Session, a: FedRestAnbieter) -> dict:
    sch = db.query(FedRestSchluessel).filter_by(anbieter_id=a.id).order_by(FedRestSchluessel.id.desc()).all()
    return {"id": a.id, "name": a.name, "aktiv": a.aktiv, "master": a.name == MASTER_ANBIETER,
            "angelegt": a.angelegt_at.isoformat(), "max_anfragen_min": a.max_anfragen_min,
            "max_uploads_min": a.max_uploads_min,
            "fahrer": db.query(FedRestFahrer).filter_by(anbieter_id=a.id).count(),
            "sessions": db.query(FedRestSession).filter_by(anbieter_id=a.id).count(),
            "webhook": _admin_webhook(db, a.id),
            "schluessel": [{"praefix": k.praefix, "angelegt": k.angelegt_at.isoformat(),
                            "laeuft_ab": k.laeuft_ab.isoformat() if k.laeuft_ab else None,
                            "zuletzt": k.zuletzt_at.isoformat() if k.zuletzt_at else None,
                            "widerrufen": k.widerrufen_at.isoformat() if k.widerrufen_at else None} for k in sch]}


def _admin_webhook(db: Session, aid: int) -> dict | None:
    from .ereignisse import FedRestWebhook
    w = db.get(FedRestWebhook, aid)
    return _webhook_out(w) if w else None


def _admin():
    from ..api.deps import current_admin
    return current_admin


@admin_router.get("/rest-anbieter")
def admin_liste(admin: models.User = Depends(_admin()), db: Session = Depends(get_db)) -> dict:
    import os
    return {"anbieter": [_admin_out(db, a) for a in db.query(FedRestAnbieter).order_by(FedRestAnbieter.id)],
            "master_gesetzt": len(os.environ.get("FED_REST_MASTER", "")) >= 32}


class AnbieterNeu(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    tage: int | None = Field(default=365, ge=1, le=3650)


@admin_router.post("/rest-anbieter")
def admin_anlegen(body: AnbieterNeu, admin: models.User = Depends(_admin()), db: Session = Depends(get_db)) -> dict:
    """Anbieter anlegen (bzw. vorhandenen nehmen) und einen Schluessel ausgeben — der Schluessel steht NUR in dieser
    Antwort im Klartext."""
    if body.name.strip() == MASTER_ANBIETER:
        raise HTTPException(400, "Der Name ist fuer den Master-Token reserviert")
    a = anbieter_anlegen(db, body.name.strip())
    k = schluessel_anlegen(db, a, body.tage)
    db.commit()
    return {"anbieter": _admin_out(db, a), "schluessel": k}


@admin_router.post("/rest-anbieter/{aid}/schluessel")
def admin_schluessel(aid: int, body: dict | None = None, admin: models.User = Depends(_admin()),
                     db: Session = Depends(get_db)) -> dict:
    """Neuer Schluessel (Wechsel ohne Ausfall: hoechstens zwei gueltig, der dritte widerruft den aeltesten)."""
    a = db.get(FedRestAnbieter, aid)
    if a is None or a.name == MASTER_ANBIETER:
        raise HTTPException(404, "Anbieter unbekannt")
    tage = int((body or {}).get("tage") or 365)
    k = schluessel_anlegen(db, a, max(1, min(tage, 3650)))
    db.commit()
    return {"anbieter": _admin_out(db, a), "schluessel": k}


@admin_router.delete("/rest-anbieter/schluessel/{praefix}")
def admin_widerrufen(praefix: str, admin: models.User = Depends(_admin()), db: Session = Depends(get_db)) -> dict:
    if not schluessel_widerrufen(db, praefix):
        raise HTTPException(404, "Schluessel unbekannt oder schon widerrufen")
    db.commit()
    return {"widerrufen": praefix}


class AnbieterAendern(BaseModel):
    aktiv: bool | None = None
    max_anfragen_min: int | None = Field(default=None, ge=0, le=100_000)
    max_uploads_min: int | None = Field(default=None, ge=0, le=10_000)


@admin_router.patch("/rest-anbieter/{aid}")
def admin_aendern(aid: int, body: AnbieterAendern, admin: models.User = Depends(_admin()),
                  db: Session = Depends(get_db)) -> dict:
    a = db.get(FedRestAnbieter, aid)
    if a is None:
        raise HTTPException(404, "Anbieter unbekannt")
    for f in ("aktiv", "max_anfragen_min", "max_uploads_min"):
        if getattr(body, f) is not None:
            setattr(a, f, getattr(body, f))
    db.commit()
    with _DROSSEL_LOCK:                       # neue Grenze gilt sofort
        for k in [k for k in _DROSSEL if k[0] == a.id]:
            _DROSSEL.pop(k, None)
    return _admin_out(db, a)


# --------------------------------------------------------------------------- API-Doku zum Herunterladen (19.11.)
def doku_text() -> str:
    """rest_doku.md mit Adresse und Instanz dieses Knotens (Platzhalter per replace, nicht format — die Doku enthaelt
    geschweifte Klammern in JSON-Beispielen)."""
    import pathlib
    from . import konfig
    t = (pathlib.Path(__file__).with_name("rest_doku.md")).read_text(encoding="utf-8")
    return (t.replace("{instanz}", konfig.instanz()).replace("{basis}", konfig.basis_url().rstrip("/"))
             .replace("{stand}", _jetzt().strftime("%d.%m.%Y")))


def _doku_antwort() -> Response:
    from . import konfig
    name = f"pumpfoil-{konfig.instanz().split('.')[0] or 'knoten'}-rest-api.md"
    return Response(doku_text(), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@admin_router.get("/rest-doku.md")
def admin_doku(admin: models.User = Depends(_admin())) -> Response:
    return _doku_antwort()


@router.get("/doku.md")
def doku(a: FedRestAnbieter = Depends(anbieter)) -> Response:
    """Dieselbe Doku fuer den Anbieter selbst (z. B. fuer seinen Integrations-Agenten)."""
    return _doku_antwort()


# ------------------------------------------------------------------------------------- Stufe 2 ueber REST (19.11.)
# Jan: „einige [wuerden] doch auch die (doch immer noch eingeschraenkten) metadaten der anderen laeufe gerne mit anzeigen".
# (1) Details der EIGENEN Fahrer, (2) Freigaben je Partner melden (Stufe 2, Puls), (3) Details von Partner-Fahrern
#     lesen — IMMER verfuegbar (Jan 19.11.2026: „spielt es keine rolle … daten von stufe 1 links bekommen wir ja garnicht,
#     kann die stufe 2 api also auch nicht rausgeben"; der Schalter je Anbieter vom selben Tag ist wieder raus). Schutz
#     liegt da, wo er schon ist: direkte S2-Verbindung + Freigabe des Fahrers + stufe_max des Betreibers + Altersgrenze.
#     Stufe 2 reist nur ueber DIREKTE Verbindungen, nie weitergereicht; Stufe 3/4 gibt es ueber REST nicht.
@router.get("/sessions/{sid}/details")
def session_details(sid: int, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Volle Auswertung einer EIGENEN Session: Laeufe, Spur, je Lauf Tempo/Pump-Takt/Puls am Ort — dieselben Felder wie Stufe 2."""
    from .. import ortverbergen
    from .stufe2 import ERLAUBT_DETAILS, _details, _medien
    s = _eigene_session(db, a, sid)
    ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    if ar is None:
        raise HTTPException(409, "noch nicht ausgewertet")
    verborgen = ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(db.get(models.User, s.user_id)))
    # 01.12.2026 (Audit REST D10): mit Fotos, Video-Links und Ausruestung wie der Stufe-2-Block an die Partner
    d = _details(s, ar, verborgen, _medien(db, [s.id]).get(s.id))
    return {k: v for k, v in d.items() if k in ERLAUBT_DETAILS}


@router.get("/netz/partner")
def netz_partner(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> list[dict]:
    """Direkte Partner dieses Knotens und die hoechste Stufe, die ein Fahrer ihnen geben kann (fuer Stufe-2-Freigaben)."""
    from .modelle import FedPartner, wirksame_stufe
    return [{"instanz": p.instanz, "stufe_max": min(2, wirksame_stufe(p)), "stufe2_moeglich": wirksame_stufe(p) >= 2}
            for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).order_by(FedPartner.instanz)
            if not getattr(p, "vertritt_id", None)]


class FreigabeIn(BaseModel):
    instanz: str
    stufe: int = Field(ge=1, le=5)          # nur 1 (Widerruf); 2–4 -> 400 seit 01.12.2026 (2 nur netzweit, 3/4 keine Fahrer-Wahl)
    puls: bool | None = None                # seit 01.12.2026 ignoriert (Netz-Privatsphaere), bleibt fuer alte Aufrufer
    zeitpunkt: datetime | None = None
    textfassung: str | None = Field(default=None, max_length=80)


@router.put("/fahrer/{externe_id}/freigaben")
def freigabe(externe_id: str, body: FreigabeIn, request: Request, a: FedRestAnbieter = Depends(anbieter),
             db: Session = Depends(get_db)) -> dict:
    """Freigabe eines Fahrers fuer EINEN direkten Partner zuruecknehmen (Stufe 1). Ins Register (Weg rest).
    Seit 01.12.2026 nur noch der Widerruf: Stufe 2 gilt nur netzweit, Puls ist ein Feld der Netz-Privatsphaere."""
    from . import abgleich, ausgabe
    from .modelle import FedFreigabe, FedPartner
    from .register import FASSUNGEN, eintragen
    f_, u = _fahrer(db, a, externe_id)
    p = db.query(FedPartner).filter_by(instanz=body.instanz.lower(), aktiv=True, nur_relay=False).first()
    if p is None:
        raise HTTPException(404, "kein direkter Partner dieses Knotens")
    if body.stufe != 1:
        # 01.12.2026 (Review A9 + Jan): je Partner nur noch der Widerruf. Stufe 2 gilt nur netzweit (POST
        # /fahrer/{id}/einwilligung mit art „details_netzweit"); Stufe 3/4 sind Auftragsverarbeitung zwischen Betreibern,
        # keine Fahrer-Wahl (gab es ueber REST ohnehin nie).
        raise HTTPException(400, "Je Partner gibt es nur noch stufe 1 (Widerruf); Stufe 2 nur netzweit (einwilligung art "
                                 "details_netzweit), Stufe 3/4 sind keine Fahrer-Wahl")
    # keine IP im Register (01.12.2026, Review A1: register.py „Keine IP-Adressen")
    details = {"anbieter": a.name, "zeitpunkt_anbieter": body.zeitpunkt.isoformat() if body.zeitpunkt else None}
    fg = db.query(FedFreigabe).filter_by(user_id=u.id, partner_id=p.id).first()
    if fg is None:
        fg = FedFreigabe(user_id=u.id, partner_id=p.id, stufe=1)
        db.add(fg)
    if fg.stufe != body.stufe:
        fg.stufe = body.stufe
        eintragen(db, u.id, f"stufe:{p.instanz}", "erteilt" if body.stufe >= 2 else "widerrufen",
                  {**details, "stufe": body.stufe}, weg="rest", textfassung=body.textfassung or FASSUNGEN.get("stufe"))
    # 01.12.2026 (Review A9): `puls` je Partner wird ignoriert (Puls ist ein Feld der Netz-Privatsphaere); ein alter
    # Haken faellt mit der Stufe 1 weg (ohne Stufe 2 kein Puls).
    if fg.puls:
        fg.puls = False
        eintragen(db, u.id, f"puls:{p.instanz}", "widerrufen", details, weg="rest", textfassung=FASSUNGEN.get("puls"))
    db.commit()
    if ausgabe.aktualisieren(db):
        abgleich.anstossen(db)
    return {"instanz": p.instanz, "stufe": fg.stufe, "puls": bool(fg.puls)}


@router.get("/netz/session/{session_uuid}/details")
def netz_details(session_uuid: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Details einer Session eines PARTNER-Fahrers, sofern sie hier angekommen sind (sonst 404) — seit 01.12.2026 heisst
    das: der Fahrer hat „Stufe 2 netzweit" und dieser Knoten ist ueber eine Stufe-2-Verbindung erreichbar (Freigaben je
    Knoten gibt es nicht mehr). Puls nur, wenn Fahrer und Heimat ihn erlauben und dieser Knoten ihn annimmt (dann steht
    er im empfangenen Block)."""
    from .modelle import FedFremdSession, FedPartner
    from .stufe2 import ERLAUBT_DETAILS
    f = (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
         .filter(FedFremdSession.session_uuid == session_uuid, FedPartner.aktiv.is_(True)).first())
    if f is None or not f[0].details_json:
        raise HTTPException(404, "keine Details (Fahrer ohne Stufe 2 netzweit oder keine Stufe-2-Verbindung zu diesem Knoten)")
    fs, p = f
    try:
        d = json.loads(fs.details_json)
    except ValueError:
        raise HTTPException(404, "keine Details")
    return {"heimat": p.instanz, "stufe": fs.stufe, **{k: v for k, v in d.items() if k in ERLAUBT_DETAILS}}


# ------------------------------------------------------------------------------- Ereignisse + Webhook (19.11.)
@router.get("/ereignisse")
def ereignisse_lesen(since: int = 0, limit: int = 100, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> dict:
    """Ereignis-Log ab Cursor: eigene (upload.*) + Rueckrufe an alle. `bis` als naechstes `since` merken."""
    from . import ereignisse
    return ereignisse.liste(db, a.id, max(0, since), limit)


class WebhookIn(BaseModel):
    url: str = Field(min_length=8, max_length=500)


def _webhook_out(w) -> dict:
    return {"url": w.url, "gesendet_bis": w.gesendet_bis, "fehler": w.fehler,
            "letzter_versuch": w.letzter_versuch.isoformat() if w.letzter_versuch else None,
            "letzter_status": w.letzter_status}


@router.get("/webhook")
def webhook_lesen(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    from .ereignisse import FedRestWebhook
    w = db.get(FedRestWebhook, a.id)
    return _webhook_out(w) if w else {"url": None}


@router.put("/webhook")
def webhook_setzen(body: WebhookIn, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Webhook-URL setzen. Das HMAC-Geheimnis steht NUR in dieser Antwort (neues Geheimnis bei jedem PUT). Der Cursor
    beginnt beim aktuellen Stand; aeltere Ereignisse holt man ueber /ereignisse."""
    from .ereignisse import FedRestEreignis, FedRestWebhook, melden, url_pruefen
    try:
        url = url_pruefen(body.url)
    except ValueError as exc:
        raise HTTPException(400, f"Webhook-URL: {exc}")
    w = db.get(FedRestWebhook, a.id)
    stand = db.query(FedRestEreignis.id).order_by(FedRestEreignis.id.desc()).limit(1).scalar() or 0
    geheim = secrets.token_urlsafe(32)
    if w is None:
        w = FedRestWebhook(anbieter_id=a.id, url=url, geheim=geheim, gesendet_bis=stand, fehler=0)
        db.add(w)
    else:
        w.url, w.geheim, w.fehler = url, geheim, 0
    melden(db, "webhook.test", {"hinweis": "Webhook eingerichtet"}, anbieter_id=a.id)
    db.commit()
    return _webhook_out(w) | {"geheim": geheim}


@router.delete("/webhook")
def webhook_loeschen(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    from .ereignisse import FedRestWebhook
    db.query(FedRestWebhook).filter_by(anbieter_id=a.id).delete()
    db.commit()
    return {"url": None}
