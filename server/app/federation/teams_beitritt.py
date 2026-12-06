"""Teams anderer Knoten beitreten (27.11.2026).

Jan, 27.11.2026: „und ich will auch teams aus anderen nodes beitreten koennen natuerlich". Weg wie bei der Teilnahme
an federationsweiten Events (fedweit.teilnahme_*): der Fahrer erklaert den Beitritt bei SEINER Heimat, die Heimat gibt
ihn als Eintrag `team_mitglied` mit ihrem Beleg hinaus (an direkte Partner und ueber das Relay — federationsweit), und
die Heimat des TEAMS legt daraus ein ganz normales TeamMitglied mit einem Schatten-Konto des Fahrers an
(anmeldung.schatten_konto, wie Chat/Likes/Freunde). Damit gelten dort alle Team-Regeln unveraendert: „Anmeldungen
zulassen", „automatisch akzeptieren" (sonst Anfrage, die Leitung entscheidet), Entfernen, Rollen.

    team_mitglied  Schluessel "tm" + sha256("<team-heimat>|<team>|<nutzer>")[:40]
                   {team_heimat, team, nutzer, name, land, avatar, seit, netzweit: true} + Beleg der Heimat des FAHRERS
                   (nicht `heimat`: das Feld traegt im Beleg die Heimat des Unterzeichners)
    loeschung_team_mitglied  Austritt bzw. Anfrage zurueckgezogen (Beleg)

Nur ueber Stufe 2 (Jan, 27.11.2026: „beitritt erst ab stufe 2 bitte, macht ja keinen sinn sonst" — erst dort zaehlt
man fuer das Team): Beitritt nur, wenn die Team-Heimat ueber Stufe-2-Verbindungen erreichbar ist (relay2.s2_erreichbar:
direkter Stufe-2-Partner oder ihr Stufe-2-Signal liegt vor); team_mitglied reist nur ueber Stufe 2 (relay2.NUR_S2, von
direkten Stufe-1-Partnern ohne Wirkung).

Rueckweg: die Team-Heimat fuehrt angenommene Mitglieder in ihrem Team-Eintrag (stufe1.teams_stand) mit `heimat` und
ihrer Kennung dort; daran sieht die Heimat des Fahrers „Mitglied" (sonst „angefragt"). Entfernt die Leitung jemanden,
merkt sich die Team-Heimat das je Mitgliedschaft (fed_fremd_team_mitglied.entfernt) und nimmt denselben Eintrag nicht
wieder an — erst einen neuen Beitritt (neues `seit`).

Zustimmung: derselbe Text wie beim Beitritt im eigenen Knoten (TEAM_NETZ_TEXT, Register `team_netz:<heimat>:<team>`
beim Fahrer, `team_netz:<team-id>` mit Weg `netz` bei der Team-Heimat). Nicht: Gast-/Schatten-Konten, unter 16 mit
Widerspruch, versteckte oder gesperrte Konten.
Noch nicht (Stand 27.11.2026): Sessions fremder Mitglieder in den Team-Bestenlisten der Team-Heimat (die zaehlen nur
lokale Sessions) — in federationsweiten Events zaehlen sie ueber die Event-Daten wie bisher.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base
from . import kennung, konfig

log = logging.getLogger(__name__)


class FedTeamBeitritt(Base):
    """Heimat des Fahrers: Beitritte eigener Fahrer zu Teams anderer Knoten (Verlauf, neuester gilt)."""
    __tablename__ = "fed_team_beitritt"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    heimat: Mapped[str] = mapped_column(String(253))
    team: Mapped[str] = mapped_column(String(40))
    wert: Mapped[str] = mapped_column(String(4))            # an | aus
    zeit: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FedFremdTeamMitglied(Base):
    """Heimat des Teams: Mitgliedschaften von Fahrern anderer Knoten (je Eintrag), mit Merker „von der Leitung entfernt"."""
    __tablename__ = "fed_fremd_team_mitglied"
    __table_args__ = (UniqueConstraint("partner_id", "schluessel", name="uq_fed_fremd_team_mitglied"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    partner_id: Mapped[int] = mapped_column(Integer, index=True)
    schluessel: Mapped[str] = mapped_column(String(80))
    team_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    seit: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entfernt: Mapped[bool] = mapped_column(Boolean, default=False)


def schluessel(heimat: str, team: str, nutzer: str) -> str:
    return "tm" + hashlib.sha256(f"{heimat.lower()}|{team}|{nutzer}".encode()).hexdigest()[:40]


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _zeit(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s)) if s else None
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t is not None and t.tzinfo is None else t


# ------------------------------------------------------------------ Heimat des Fahrers
def _letzte(db: Session) -> dict[tuple[int, str, str], FedTeamBeitritt]:
    out: dict[tuple[int, str, str], FedTeamBeitritt] = {}
    for b in db.query(FedTeamBeitritt).order_by(FedTeamBeitritt.id):
        out[(b.user_id, b.heimat, b.team)] = b
    return out


def stand(db: Session) -> dict[str, dict]:
    """Aktuelle Beitritte eigener Fahrer (stufe1.ausgeben, art team_mitglied)."""
    from .jugend import raus_ids as jung_ids
    from .modelle import FedFremdNutzer
    letzte = {k: b for k, b in _letzte(db).items() if b.wert == "an"}
    if not letzte:
        return {}
    raus = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))} | jung_ids(db)
    out: dict[str, dict] = {}
    for (uid, heimat, team), b in letzte.items():
        u = db.get(models.User, uid)
        if u is None or uid in raus or u.blocked or getattr(u, "hidden", False):
            continue
        try:
            land = (json.loads(u.settings_json or "{}").get("land") or None)
        except ValueError:
            land = None
        from .stufe1 import _abs
        fk = kennung.fahrer(uid)                  # Protokoll 9
        out[schluessel(heimat, team, fk)] = {
            "team_heimat": heimat, "team": team, "nutzer": fk, "name": (u.display_name or "")[:80],
            "land": land, "avatar": _abs(u.avatar_url), "seit": b.zeit.isoformat(), "netzweit": True}
    return out


def _team_eintrag(db: Session, fid: int):
    from .modelle import FedFremdTeam, FedPartner
    t = db.get(FedFremdTeam, fid)
    p = db.get(FedPartner, t.partner_id) if t else None
    if t is None or p is None or not p.aktiv:
        raise HTTPException(404, "not found")
    d = json.loads(t.daten_json or "{}")
    if not d.get("netz"):
        raise HTTPException(404, "not found")
    return t, p, d


def status(db: Session, uid: int, fid: int) -> dict:
    """Fuer die Teamseite: kann/darf beitreten, angefragt, Mitglied."""
    t, p, d = _team_eintrag(db, fid)
    ich = konfig.instanz()
    b = _letzte(db).get((uid, p.instanz, t.remote_id))
    an = b is not None and b.wert == "an"
    mitglied = any(str(m.get("heimat") or "") == ich and kennung.fahrer_lokal_id(str(m.get("id"))) == uid for m in d.get("mitglieder") or [])
    from .relay2 import s2_erreichbar, zustimmung
    u = db.get(models.User, uid)
    return {"beitritt": d.get("beitritt") or "zu", "mitglied": bool(an and mitglied), "angefragt": bool(an and not mitglied),
            "stufe2": s2_erreichbar(db, p.instanz),        # Beitritt nur ueber Stufe 2 (27.11.2026)
            "netzweit": bool(u and zustimmung(u) is True)}  # dann kein Satz (28.11.2026)


def setzen(db: Session, u: models.User, fid: int, an: bool, weg: str = "web", extra: dict | None = None) -> dict:
    """Beitreten (an) bzw. austreten/zurueckziehen. Zustimmung (TEAM_NETZ_TEXT) wird mit dem Klick festgehalten."""
    from .anmeldung import ist_gast
    from .register import eintragen
    t, p, d = _team_eintrag(db, fid)
    if an:
        if ist_gast(db, u):
            raise HTTPException(403, "gast")            # Beitritt gehoert an die eigene Heimat
        if (d.get("beitritt") or "zu") == "zu":
            raise HTTPException(403, "anmeldungen_aus")
        from .relay2 import s2_erreichbar
        if not s2_erreichbar(db, p.instanz):
            raise HTTPException(409, "stufe2_noetig")   # Jan 27.11.2026: „beitritt erst ab stufe 2 bitte"
    if an:
        # Jan, 28.11.2026: „muss einander inkludieren, mit einem einzigen klick" — ohne „netzweit" erreichten die Sessions
        # die Team-Heimat ueber Dritte nicht (Mitglied, aber zaehlt mit null). Der Beitritt erteilt es mit (Satz im Web).
        # 01.12.2026 (Review A2): wie /api/fed/global — Jugendsperre und 1-h-Sperre nach einem Widerruf gelten auch hier,
        # und das Register nennt den echten Weg (REST: mit Anbieter) statt immer „web"
        from .relay2 import zustimmung, zustimmung_setzen
        if zustimmung(u) is not True:
            from .jugend import sperre
            from .register import neu_ja_pruefen
            sperre(u)
            neu_ja_pruefen(db, u.id, "netzweit")
            zustimmung_setzen(db, u, True, weg=weg, details={"grund": "team_beitritt", **(extra or {})})
            db.refresh(u)
    b = _letzte(db).get((u.id, p.instanz, t.remote_id))
    if bool(b is not None and b.wert == "an") != bool(an):
        db.add(FedTeamBeitritt(user_id=u.id, heimat=p.instanz, team=t.remote_id, wert="an" if an else "aus", zeit=_jetzt()))
        eintragen(db, u.id, f"team_netz:{p.instanz}:{t.remote_id}", "erteilt" if an else "widerrufen", weg=weg,
                  details={"am": _jetzt().isoformat(timespec="seconds"), "team": d.get("name"), **(extra or {})})
        db.commit()
        try:
            from . import abgleich, ausgabe
            if ausgabe.aktualisieren(db):
                abgleich.anstossen(db)
        except Exception:  # noqa: BLE001 — der naechste Takt holt es nach
            db.rollback()
    return status(db, u.id, fid)


def alle_austreten(db: Session, u: models.User, weg: str = "web") -> int:
    """Aus allen Teams anderer Knoten austreten (Widerruf von „netzweit", relay2.netzweit_folgen). Gibt die Zahl zurueck."""
    from .register import eintragen
    n = 0
    for (uid, heimat, team), b in _letzte(db).items():
        if uid != u.id or b.wert != "an":
            continue
        db.add(FedTeamBeitritt(user_id=u.id, heimat=heimat, team=team, wert="aus", zeit=_jetzt()))
        eintragen(db, u.id, f"team_netz:{heimat}:{team}", "widerrufen", weg=weg,
                  details={"am": _jetzt().isoformat(timespec="seconds"), "grund": "netzweit widerrufen"})
        n += 1
    if n:
        db.commit()
    return n


def meine(db: Session, uid: int) -> list[dict]:
    """Teams anderer Knoten, denen der Fahrer beigetreten ist (bzw. angefragt hat)."""
    from .modelle import FedFremdTeam, FedPartner
    out = []
    for (u, heimat, team), b in _letzte(db).items():
        if u != uid or b.wert != "an":
            continue
        row = (db.query(FedFremdTeam).join(FedPartner, FedPartner.id == FedFremdTeam.partner_id)
               .filter(FedPartner.instanz == heimat, FedFremdTeam.remote_id == team).first())
        if row is not None:
            out.append({"id": row.id, "name": json.loads(row.daten_json or "{}").get("name") or "?", **status(db, uid, row.id)})
    return out


# ------------------------------------------------------------------ Heimat des Teams
def einspielen(db: Session, p, k: str, d: dict | None) -> None:
    """Eintrag `team_mitglied` (d) bzw. seine Loeschmarke (d None) — Beleg ist bereits geprueft (stufe1.einspielen).
    Wirkt nur bei der Heimat des Teams; alle anderen reichen ihn nur weiter."""
    from .fedweit import mitglied_netz_zustimmen, team_netz_teams
    row = db.query(FedFremdTeamMitglied).filter_by(partner_id=p.id, schluessel=k[:80]).first()
    M = models.TeamMitglied
    if d is None:
        if row is not None:
            m = db.query(M).filter_by(team_id=row.team_id, user_id=row.user_id).first()
            if m is not None and m.rolle != "leiter":
                db.delete(m)
            db.delete(row)
        return
    if str(d.get("team_heimat") or "").lower() != konfig.instanz() or schluessel(konfig.instanz(), str(d.get("team")), str(d.get("nutzer"))) != k:
        return
    try:
        team_id = int(d["team"])
    except (KeyError, TypeError, ValueError):
        return
    t = db.get(models.Team, team_id)
    if t is None or getattr(t, "geloescht_am", None) is not None or team_id not in team_netz_teams(db):
        return
    seit = _zeit(d.get("seit")) or _jetzt()
    if row is not None:
        m_da = db.query(M.id).filter_by(team_id=row.team_id, user_id=row.user_id).first() is not None
        if not row.entfernt and not m_da:
            row.entfernt = True                 # die Leitung hat entfernt bzw. abgelehnt: dieser Beitritt gilt nicht mehr
        if row.entfernt and (row.seit is None or seit <= row.seit.astimezone(timezone.utc)):
            return
    if not t.anmeldungen_zulassen:
        return
    from .anmeldung import schatten_konto
    u = schatten_konto(db, p, str(d.get("nutzer")), d.get("name"), d.get("land"), d.get("avatar"))
    m = db.query(M).filter_by(team_id=t.id, user_id=u.id).first()
    if m is None:
        m = M(team_id=t.id, user_id=u.id, rolle="mitglied", status="aktiv" if t.automatisch_akzeptieren else "angefragt",
              seit=_jetzt(), zustimmung_am=_jetzt())
        db.add(m)
        mitglied_netz_zustimmen(db, t.id, u.id, weg="netz", extra={"heimat": p.instanz, "beim_fahrer": seit.isoformat()})
    if row is None:
        row = FedFremdTeamMitglied(partner_id=p.id, schluessel=k[:80], team_id=t.id, user_id=u.id)
        db.add(row)
    row.team_id, row.user_id, row.seit, row.entfernt = t.id, u.id, seit, False
    db.flush()


def fremde_mitglieder(db: Session) -> dict[int, tuple[str, str]]:
    """user_id (Schatten-Konto) -> (Heimat, Kennung dort) fuer Mitglieder, die ueber das Netz beigetreten sind."""
    from .modelle import FedFremdNutzer, FedPartner
    ids = {uid for (uid,) in db.query(FedFremdTeamMitglied.user_id).filter(FedFremdTeamMitglied.entfernt.is_(False))}
    if not ids:
        return {}
    return {n.user_id: (p.instanz, n.remote_id) for n, p in
            db.query(FedFremdNutzer, FedPartner).join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id)
            .filter(FedFremdNutzer.user_id.in_(ids))}
