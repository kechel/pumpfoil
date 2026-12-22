"""Recht „Federation-Events verwalten" (Jan 02.12.2026, Review C Punkt 7 — „vor Livegang direkt umsetzen").

Bis dahin durfte JEDER Admin des Knotens globale (= federationsweite) Events verwalten: Team-Vorschlaege annehmen,
Federationsweit-Einstellungen setzen, ohne fehlende Knoten abschliessen, angenommene Vorschlaege bearbeiten/loeschen
(teams.global_verwalter) und im Referee Board globaler Events Laeufe aus der Wertung nehmen. Jetzt nur noch Admins MIT
diesem Recht und der Knoten-Inhaber.

* Knoten-Inhaber: `FED_INHABER_ID` (Nutzer-ID) in .env, sonst der Admin mit der kleinsten ID (Annahme 02.12.2026). Er hat
  das Recht immer; es laesst sich ihm nicht entziehen.
* Vergeben/entziehen: Federation › Partner › Globale Events, Abschnitt „Recht: Federation-Events verwalten" (nur wer
  das Recht selbst hat). Jede Aenderung steht im Admin-Protokoll (admin_audit, action `fed_event_recht`).
* Admins, die Leitung/Moderation des offiziellen Teams sind, haben es ueber diese Rolle (ohne Eintrag; entziehen = Rolle
  im Team aendern).
* Wer kann es haben: Admins des Knotens. Faellt das Admin-Recht weg, wirkt auch dieses nicht mehr (der Eintrag bleibt).
* Uebergang (einmal, Marke im Admin-Protokoll `fed_event_recht_uebergang`): der Inhaber und jeder Admin, der schon
  globale Events verwaltet hat (Vorschlag entschieden, Federationsweit-Einstellung geaendert) oder Leitung/Moderation
  des offiziellen Teams ist, bekommt es — damit im Testnetz nichts bricht.
* Unveraendert (bewusst, Annahme 02.12.2026): Leitung/Moderation des offiziellen Teams legt globale Events weiter ueber
  ihre Team-Rolle an und bearbeitet sie (die Team-Rolle vergibt die Teamleitung, nicht ein Admin); das Recht regelt die
  Befugnisse, die bisher allein am Admin-Haken hingen.
* Nur auf Federation-Knoten (konfig.aktiv()); ohne Federation bleibt alles wie im oeffentlichen Code.
* REST: der Betreiber entscheidet Vorschlaege (`POST /event-vorschlaege/{id}`) nur mit dem Master-Token (= Knoten-
  Inhaber); Anbieter-Schluessel bekommen 403. Alles, was ueber den Team-Proxy als Fahrer laeuft, prueft die Web-Route.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import DateTime, ForeignKey, Integer
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base

AKTION = "fed_event_recht"
UEBERGANG = "fed_event_recht_uebergang"


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedEventRecht(Base):
    __tablename__ = "fed_event_recht"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    erteilt_von: Mapped[int | None] = mapped_column(Integer, nullable=True)
    erteilt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def aktiv() -> bool:
    from . import konfig
    return konfig.events_netz_an()      # FED_EVENTS_NETZ=0: jeder Admin, wie ohne Federation


def inhaber_id(db: Session) -> int | None:
    roh = (os.environ.get("FED_INHABER_ID") or "").strip()
    if roh.isdigit():
        return int(roh)
    return db.query(models.User.id).filter(models.User.is_admin.is_(True)).order_by(models.User.id).limit(1).scalar()


def inhaber(db: Session) -> models.User | None:
    i = inhaber_id(db)
    return db.get(models.User, i) if i else None


_uebergang_ok = False


def uebergang(db: Session) -> None:
    """Einmal je Datenbank (Marke im Admin-Protokoll): bisherige Verwalter globaler Events behalten das Recht."""
    global _uebergang_ok
    if _uebergang_ok:
        return
    A = models.AdminAudit
    if db.query(A.id).filter(A.action == UEBERGANG).first() is not None:
        _uebergang_ok = True
        return
    from .. import teams as T
    from .modelle import FedEventEinstellung
    kandidaten: set[int] = set()
    i = inhaber_id(db)
    if i:
        kandidaten.add(i)
    kandidaten |= {u for (u,) in db.query(models.TeamEvent.vorschlag_entschieden_von)
                   .filter(models.TeamEvent.vorschlag_entschieden_von.isnot(None)).distinct()}
    kandidaten |= {u for (u,) in db.query(FedEventEinstellung.geaendert_von)
                   .filter(FedEventEinstellung.geaendert_von.isnot(None)).distinct()}
    og = T.offizielles_team_id(db)
    if og:
        M = models.TeamMitglied
        kandidaten |= {u for (u,) in db.query(M.user_id).filter(M.team_id == og, M.status == "aktiv",
                                                                M.rolle.in_(("leiter", "moderator")))}
    admins = {u for (u,) in db.query(models.User.id).filter(models.User.id.in_(kandidaten or {-1}),
                                                             models.User.is_admin.is_(True))}
    vorhanden = {u for (u,) in db.query(FedEventRecht.user_id)}
    for uid in sorted(admins - vorhanden):
        db.add(FedEventRecht(user_id=uid, erteilt_von=None))
    # Protokolleintrag braucht einen echten Admin (admin_id ist Pflicht): Inhaber, sonst der erste Admin
    marke = i if i and db.get(models.User, i) is not None else db.query(models.User.id).filter(
        models.User.is_admin.is_(True)).order_by(models.User.id).limit(1).scalar()
    if marke is None:
        db.commit()
        return                      # noch kein Admin — beim naechsten Aufruf erneut
    db.add(models.AdminAudit(admin_id=marke, action=UEBERGANG, target_type="user", target_id=None,
                             detail=("erteilt: " + ",".join(str(u) for u in sorted(admins)))[:255]))
    db.commit()
    _uebergang_ok = True


def hat_recht(db: Session, user: models.User | None) -> bool:
    """Darf `user` Federation-Events verwalten? Ohne Federation: jeder Admin (wie bisher)."""
    if user is None or not getattr(user, "id", None) or not getattr(user, "is_admin", False):
        return False
    if not aktiv():
        return True
    uebergang(db)
    if user.id == inhaber_id(db) or db.get(FedEventRecht, user.id) is not None:
        return True
    return _leitung_offiziell(db, user.id)


def _leitung_offiziell(db: Session, uid: int) -> bool:
    """Admin UND Leitung/Moderation des offiziellen Teams: diese Rolle verwaltet globale Events ohnehin schon ueber das
    Team (Anlegen, Bearbeiten, Referee) — das Recht folgt ihr (Annahme 02.12.2026, s. Kopf)."""
    from .. import teams as T
    og = T.offizielles_team_id(db)
    if not og:
        return False
    m = db.query(models.TeamMitglied).filter_by(team_id=og, user_id=uid).first()
    return bool(T.darf_verwalten(m))


def pruefen(db: Session, user: models.User | None) -> None:
    if not hat_recht(db, user):
        raise HTTPException(403, "fed_events_recht")


def liste(db: Session) -> list[dict]:
    """Alle Admins mit Stand (fuer die Verwaltung)."""
    uebergang(db)
    i = inhaber_id(db)
    mit = {r.user_id: r for r in db.query(FedEventRecht)}
    out = []
    for u in db.query(models.User).filter(models.User.is_admin.is_(True)).order_by(models.User.id):
        r = mit.get(u.id)
        team = _leitung_offiziell(db, u.id)
        out.append({"user_id": u.id, "name": u.display_name or f"User #{u.id}", "inhaber": u.id == i,
                    "offizielles_team": team, "eintrag": r is not None,
                    "recht": u.id == i or r is not None or team,
                    "seit": r.erteilt_at.isoformat() if r is not None and r.erteilt_at else None})
    return out


def setzen(db: Session, admin: models.User, uid: int, an: bool) -> dict:
    """Recht vergeben/entziehen — nur wer es selbst hat; dem Inhaber nicht entziehbar; nur fuer Admins."""
    pruefen(db, admin)
    u = db.get(models.User, uid)
    if u is None or not u.is_admin:
        raise HTTPException(404, "kein Admin")
    if uid == inhaber_id(db) and not an:
        raise HTTPException(409, "inhaber")
    r = db.get(FedEventRecht, uid)
    vorher = r is not None
    if an and r is None:
        db.add(FedEventRecht(user_id=uid, erteilt_von=admin.id))
    elif not an and r is not None:
        db.delete(r)
    if vorher != an:
        db.add(models.AdminAudit(admin_id=admin.id, action=AKTION, target_type="user", target_id=uid,
                                 detail="erteilt" if an else "entzogen"))
    db.commit()
    return {"user_id": uid, "recht": an or uid == inhaber_id(db) or _leitung_offiziell(db, uid)}
