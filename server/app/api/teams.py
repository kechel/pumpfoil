"""Teams: anlegen, einstellen, beitreten, Bestenlisten, Freigabe (31.10.2026). Regeln: app/teams.py,
Plan: docs/TEAMS.md.

Drei Router:
  * `router` (/api/teams) — angemeldet, hinter `require_social` (main.py).
  * `public_router` (/api/public/teams) — OHNE Login, nur die Bestenlisten oeffentlicher, freigegebener
    Teams in Gast-Form (Rang, Name, Initialen, Wert).
  * `admin_router` (/api/admin/teams) — Freigabe-Warteschlange.

Antworten verraten nichts Ueberfluessiges: ein Team, das man nicht sehen darf, ist 404 wie eines, das es
nicht gibt.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from .. import models, teams as T, zeitverbergen
from ..db import get_db
from ..ratelimit import rate_limit
from .deps import current_admin, current_user

router = APIRouter(prefix="/api/teams", tags=["teams"])
public_router = APIRouter(prefix="/api/public/teams", tags=["teams"])
admin_router = APIRouter(prefix="/api/admin/teams", tags=["admin"])


def _404() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "not found")


def _sportarten() -> set[str]:
    from ..sportarten import FOIL
    return set(FOIL) | {"pumpfoil", "all"}


def _team_fuer(db: Session, slug: str, user: models.User | None) -> tuple[models.Team, models.TeamMitglied | None]:
    """Team zu einer Adresse — nur, wenn der Betrachter es sehen darf."""
    t, _um = T.finde(db, slug)
    if t is None:
        raise _404()
    m = T.mitglied(db, t.id, user.id if user else None)
    if m is None and not T.oeffentlich_sichtbar(t):
        raise _404()
    return t, m


def _leiter(db: Session, slug: str, user: models.User) -> models.Team:
    t, m = _team_fuer(db, slug, user)
    if not T.ist_leiter(m):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_leiter")
    return t


def _verwalter(db: Session, slug: str, user: models.User) -> tuple[models.Team, models.TeamMitglied]:
    t, m = _team_fuer(db, slug, user)
    if not T.darf_verwalten(m):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_verwalter")
    return t, m


def _event_verwalter(db: Session, slug: str, event_id: int, user: models.User) -> tuple[models.Team, models.TeamMitglied | None]:
    """Wie _verwalter; dazu (Federation, 27.11.2026) bei angenommenen Vorschlaegen („promoted") auch die globalen
    Verwalter des Knotens (Admin, Leitung/Moderation des offiziellen Teams) — T.global_verwalter."""
    try:
        return _verwalter(db, slug, user)
    except HTTPException:
        t, m = _team_fuer(db, slug, user)
        if T.ist_promoted(_event(db, t, event_id)) and T.global_verwalter(db, user):
            return t, m
        raise


def _kurz(t: models.Team, intern: bool, db: Session, sportarten: list[str] | None = None) -> dict:
    if sportarten is None:
        sportarten = T.sportarten(db, [t.id])[t.id]
    return {"id": t.id, **T.auftritt(t, intern), "sportarten": sportarten}


def _team_out(db: Session, t: models.Team, m: models.TeamMitglied | None) -> dict:
    intern = T.aktiv(m) or (m is not None and m.status == "angefragt")
    mitglied_aktiv = T.aktiv(m)
    anzahl = int(db.query(func.count(models.TeamMitglied.id))
                 .filter_by(team_id=t.id, status="aktiv").scalar() or 0)
    out = {
        **_kurz(t, intern, db),
        "mitglieder_anzahl": anzahl,
        "oeffentlich": bool(t.oeffentlich),
        "bestenlisten_oeffentlich": T.bestenlisten_oeffentlich(t),
        "anmeldungen_zulassen": bool(t.anmeldungen_zulassen),
        "automatisch_akzeptieren": bool(t.automatisch_akzeptieren),
        "mitglieder_sichtbar": t.mitglieder_sichtbar,
        "meine_rolle": m.rolle if mitglied_aktiv else None,
        "mein_status": m.status if m is not None else None,
        "darf_bestenlisten": mitglied_aktiv or T.bestenlisten_oeffentlich(t),
        # Offizielles Team (server/.env TEAM_GLOBAL): nur hier gibt es beim Event-Anlegen „global" (06.11.2026).
        "offiziell": t.id == T.offizielles_team_id(db),
        "darf_mitglieder": mitglied_aktiv or (T.oeffentlich_sichtbar(t) and t.mitglieder_sichtbar == "angemeldete"),
        # Team-Chat nur fuer aktive Mitglieder (Zugriff prueft chat._require_access).
        "chat_scope": T.chat_scope(t.id) if mitglied_aktiv else None,
        # Offene Beitrittsanfragen — nur fuer Leitung/Moderatoren (Badge auf der Teamseite, Jan 01.11.2026).
        "anfragen_offen": int(db.query(func.count(models.TeamMitglied.id))
                              .filter_by(team_id=t.id, status="angefragt").scalar() or 0) if T.darf_verwalten(m) else 0,
    }
    if T.ist_leiter(m):
        spots = (db.query(models.Spot.id, models.Spot.name)
                 .join(models.TeamSpot, models.TeamSpot.spot_id == models.Spot.id)
                 .filter(models.TeamSpot.team_id == t.id).all())
        out.update({
            "freigabe": t.freigabe, "freigabe_notiz": t.freigabe_notiz,
            "auftritt_geaendert": T.auftritt_geaendert(t),
            "frei": T.auftritt(t, False) if t.frei_am else None,
            "spots": [{"id": i, "name": n} for i, n in spots],
        })
    elif mitglied_aktiv:
        spots = (db.query(models.Spot.id, models.Spot.name)
                 .join(models.TeamSpot, models.TeamSpot.spot_id == models.Spot.id)
                 .filter(models.TeamSpot.team_id == t.id).all())
        out["spots"] = [{"id": i, "name": n} for i, n in spots]
    return out


# ------------------------------------------------------------------------- Anlegen/Liste ----

class NeuIn(BaseModel):
    name: str = Field(min_length=T.NAME_MIN, max_length=T.NAME_MAX)
    slug: str | None = Field(default=None, max_length=T.SLUG_MAX)


def _name_pruefen(db: Session, name: str, team_id: int | None = None) -> str:
    name = " ".join((name or "").split())
    if not T.NAME_MIN <= len(name) <= T.NAME_MAX:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "name_laenge")
    belegt = (db.query(models.Team.id)
              .filter(func.lower(models.Team.name) == name.lower(), models.Team.id != (team_id or 0),
                      models.Team.geloescht_am.is_(None)).first())
    if belegt is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "name_belegt")
    return name


def _slug_pruefen(db: Session, slug: str, team_id: int | None = None, admin: bool = False) -> str:
    slug = (slug or "").strip().lower()
    fehler = T.slug_fehler(slug)
    # Reservierte Adressen („pumpfoil", „official" …) nur fuer Admins — fuers offizielle Team (06.11.2026).
    if fehler == "slug_reserviert" and admin:
        fehler = None
    if fehler:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, fehler)
    if not T.slug_frei(db, slug, team_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "slug_belegt")
    return slug


@router.get("/slug")
def slug_vorschlag(name: str = "", slug: str = "", team_id: int | None = None,
                   _u: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Vorschlag aus dem Namen bzw. Pruefung einer Wunschadresse."""
    if slug:
        s = slug.strip().lower()
        fehler = T.slug_fehler(s) or (None if T.slug_frei(db, s, team_id) else "slug_belegt")
        return {"slug": s, "frei": fehler is None, "fehler": fehler}
    return {"slug": T.freier_slug(db, name), "frei": True, "fehler": None}


@router.post("")
def anlegen(body: NeuIn, user: models.User = Depends(current_user), db: Session = Depends(get_db),
            _rl: None = Depends(rate_limit(10, 3600, "team-neu"))) -> dict:
    geleitet = int(db.query(func.count(models.TeamMitglied.id))
                   .join(models.Team, models.Team.id == models.TeamMitglied.team_id)
                   .filter(models.TeamMitglied.user_id == user.id, models.TeamMitglied.rolle == "leiter",
                           models.Team.geloescht_am.is_(None)).scalar() or 0)
    if geleitet >= T.MAX_TEAMS_JE_PERSON:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "zu_viele_teams")
    name = _name_pruefen(db, body.name)
    slug = _slug_pruefen(db, body.slug, admin=bool(user.is_admin)) if body.slug else T.freier_slug(db, name)
    t = models.Team(name=name, slug=slug, angelegt_von=user.id, farbe="cyan")
    db.add(t)
    db.flush()
    db.add(models.TeamMitglied(team_id=t.id, user_id=user.id, rolle="leiter", status="aktiv",
                               zustimmung_am=T._jetzt()))
    for i, k in enumerate(T.STANDARD_TAFELN):
        db.add(models.TeamTafel(team_id=t.id, kennzahl=k, reihenfolge=i))
    db.commit()
    return {"slug": t.slug, "id": t.id}


@router.get("/mine")
def meine(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Meine Teams (aktiv + angefragt) — fuer Home-Links und die Profilseite."""
    M = models.TeamMitglied
    out = []
    zeilen = (db.query(M, models.Team).join(models.Team, models.Team.id == M.team_id)
              .filter(M.user_id == user.id, models.Team.geloescht_am.is_(None)).order_by(M.seit.asc()).all())
    sp = T.sportarten(db, [t.id for _m, t in zeilen])
    w = T.meine_wertbaren(db, user.id)    # primaeres Team (10.11.2026)
    og = T.offizielles_team_id(db)
    for m, t in zeilen:
        offen = 0
        if T.darf_verwalten(m):
            offen = int(db.query(func.count(M.id)).filter_by(team_id=t.id, status="angefragt").scalar() or 0)
            offen += T.einladungen_offen(db, t.id)    # Mitmach-Einladungen zu Team-Events zaehlen mit (16.11.2026)
            offen += T.vorschlag_bescheide(db, t.id)  # Entscheidung ueber einen Global-Vorschlag, noch ungesehen
        out.append({**_kurz(t, True, db, sp[t.id]), "rolle": m.rolle, "status": m.status, "anfragen": offen,
                    "freigabe": t.freigabe if T.ist_leiter(m) else None,
                    # zaehlt in globalen Events (freigegeben, oeffentlich) — und ist das Team, fuer das man antritt
                    "wertbar": t.id in w["teams"],
                    # Markierung (Jan, 11.11.2026: „es geht doch nur um die markierung, mit welchem team ich per default an
                    # events teilnehme"): waehlbar ist JEDES Team mit aktiver Mitgliedschaft ausser dem offiziellen; der Stern
                    # steht am gewaehlten, ohne Wahl am Team, fuer das man tatsaechlich antritt.
                    "waehlbar": m.status == "aktiv" and t.id != og,
                    "primaer": t.id == (w["primaer_alle"] or w["effektiv"]),
                    "primaer_gewaehlt": t.id == w["primaer_alle"]})
    return out


@router.put("/{slug}/primaer")
def primaer_setzen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Primaeres Team (Jan, 10.11.2026): fuer dieses Team tritt man in globalen Events an, solange man im Event nichts
    anderes waehlt. Waehlbar ist jedes Team mit aktiver Mitgliedschaft ausser dem offiziellen (11.11.2026); zaehlt das
    gewaehlte in globalen Events nicht (nicht freigegeben / Bestenlisten nicht oeffentlich), gilt dort die Standardregel."""
    t, m_ = _team_fuer(db, slug, user)
    if m_ is None or m_.status != "aktiv" or t.id == T.offizielles_team_id(db):
        raise HTTPException(status.HTTP_409_CONFLICT, "team_nicht_waehlbar")
    T.events_zuordnung_sichern(db)   # beendete, noch offene Events behalten die alte Zuordnung
    T.teamwahl_festhalten(db, user.id)   # Events in den letzten 6 h behalten das bisherige Team
    M = models.TeamMitglied
    for m in db.query(M).filter(M.user_id == user.id).all():
        m.primaer = m.team_id == t.id
    db.commit()
    return {"primaer": t.slug}


class MeinTeamIn(BaseModel):
    team_id: int | None = None


@router.put("/{slug}/events/{event_id}/mein-team")
def event_mein_team(slug: str, event_id: int, body: MeinTeamIn, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    """Fuer welches Team man in DIESEM globalen Event antritt (10.11.2026); `team_id` null = wieder das primaere.
    Aenderbar bis zum Ende — danach steht die Zuordnung (events_zuordnung_sichern)."""
    t, _m = _team_fuer(db, slug, user)
    e = _event(db, t, event_id)
    mehr = T.ist_mehrteam(db, e)
    if not T.ist_global(e) and not mehr:
        raise HTTPException(status.HTTP_409_CONFLICT, "kein_globales_event")
    if not T.teamwahl_offen(e):
        raise HTTPException(status.HTTP_409_CONFLICT, "teamwahl_geschlossen")   # 6 h vor Ende (10.11.2026)
    W = models.TeamEventTeamWahl
    alt = db.query(W).filter(W.event_id == e.id, W.user_id == user.id).first()
    if body.team_id is None:
        if alt:
            db.delete(alt)
    else:
        erlaubt = (set(T.mitglieder_team_ids(db, user.id)) & set(T.event_team_ids(db, e))) if mehr \
            else set(T.meine_wertbaren(db, user.id)["teams"])
        if body.team_id not in erlaubt:
            raise HTTPException(status.HTTP_409_CONFLICT, "team_nicht_wertbar")
        if alt:
            alt.team_id = body.team_id
        else:
            db.add(W(event_id=e.id, user_id=user.id, team_id=body.team_id))
    db.commit()
    return _mein_team_mehr(db, e, user.id) if mehr else _mein_team(db, e, user.id)


def _mein_team_mehr(db: Session, e: models.TeamEvent, uid: int) -> dict | None:
    """Teamwahl in einem Event mehrerer Teams (16.11.2026): nur wer in mindestens zwei beteiligten Teams ist; Form wie
    `_mein_team`, damit die Eventseite dieselbe Auswahl zeigt."""
    meine = [tid for tid in T.event_team_ids(db, e) if tid in set(T.mitglieder_team_ids(db, uid))]
    if len(meine) < 2:
        return None
    W, M = models.TeamEventTeamWahl, models.TeamMitglied
    gewaehlt = db.query(W.team_id).filter(W.event_id == e.id, W.user_id == uid).scalar()
    prim = db.query(M.team_id).filter(M.user_id == uid, M.status == "aktiv", M.primaer.is_(True)).scalar()
    eff = (T.event_zuordnung(db, e).get("mitglieder", {}).get(str(uid)) or [None])[0]
    teams = {x.id: x for x in db.query(models.Team).filter(models.Team.id.in_(meine)).all()}
    def kurz(tid):
        a = T.auftritt(teams[tid], True)
        return {"id": tid, "slug": a["slug"], "name": a["name"], "logo_url": a["logo_url"], "farbe": a["farbe"]}
    return {"auswahl": [kurz(i) for i in meine], "nicht_zaehlend": [], "gewaehlt": gewaehlt if gewaehlt in meine else None,
            "primaer": prim if prim in meine else None, "markiert": prim, "effektiv": eff, "aenderbar": T.teamwahl_offen(e),
            "schluss": (T._aware(e.ende) - T.TEAMWAHL_SCHLUSS).isoformat()}


def _mein_team(db: Session, e: models.TeamEvent, uid: int) -> dict | None:
    """Teamwahl des Betrachters fuer ein globales Event: Auswahl (seine wertbaren Teams), Wahl, effektives Team.
    `nicht_zaehlend` (11.11.2026): seine uebrigen Teams (aktiv, nicht das offizielle), die in globalen Events nicht
    auftauchen — die Seite zeigt sie ausgegraut mit Grund, damit niemand die Wahl vergeblich sucht."""
    w = T.meine_wertbaren(db, uid, e.id)
    M = models.TeamMitglied
    og = T.offizielles_team_id(db)
    uebrige = [tid for (tid,) in db.query(M.team_id).join(models.Team, models.Team.id == M.team_id)
               .filter(M.user_id == uid, M.status == "aktiv", models.Team.geloescht_am.is_(None)).order_by(M.team_id).all()
               if tid != og and tid not in w["teams"]]
    if not w["teams"] and not uebrige:
        return None
    teams = {x.id: x for x in db.query(models.Team).filter(models.Team.id.in_(w["teams"] + uebrige)).all()}
    def kurz(tid):
        a = T.auftritt(teams[tid], True)
        return {"id": tid, "slug": a["slug"], "name": a["name"], "logo_url": a["logo_url"], "farbe": a["farbe"]}
    return {"auswahl": [kurz(i) for i in w["teams"]], "nicht_zaehlend": [kurz(i) for i in uebrige],
            "gewaehlt": w["gewaehlt"], "primaer": w["primaer"], "markiert": w["primaer_alle"],
            "effektiv": w["effektiv"], "aenderbar": T.teamwahl_offen(e),
            "schluss": (T._aware(e.ende) - T.TEAMWAHL_SCHLUSS).isoformat()}


@router.get("/liste")
def liste(_u: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Community-Abschnitt: nur freigegebene Teams, in ihrer freigegebenen Fassung."""
    M = models.TeamMitglied
    zahl = dict(db.query(M.team_id, func.count(M.id)).filter(M.status == "aktiv").group_by(M.team_id).all())
    offiziell = T.offizielles_team_id(db)
    teams = [t for t in db.query(models.Team).filter(models.Team.frei_am.isnot(None), models.Team.geloescht_am.is_(None)).all()
             if t.id != offiziell]   # das offizielle Team ist der Ort der globalen Events, kein Team zum Mitmachen
    sp = T.sportarten(db, [t.id for t in teams])
    out = [{**_kurz(t, False, db, sp[t.id]), "mitglieder_anzahl": int(zahl.get(t.id, 0)),
            "anmeldungen_zulassen": bool(t.anmeldungen_zulassen),
            "bestenlisten_oeffentlich": T.bestenlisten_oeffentlich(t)} for t in teams]
    # Aktivitaet (Jan, 02.11.2026: „die 10 most active teams"): Sessions der aktiven Mitglieder in den letzten 30 Tagen.
    # Gezaehlt wie die Team-Summen sonst auch nur sichtbare (nicht geloeschte, nicht gemeldete, fertige) Aufnahmen.
    S = models.Session
    seit = datetime.now(timezone.utc) - timedelta(days=30)
    aktiv = dict(db.query(M.team_id, func.count(func.distinct(S.id)))
                 .join(S, S.user_id == M.user_id)
                 .filter(M.status == "aktiv", M.team_id.in_([t.id for t in teams]),
                         S.started_at >= seit, S.deleted.isnot(True), S.flagged.isnot(True),
                         S.status.notin_(("recording", "live")))
                 .group_by(M.team_id).all()) if teams else {}
    for x, t in zip(out, teams):
        x["sessions_30d"] = int(aktiv.get(t.id, 0))
    out.sort(key=lambda x: (-x["mitglieder_anzahl"], (x["name"] or "").lower()))
    return out


def _fed_weit(db: Session, e: models.TeamEvent) -> bool:
    from ..federation.fedweit import ist_fed_weit
    return ist_fed_weit(db, e)


def _event_kurz(db: Session, e: models.TeamEvent, t: models.Team, intern: bool, jetzt) -> dict:
    """Event ohne Bestenlisten, fuer Community-Seite und Event-Uebersicht."""
    tafeln_ = T.event_tafeln(e)
    # GPS-Kunst laesst alle Sportarten zu (app/kunst.py) — kein Sportart-Badge; summen_sportart ist dort nur der
    # Vorgabewert „pumpfoil" ohne Bedeutung (Jan, 23.11.2026).
    from .. import kunst as K
    sportarten = ([] if e.vorlage == K.VORLAGE else
                  list(dict.fromkeys(tf.sportart for tf in tafeln_)) or [e.summen_sportart or "pumpfoil"])
    ids = T.event_spots(e)
    spots = ([{"id": i, "name": n} for i, n in db.query(models.Spot.id, models.Spot.name)
              .filter(models.Spot.id.in_(ids)).all()] if ids else [])
    a = T.auftritt(t, intern)
    # Bild unten in der Kachel (Jan, 10.11.2026): das Eventbild, sonst — wie auf der Eventseite — das Teambild, wenn
    # das Event es zeigen soll (teambild_zeigen). Teambild ueber auftritt(): ausserhalb des Teams nur das freigegebene.
    if e.banner_url:
        bild, fokus = e.banner_url, e.banner_fokus
    elif e.teambild_zeigen is not False and a.get("banner_url"):
        bild, fokus = a["banner_url"], a.get("banner_fokus")
    else:
        bild, fokus = None, None
    return {"id": e.id, "titel": e.titel, "beschreibung": e.beschreibung, "start": T._aware(e.start).isoformat(),
            "ende": T._aware(e.ende).isoformat(), "zeitzone": e.zeitzone, "status": T.event_status(e, jetzt),
            "sportarten": sportarten, "spots": spots, "global": T.ist_global(e),
            # Federation (27.11.2026): Etikett „Global" = federationsweit, sonst „Lokal"
            "fed_weit": _fed_weit(db, e),
            "promoted_by": T.promoted_by(t) if T.ist_promoted(e) else None,
            "banner_url": bild, "banner_fokus": fokus,
            "team": {"slug": a["slug"], "name": a["name"], "logo_url": a["logo_url"], "farbe": a["farbe"], "land": a["land"]}}


def _events_sichtbar(db: Session, uid: int):
    """Events fuer die Community-Seite und „Alle Events": seit 06.11.2026 NUR globale (Jan: „team-interne events
    interessieren niemanden ausser den team-mitgliedern") — Team-Events stehen auf der Teamseite. Liefert (Abfrage,
    eigene Team-IDs)."""
    E, Tm = models.TeamEvent, models.Team
    eigene = set(T.mitglieder_team_ids(db, uid))
    q = (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
         .filter(E.geloescht_am.is_(None), Tm.geloescht_am.is_(None), E.global_event.is_(True)))
    return q, eigene


@router.get("/liste/vergleich")
def vergleich(period: str = "30d", top: int = 5, sport: str = "pumpfoil", region: str = "all",
              _u: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Team-Bestenlisten der Community: je Kennzahl die Summe der besten 3/5/10 Fahrer eines Teams (T.vergleich).
    `sport` seit 05.11.2026 (Jan: „es wird auch teams nur fuer foilscoot oder gemischt geben, es soll halt jeweils
    immer nur die gleiche sportart verglichen werden") — dieselbe Sportart-Wahl wie die Bestenliste der Mitglieder."""
    from .community import PERIODS
    from ..sportarten import SPORTS
    period = period if period in PERIODS else "30d"
    top = top if top in T.VERGLEICH_TOP else 5
    from .. import sportmix
    sport = sportmix.gueltig(sport if sport != "all" else "pumpfoil")   # auch Mischungen (08.11.2026)
    # Region (05.11.2026, app/regionen.py): Teams nach ihrer Herkunft — ein polnisches Team steht unter Polen und unter
    # Europa, ein Team mit Herkunft „Europa" nur unter Europa, eines mit „Erde" nur in Global.
    from .. import regionen
    region = regionen.pruefen(region)
    teams = [z for z in T.vergleich(db, period, top, sport) if regionen.passt(z.get("land"), region)]
    # Quellen klein unter der Liste (community.quellen): womit die Mitglieder der gezeigten Teams im Zeitraum fuhren.
    from .community import _cutoff, quellen
    mitglieder = {u for z in teams for u in T.mitglieder_ids(db, z["team_id"])} if teams and "team_id" in teams[0] else set()
    if not mitglieder and teams:
        slugs = {z["slug"] for z in teams}
        for t in db.query(models.Team).filter(models.Team.frei_slug.in_(slugs)).all():
            mitglieder |= set(T.mitglieder_ids(db, t.id))
    q = quellen(db, user_ids=mitglieder, sport=sport, cut=_cutoff(period)) if mitglieder else []
    return {"period": period, "top": top, "sport": sport, "region": region, "teams": teams, "quellen": q}


# Community-Seite: beendete Events so lange nach dem Einfrieren noch zeigen (Jan, 09.11.2026).
COMMUNITY_NACHLAUF = timedelta(days=3)   # ab dem Event-ENDE (Jan, 09.11.2026: „3 tage lang nach ende")


@router.get("/liste/events")
def liste_events(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Community-Abschnitt (Jan, 01.11.2026): laufende Events und solche, die in den naechsten Tagen beginnen
    (T.EVENT_VORSCHAU), alle. Ohne Bestenlisten — die stehen auf der Event-Seite. Seit 08.11.2026 auch beendete, die
    noch nicht eingefroren sind („Results pending", Jan: „zeigen wir da trotzdem noch mit an"); seit 09.11.2026 alle bis
    COMMUNITY_NACHLAUF (3 Tage) nach dem ENDE, eingefroren oder nicht (Jan: „3 tage lang nach ende"), und kommende ab 10 Tagen
    vorher (T.EVENT_VORSCHAU).
    Reihenfolge: laufende, in Auswertung, beendete, dann kommende."""
    jetzt = T._jetzt()
    E = models.TeamEvent
    q, eigene = _events_sichtbar(db, user.id)
    rows = (q.filter(E.ende > jetzt - COMMUNITY_NACHLAUF, E.start <= jetzt + T.EVENT_VORSCHAU)
            .order_by(E.start).limit(200).all())   # alle zeigen (Jan); die Grenze ist nur ein Notanker
    rang = {"laeuft": 0, "auswertung": 1, "beendet": 2, "kommend": 3}
    # Innerhalb: laufende/kommende nach Start, vorbei/beendete zuletzt beendet zuerst — eindeutig, nicht von der
    # Reihenfolge der DB abhaengig (CI 09.11.2026: zwei Events mit gleichem Start standen mal so, mal so).
    def schluessel(r):
        st = T.event_status(r[0], jetzt)
        zeit = T._aware(r[0].start).timestamp() if st in ("laeuft", "kommend") else -T._aware(r[0].ende).timestamp()
        return (rang.get(st, 3), zeit, r[0].id)
    rows.sort(key=schluessel)
    out = [_event_kurz(db, e, t, t.id in eigene, jetzt) for e, t in rows]
    try:  # Federation: globale Events der Partner, ohne die hier ausgeblendeten
        from ..federation import events as fev
        out = fev.einordnen(out, fev.kacheln_global_aktuell(db, jetzt, T.EVENT_VORSCHAU, COMMUNITY_NACHLAUF))
    except Exception:  # noqa: BLE001
        db.rollback()
    return out


@router.get("/liste/events/meine")
def liste_events_meine(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Community, unter den globalen (Jan, 06.11.2026: „das sollte zusaetzlich wieder rein unter Global events … ruhig
    alle events"): Team-Events der eigenen Teams (aktive Mitgliedschaft) — laufende, kommende und die der letzten 7 Tage,
    laufende zuerst, dann kommende, dann vergangene."""
    eigene = T.mitglieder_team_ids(db, user.id)
    try:  # Federation: Team-Events von Teams auf Partner-Instanzen, in denen man Mitglied ist
        from ..federation import events as fev
        fremde = fev.kacheln_team(db, user.id)
    except Exception:  # noqa: BLE001
        db.rollback()
        fremde = []
    if not eigene:
        from ..federation import events as fev
        return fev.einordnen([], fremde, fev.RANG_MEINE)
    jetzt = T._jetzt()
    E, Tm = models.TeamEvent, models.Team
    mit = {i for tid in eigene for i in T.mehrteam_event_ids(db, tid)}   # Events mehrerer Teams (16.11.2026)
    rows = (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
            .filter(or_(E.team_id.in_(eigene), E.id.in_(list(mit) or [-1])), E.geloescht_am.is_(None),
                    Tm.geloescht_am.is_(None), E.global_event.isnot(True), E.ende > jetzt - timedelta(days=7))
            .order_by(E.start).limit(200).all())
    gruppe = lambda e: 0 if T._aware(e.start) <= jetzt < T._aware(e.ende) else (1 if T._aware(e.start) > jetzt else 2)
    rows.sort(key=lambda r: (gruppe(r[0]), T._aware(r[0].start) if gruppe(r[0]) < 2 else -T._aware(r[0].ende).timestamp()))
    out = [_event_kurz(db, e, t, True, jetzt) for e, t in rows]
    if fremde:
        from ..federation import events as fev
        out = fev.einordnen(out, fremde, fev.RANG_MEINE)
    return out


@router.get("/liste/events/alle")
def liste_events_alle(offset: int = 0, n: int = 20, user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)) -> list[dict]:
    """Event-Uebersicht, seitenweise (Endlos-Scrollen, Jan 01.11.2026): erst laufende (frueheste zuerst), dann
    kommende (naechste zuerst), dann vergangene (zuletzt beendete zuerst)."""
    jetzt = T._jetzt()
    E = models.TeamEvent
    n = max(1, min(n, 50))
    q, eigene = _events_sichtbar(db, user.id)
    gruppe = case((and_(E.start <= jetzt, E.ende > jetzt), 0), (E.start > jetzt, 1), else_=2)
    # Innerhalb der Gruppen: 0/1 nach Start aufsteigend, 2 nach Ende absteigend (Epoch-Sekunden, Vorzeichen).
    sek = case((E.ende <= jetzt, -func.extract("epoch", E.ende)), else_=func.extract("epoch", E.start))
    rows = q.order_by(gruppe, sek, E.id).offset(max(0, offset)).limit(n).all()
    out = [_event_kurz(db, e, t, t.id in eigene, jetzt) for e, t in rows]
    if offset <= 0:
        try:  # Federation: globale Events der Partner (wenige) auf der ersten Seite einsortieren
            from ..federation import events as fev
            out = fev.einordnen(out, fev.kacheln_global(db), {"laeuft": 0, "kommend": 1, "auswertung": 2, "beendet": 2})
        except Exception:  # noqa: BLE001
            db.rollback()
    return out


# ------------------------------------------------------------------------------ Teamseite ----

@router.get("/einladung/{token}")
def einladung_ansehen(token: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                      _rl: None = Depends(rate_limit(60, 900, "team-einladung"))) -> dict:
    """Was ein Einladungslink bewirkt — fuer den Beitritts-Dialog (zeigt die INTERNE Fassung: wer den
    Link hat, wurde vom Team eingeladen)."""
    e = T.einladung_finden(db, token)
    if e is None:
        raise _404()
    t = db.get(models.Team, e.team_id)
    if t is None or t.geloescht_am is not None:
        raise _404()
    m = T.mitglied(db, t.id, user.id)
    return {**_kurz(t, True, db), "art": e.art, "oeffentlich": bool(t.oeffentlich),
            "mein_status": m.status if m else None}


@router.post("/einladung/{token}")
def einladung_annehmen(token: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                       _rl: None = Depends(rate_limit(30, 900, "team-einladung-an"))) -> dict:
    e = T.einladung_finden(db, token)
    if e is None:
        raise _404()
    t = db.get(models.Team, e.team_id)
    if t is None or t.geloescht_am is not None:
        raise _404()
    return _beitreten(db, t, user, "aktiv" if e.art == "join" else "angefragt", e)


def _beitreten(db: Session, t: models.Team, user: models.User, ziel: str,
               e: models.TeamEinladung | None = None) -> dict:
    m = T.mitglied(db, t.id, user.id)
    if ziel == "aktiv":
        T.events_teilnehmer_sichern(db, t.id)
        T.primaer_festhalten(db, [user.id])   # bisheriges Team bleibt das primaere (11.11.2026)
    if m is not None:
        if m.status == "angefragt" and ziel == "aktiv":
            m.status, m.seit, m.zustimmung_am = "aktiv", T._jetzt(), T._jetzt()
            db.commit()
        return {"status": m.status, "slug": t.slug}
    db.add(models.TeamMitglied(team_id=t.id, user_id=user.id, rolle="mitglied", status=ziel,
                               zustimmung_am=T._jetzt()))
    if e is not None:
        e.genutzt = (e.genutzt or 0) + 1
    db.commit()
    return {"status": ziel, "slug": t.slug}


@router.get("/{slug}")
def ansehen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t, m = _team_fuer(db, slug, user)
    return _team_out(db, t, m)


@router.post("/{slug}/beitreten")
def beitreten(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
              _rl: None = Depends(rate_limit(30, 900, "team-beitreten"))) -> dict:
    """Knopf auf der Teamseite (Jan: nur wenn „Anmeldungen zulassen"; „automatisch akzeptieren" entscheidet)."""
    t, _m = _team_fuer(db, slug, user)
    if not t.anmeldungen_zulassen:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "anmeldungen_aus")
    return _beitreten(db, t, user, "aktiv" if t.automatisch_akzeptieren else "angefragt")


@router.post("/{slug}/austreten")
def austreten(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Austreten bzw. Anfrage zurueckziehen. Der Leiter muss erst uebergeben (oder das Team loeschen)."""
    t, m = _team_fuer(db, slug, user)
    if m is None:
        raise _404()
    if m.rolle == "leiter":
        raise HTTPException(status.HTTP_409_CONFLICT, "leiter_erst_uebergeben")
    T.events_teilnehmer_sichern(db, t.id)
    db.delete(m)
    db.flush()
    T.primaer_festhalten(db, [user.id])   # war es das primaere: jetzt das groesste der verbleibenden, fest (11.11.2026)
    T.chat_raus(db, t.id, user.id)
    db.commit()
    return {"ok": True}


@router.get("/{slug}/bestenlisten")
@zeitverbergen.antwort   # Zeilen mit started_at + user_id: „Uhrzeit verbergen" (app/zeitverbergen.py)
def bestenlisten(slug: str, period: str = "30d", sprint: bool = False, user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    t, m = _team_fuer(db, slug, user)
    if not (T.aktiv(m) or T.bestenlisten_oeffentlich(t)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_mitglieder")
    from .community import PERIODS
    period = period if period in PERIODS else "30d"
    ids = T.mitglieder_ids(db, t.id)
    return {"period": period, "tafeln": [{**T.tafel_out(tf), "zeilen": T.tafel_berechnen(db, t, tf, period, ids)}
                                         for tf in T.tafeln(db, t.id, sprint=sprint)]}


def _darf_tafeln(t: models.Team, m: models.TeamMitglied | None) -> None:
    if not (T.aktiv(m) or T.bestenlisten_oeffentlich(t)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_mitglieder")


@router.get("/{slug}/statistik")
def statistik(slug: str, period: str = "30d", user: models.User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    """Teamsummen im Zeitraum — wer die Bestenlisten sehen darf, sieht auch die Summen."""
    from .community import PERIODS
    t, m = _team_fuer(db, slug, user)
    _darf_tafeln(t, m)
    return T.statistik(db, t, period if period in PERIODS else "30d")


@router.get("/{slug}/logbuch")
def logbuch(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Wer wann welchen Teamrekord gebrochen hat (naechtlich nachgefuehrt)."""
    t, m = _team_fuer(db, slug, user)
    _darf_tafeln(t, m)
    # „Uhrzeit verbergen": `gefahren_am` ist die Startzeit der Session.
    return zeitverbergen.liste_anwenden(db, T.logbuch(db, t.id), user.id, start_key="gefahren_am", ende_key="_")


# --------------------------------------------------------------------------------- Events ----

class EventTafelIn(BaseModel):
    kennzahl: str
    sportart: str = "pumpfoil"
    accel_only: bool = False   # Standard: auch Laeufe ohne Bewegungsdaten (Jan, 31.10.2026)
    nur_brett: bool = False
    foil_band: str = Field(default="all", max_length=30)


class EventIn(BaseModel):
    titel: str = Field(min_length=2, max_length=80)
    beschreibung: str | None = Field(default=None, max_length=1000)
    start: datetime
    ende: datetime
    zeitzone: str | None = Field(default=None, max_length=64)
    # Auch ganz ohne Bestenliste, wenn Gesamtsummen gewaehlt sind (Jan, 01.11.2026) — s. _event_pruefen.
    tafeln: list[EventTafelIn] = Field(default_factory=list, max_length=T.EVENT_MAX_TAFELN)
    spot_ids: list[int] = Field(default_factory=list, max_length=T.MAX_TEAMSPOTS)
    vorlage: str | None = Field(default=None, max_length=40)
    ohne_dateien: bool = False
    teambild_zeigen: bool = True
    summen: list[str] = Field(default_factory=list, max_length=len(T.EVENT_SUMMEN))
    # Nur fuer Events ohne Bestenliste: Sportart und Bewegungsdaten der Gesamtsummen (sonst aus den Bestenlisten).
    summen_sportart: str = "pumpfoil"
    summen_accel_only: bool = False
    # Globales Event (06.11.2026): nur im offiziellen Team; Team-Rangliste aus den besten N (0 = alle, None = Standard 5).
    global_event: bool = False
    fed_weit: bool | None = None   # Federation (01.12.2026): neues globales Event federationsweit? (Vorgabe ja)
    team_wertung_n: int | None = Field(default=None, ge=0, le=50)
    # GPS-Kunst (Vorlage „gpskunst", 18.11.2026, app/kunst.py): Runde alle N Tage, danach M Tage Abstimmung.
    kunst_runden_tage: int | None = Field(default=None, ge=1, le=62)
    kunst_abstimmen_tage: int | None = Field(default=None, ge=1, le=14)


def _kunst_json(body: EventIn) -> str | None:
    from .. import kunst as K
    if body.vorlage != K.VORLAGE:
        return None
    return json.dumps({"runden_tage": body.kunst_runden_tage or K.RUNDEN_TAGE_STANDARD,
                       "abstimmen_tage": body.kunst_abstimmen_tage or K.ABSTIMMEN_TAGE_STANDARD})


def _event_summen(body: EventIn) -> str | None:
    if any(k not in T.EVENT_SUMMEN for k in body.summen):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "summe")
    # In der festen Reihenfolge speichern, dann steht es auf der Seite immer gleich.
    return json.dumps([k for k in T.EVENT_SUMMEN if k in body.summen]) if body.summen else None


def _event_pruefen(db: Session, body: EventIn) -> tuple[str, str | None]:
    if body.start.tzinfo is None or body.ende.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "event_zeitzone")
    if body.ende <= body.start or body.ende - body.start > T.EVENT_MAX_DAUER:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "event_zeitraum")
    sporte = _sportarten()
    from .. import kunst as K
    if body.vorlage == K.VORLAGE:
        body.tafeln, body.summen = [], []      # GPS-Kunst hat keine Bestenlisten, sondern Galerie + Herzen
    elif not body.tafeln and not body.summen:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "event_leer")
    if body.summen_sportart not in sporte:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "tafel")
    for x in body.tafeln:
        if x.kennzahl not in T.EVENT_KENNZAHLEN or x.sportart not in sporte:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "tafel")
    ids = list(dict.fromkeys(body.spot_ids))
    if ids:
        gueltig = {i for (i,) in db.query(models.Spot.id).filter(models.Spot.id.in_(ids)).all()}
        ids = [i for i in ids if i in gueltig]
    return json.dumps([x.model_dump() for x in body.tafeln]), (json.dumps(ids) if ids else None)


def _global_pruefen(db: Session, t: models.Team, body: EventIn, e: models.TeamEvent | None = None) -> None:
    if body.global_event and t.id != T.offizielles_team_id(db) and not (e is not None and T.ist_promoted(e)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_offiziell")


def _nur_team(db: Session, slug: str | None, user: models.User) -> list[int] | None:
    """Filter „mein Team" an globalen Events: die Mitglieder dieses Teams — nur, wenn der Betrachter das Team sehen
    darf wie seine Bestenlisten (Mitglied oder oeffentlich)."""
    if not slug:
        return None
    t, m = _team_fuer(db, slug, user)
    _darf_tafeln(t, m)
    return T.mitglieder_ids(db, t.id)


def _event(db: Session, t: models.Team, event_id: int) -> models.TeamEvent:
    e = db.get(models.TeamEvent, event_id)
    if e is None or e.team_id != t.id or e.geloescht_am is not None:
        raise _404()
    return e


@router.get("/{slug}/events")
@zeitverbergen.antwort   # Zeilen mit started_at + user_id: „Uhrzeit verbergen" (app/zeitverbergen.py)
def events(slug: str, mix: bool = False, sprint: bool = False, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    t, m = _team_fuer(db, slug, user)
    _darf_tafeln(t, m)
    liste = T.events_liste(db, t.id, beendete=20)
    if any(T.event_einfrieren(db, e) for e in liste):
        db.commit()
    # Events anderer Teams, bei denen dieses Team mitmacht (16.11.2026): mit dem ausrichtenden Team rechnen und verlinken.
    gastgeber = lambda e: t if e.team_id == t.id else db.get(models.Team, e.team_id)   # noqa: E731
    return [{**T.event_out(db, gastgeber(e), e, mix=mix, sprint=sprint), "team_slug": gastgeber(e).slug} for e in liste]


@router.post("/{slug}/events")
@zeitverbergen.antwort   # Antwort enthaelt die Bestenlisten wie event_einzeln (R2-T2)
def event_anlegen(slug: str, body: EventIn, sprint: bool = False, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)   # Events auch fuer Moderatoren (Jan, 01.11.2026)
    offen = int(db.query(func.count(models.TeamEvent.id))
                .filter(models.TeamEvent.team_id == t.id, models.TeamEvent.eingefroren_am.is_(None),
                        models.TeamEvent.geloescht_am.is_(None)).scalar() or 0)
    if offen >= T.EVENT_MAX_OFFEN:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "zu_viele_events")
    tafeln_json, spots_json = _event_pruefen(db, body)
    _global_pruefen(db, t, body)
    e = models.TeamEvent(team_id=t.id, global_event=body.global_event, team_wertung_n=body.team_wertung_n, titel=body.titel.strip(), beschreibung=(body.beschreibung or "").strip() or None,
                         start=body.start, ende=body.ende, zeitzone=body.zeitzone, tafeln_json=tafeln_json,
                         spots_json=spots_json, vorlage=body.vorlage, ohne_dateien=body.ohne_dateien,
                         teambild_zeigen=body.teambild_zeigen, summen_json=_event_summen(body),
                         summen_sportart=body.summen_sportart, summen_accel_only=body.summen_accel_only,
                         kunst_json=_kunst_json(body))
    db.add(e)
    db.flush()
    if e.global_event:                                     # Federation (27.11.2026): Vorgabe federationsweit
        from ..federation.fedweit import standard_fed_weit
        standard_fed_weit(db, e, user.id, body.fed_weit is not False)
    db.commit()
    return T.event_out(db, t, e, sprint=sprint)


@router.get("/{slug}/events/{event_id}")
@zeitverbergen.antwort   # Zeilen mit started_at + user_id: „Uhrzeit verbergen" (app/zeitverbergen.py)
def event_einzeln(slug: str, event_id: int, team: str | None = None, mix: bool = False, sprint: bool = False,
                  klasse: str | None = None, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Ein Event direkt (Event-Seite), unabhaengig davon, wie weit es in der Liste zurueckliegt. Globale Events sieht
    jeder; `team` = nur die Zeilen der Mitglieder dieses Teams (Filter „mein Team")."""
    try:
        t, m = _team_fuer(db, slug, user)
    except HTTPException:
        # Event mehrerer Teams: Mitglieder der beteiligten Teams duerfen es sehen, auch wenn das ausrichtende Team fuer sie
        # intern ist (16.11.2026). Sonst bleibt es beim Fehler von _team_fuer.
        t = db.query(models.Team).filter(models.Team.slug == slug, models.Team.geloescht_am.is_(None)).first()
        e0 = db.get(models.TeamEvent, event_id) if t else None
        if not (e0 and e0.team_id == t.id and T.darf_event_sehen(db, user.id, e0)):
            raise
        m = None
    e = _event(db, t, event_id)
    sehen = T.darf_event_sehen(db, user.id, e)     # Events mehrerer Teams: nur Beteiligte (16.11.2026)
    if sehen is False and not user.is_admin:
        raise _404()
    if sehen is None and not T.ist_global(e):
        _darf_tafeln(t, m)
    if T.event_einfrieren(db, e):
        db.commit()
    if (e.vorschlag_status in ("angenommen", "abgelehnt") and not e.vorschlag_gesehen and m is not None
            and T.darf_verwalten(m)):
        e.vorschlag_gesehen = True     # Leitung/Moderation hat die Entscheidung gesehen -> Marker weg
        db.commit()
    out = T.event_out(db, t, e, nur_team_ids=_nur_team(db, team, user) if T.ist_global(e) else None,
                      betrachter=user.id, mix=mix, sprint=sprint, klasse=klasse)
    from .. import referee as R
    out["korrekturen"] = R.oeffentlich(db, e)          # Referee Board: oeffentliche Korrekturen (16.11.2026)
    out["referee"] = R.darf(db, user, t, e)
    # Teilnehmer duerfen Laeufe anderer zur Pruefung melden — bis zum Festschreiben (16.11.2026).
    if sehen:                                          # Event mehrerer Teams: Teamwahl wie bei globalen Events
        out["mein_team"] = _mein_team_mehr(db, e, user.id)
        if m is None:
            # Mitglied eines Gast-Teams: das ausrichtende Team ist fuer ihn evtl. intern -> Kopf der Eventseite von hier.
            out["gastgeber"] = {**_kurz(t, t.frei_am is None, db), "mein_status": None, "meine_rolle": None}
    out["melden"] = {"erlaubt": R.melden_offen(e, db) and R.in_wertung(db, t, e, user.id),
                     "gemeldet": R.gemeldete(db, e, nur_offen=True), "gesperrt": R.gemeldete(db, e), "ich": user.id}
    if T.ist_global(e):
        out["mein_team"] = _mein_team(db, e, user.id)   # primaeres Team / Wahl je Event (10.11.2026)
        # „Du bist angetreten für …" (Jan, 11.11.2026): nach dem Ende bzw. wenn die Teamwahl zu ist. Aus der Zuordnung des
        # Events (festgehalten zum Ende, sonst aktuell) — bei Events vor dem 10.11. koennen das mehrere Teams sein.
        z_ = T.event_zuordnung(db, e)
        tids = z_.get("mitglieder", {}).get(str(user.id), [])
        if tids:
            out["angetreten"] = [{k: (z_.get("teams", {}).get(str(tid)) or {}).get(k) for k in ("slug", "name", "logo_url", "farbe")}
                                 for tid in tids if str(tid) in z_.get("teams", {})]
            out["angetreten_mit_werten"] = any(
                tf.get("eigene") or any(r.get("user_id") == user.id for r in tf.get("zeilen", [])) for tf in out.get("tafeln", []))
    return out


# ------------------------------------------------------------------------------------------- Referee Board ----
# Jan, 16.11.2026: Laeufe aus der Wertung nehmen, in kontrollierten Schritten (Entwurf -> zur Pruefung -> veroeffentlicht
# mit ausdruecklicher Bestaetigung; Jan: allein moeglich, auch fuer Team-Leiter/Moderatoren). Regeln: app/referee.py.

class KorrekturIn(BaseModel):
    session_id: int
    lauf_start_ms: int
    grund: str
    kommentar_oeffentlich: str | None = Field(None, max_length=1000)
    notiz_intern: str | None = Field(None, max_length=4000)


class KorrekturPatch(BaseModel):
    grund: str | None = None
    kommentar_oeffentlich: str | None = Field(None, max_length=1000)
    notiz_intern: str | None = Field(None, max_length=4000)
    status: str | None = None


class KommentarIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def _referee_event(db: Session, slug: str, event_id: int, user: models.User) -> tuple[models.Team, models.TeamEvent]:
    from .. import referee as R
    t = db.query(models.Team).filter(models.Team.slug == slug, models.Team.geloescht_am.is_(None)).first()
    if t is None:
        raise _404()
    e = _event(db, t, event_id)
    if not R.darf(db, user, t, e):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "kein_referee")
    return t, e


def _session_im_event(db: Session, t: models.Team, e: models.TeamEvent, s: models.Session) -> bool:
    ids = T.event_teilnehmer(db, t, e)
    if ids != T.ALLE and s.user_id not in ids:
        return False
    a, b = T._aware(e.start), T._aware(e.ende)
    st = T._aware(s.started_at)
    en = T._aware(s.ended_at) if s.ended_at else st
    if st < b and en > a:
        return True
    return any(z.get("session_id") == s.id for tf in T._event_voll(db, t, e) for z in tf.get("zeilen") or [])


def _korrektur(db: Session, e: models.TeamEvent, kid: int) -> models.EventKorrektur:
    k = db.get(models.EventKorrektur, kid)
    if k is None or k.event_id != e.id:
        raise _404()
    return k


class MeldungIn(BaseModel):
    session_id: int
    run_idx: int
    grund: str
    text: str | None = Field(None, max_length=1000)


@router.post("/{slug}/events/{event_id}/melden")
def lauf_melden(slug: str, event_id: int, body: MeldungIn, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)) -> dict:
    """Teilnehmer markiert einen Lauf eines ANDEREN Fahrers zur Pruefung (Entwurf im Referee Board), s. referee.py."""
    from .. import event_laeufe as EL, referee as R
    t = db.query(models.Team).filter(models.Team.slug == slug, models.Team.geloescht_am.is_(None)).first()
    if t is None:
        raise _404()
    e = _event(db, t, event_id)
    if not R.melden_offen(e, db):
        raise HTTPException(status.HTTP_409_CONFLICT, "melden_vorbei")
    if body.grund not in R.GRUENDE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "grund")
    if not R.in_wertung(db, t, e, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nicht_in_wertung")
    s = db.get(models.Session, body.session_id)
    if s is None or s.deleted or s.result is None:
        raise _404()
    if s.user_id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "eigener_lauf")
    # Nur Laeufe, die in einer Bestenliste des Events stehen.
    if not any(z.get("session_id") == s.id and z.get("run_idx") == body.run_idx
               for tf in T._event_voll(db, t, e) for z in tf.get("zeilen") or []):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "kein_lauf")
    laeufe = EL._laeufe(s.started_at, s.result.segments_json, s.trim_start_ms)
    g = next((g for k, _a, _b, g in laeufe if k == body.run_idx), None)
    ab = EL.lauf_ms(g, int(s.trim_start_ms or 0)) if g is not None else None
    if ab is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "kein_lauf")
    start_ms = int(ab[0])
    K = models.EventKorrektur
    if any(abs(k.lauf_start_ms - start_ms) <= R.TOLERANZ_MS for k in db.query(K).filter(K.event_id == e.id, K.session_id == s.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "schon_gemeldet")   # einmal je Lauf, egal von wem
    if db.query(K).filter(K.event_id == e.id, K.erstellt_von == user.id, K.von_teilnehmer.is_(True)).count() >= R.MELDUNGEN_MAX:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "zu_viele")
    text = (body.text or "").strip()
    db.add(K(event_id=e.id, session_id=s.id, user_id=s.user_id, lauf_start_ms=start_ms, grund=body.grund, status="entwurf",
             erstellt_von=user.id, von_teilnehmer=True, notiz_intern=text or None))
    db.commit()
    R.referees_benachrichtigen(db, t, e, ausser=user.id)
    return {"ok": True, "gemeldet": R.gemeldete(db, e, nur_offen=True), "gesperrt": R.gemeldete(db, e)}


@router.get("/{slug}/events/{event_id}/referee")
def referee_board(slug: str, event_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from .. import referee as R
    t, e = _referee_event(db, slug, event_id, user)
    refs = R.referee_ids(db, t, e)
    f = R.frist_bis(e)
    K = models.EventKorrektur
    return {"event_id": e.id, "titel": e.titel, "status": "beendet" if e.eingefroren_am else "offen",
            "frist_bis": f.isoformat() if f else None, "wirkung_erlaubt": R.wirkung_erlaubt(e, db),
            "nur_ein_referee": len(refs) <= 1, "ich": user.id,
            "referees": sorted((db.get(models.User, u).display_name or f"#{u}") for u in refs if db.get(models.User, u)),
            "gruende": list(R.GRUENDE), "kandidaten": R.kandidaten(db, t, e),
            "korrekturen": [R.korrektur_out(db, k, intern=True)
                            for k in db.query(K).filter(K.event_id == e.id).order_by(K.id.desc()).all()]}


@router.post("/{slug}/events/{event_id}/referee")
def referee_anlegen(slug: str, event_id: int, body: KorrekturIn, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    """Neue Korrektur als ENTWURF — ohne Wirkung, bis sie (nach „zur Pruefung") veroeffentlicht wird."""
    from .. import event_laeufe as EL, referee as R
    t, e = _referee_event(db, slug, event_id, user)
    if body.grund not in R.GRUENDE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "grund")
    s = db.get(models.Session, body.session_id)
    if s is None or s.deleted or s.result is None:
        raise _404()
    # Nur Sessions, die im Event zaehlen koennen (R2-T1, Security-Review 22.11.2026): Fahrer nimmt teil und die Session
    # liegt im Zeitfenster — oder steht in einer Bestenliste des Events (Testmodus-Sessions ausserhalb des Fensters).
    # Vorher ging jede Session jedes Nutzers (Push an ihn, Name auf der Event-Seite).
    if not _session_im_event(db, t, e, s):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "kein_lauf")
    trim = int(s.trim_start_ms or 0)
    lauf = next((a for _k, a, _b, g in EL._laeufe(s.started_at, s.result.segments_json, trim)
                 if abs((EL.lauf_ms(g, trim) or (-1e12, 0))[0] - body.lauf_start_ms) <= R.TOLERANZ_MS), None)
    if lauf is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "kein_lauf")
    K = models.EventKorrektur
    doppelt = db.query(K).filter(K.event_id == e.id, K.session_id == s.id, K.status.in_(("entwurf", "offen", "veroeffentlicht"))).all()
    if any(abs(k.lauf_start_ms - body.lauf_start_ms) <= R.TOLERANZ_MS for k in doppelt):
        raise HTTPException(status.HTTP_409_CONFLICT, "schon_vorhanden")
    k = K(event_id=e.id, session_id=s.id, user_id=s.user_id, lauf_start_ms=body.lauf_start_ms, grund=body.grund,
          kommentar_oeffentlich=(body.kommentar_oeffentlich or "").strip() or None,
          notiz_intern=(body.notiz_intern or "").strip() or None, status="entwurf", erstellt_von=user.id)
    db.add(k)
    db.commit()
    return R.korrektur_out(db, k, intern=True)


@router.patch("/{slug}/events/{event_id}/referee/{kid}")
def referee_aendern(slug: str, event_id: int, kid: int, body: KorrekturPatch, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    from .. import referee as R
    t, e = _referee_event(db, slug, event_id, user)
    k = _korrektur(db, e, kid)
    jetzt = datetime.now(timezone.utc)
    felder = {f: getattr(body, f) for f in ("grund", "kommentar_oeffentlich", "notiz_intern") if getattr(body, f) is not None}
    if felder:
        # Veroeffentlicht (Jan, 16.11.2026): Kommentar und Notiz bleiben innerhalb der Frist aenderbar — sichtbar als
        # „bearbeitet am", der alte Text kommt ins interne Protokoll. Grund/Lauf nie: das waere eine andere Korrektur.
        if k.status == "veroeffentlicht" and "grund" not in felder:
            if not R.wirkung_erlaubt(e, db):
                raise HTTPException(status.HTTP_409_CONFLICT, "frist_abgelaufen")
            for f, alt_name in (("kommentar_oeffentlich", "oeffentlich"), ("notiz_intern", "intern")):
                if f in felder and (felder[f] or "").strip() != (getattr(k, f) or ""):
                    db.add(models.EventKorrekturKommentar(korrektur_id=k.id, user_id=user.id,
                                                          text=f"[{alt_name} vorher] {getattr(k, f) or '—'}"))
                    if f == "kommentar_oeffentlich":
                        k.bearbeitet_am = jetzt
        elif k.status not in ("entwurf", "offen"):
            raise HTTPException(status.HTTP_409_CONFLICT, "nicht_mehr_aenderbar")
        if "grund" in felder and felder["grund"] not in R.GRUENDE:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "grund")
        for f, v in felder.items():
            setattr(k, f, (v or "").strip() or None if f != "grund" else v)
        k.geaendert_am = jetzt
    ziel = body.status
    if ziel and ziel != k.status:
        if ziel not in R.UEBERGAENGE.get(k.status, ()):
            raise HTTPException(status.HTTP_409_CONFLICT, "uebergang")
        if ziel in ("veroeffentlicht", "aufgehoben") and not R.wirkung_erlaubt(e, db):
            raise HTTPException(status.HTTP_409_CONFLICT, "frist_abgelaufen")
        if ziel in ("veroeffentlicht", "aufgehoben"):
            vorher = R.werte_des_fahrers(db, t, e, k.user_id, frisch=False)
            k.status = ziel
            if ziel == "veroeffentlicht":
                k.bestaetigt_von, k.veroeffentlicht_am = user.id, jetzt
            else:
                k.abgeschlossen_von, k.abgeschlossen_am = user.id, jetzt
            db.flush()
            nachher = R.werte_des_fahrers(db, t, e, k.user_id, frisch=True)
            if ziel == "veroeffentlicht":
                k.wirkung_json = json.dumps({"vorher": vorher, "nachher": nachher})
            R.neu_festschreiben(db, t, e)
            db.commit()
            R.benachrichtigen(db, k, e, t)
        else:
            k.status = ziel
            if ziel == "abgelehnt":
                k.abgeschlossen_von, k.abgeschlossen_am = user.id, jetzt
    db.commit()
    return R.korrektur_out(db, k, intern=True)


@router.post("/{slug}/events/{event_id}/referee/{kid}/kommentare")
def referee_kommentar(slug: str, event_id: int, kid: int, body: KommentarIn, user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)) -> dict:
    from .. import referee as R
    _t, e = _referee_event(db, slug, event_id, user)
    k = _korrektur(db, e, kid)
    db.add(models.EventKorrekturKommentar(korrektur_id=k.id, user_id=user.id, text=body.text.strip()))
    db.commit()
    return R.korrektur_out(db, k, intern=True)


# ------------------------------------------------------------------------------ Events mehrerer Teams (16.11.2026) ----
# Jan: Einladen + annehmen; Referees nur das ausrichtende Team; sichtbar nur fuer die beteiligten Teams; wer in mehreren
# beteiligten Teams ist, zaehlt wie bei globalen Events fuer eines (Wahl auf der Eventseite, sonst primaeres).

class TeamEinladenIn(BaseModel):
    team: str = Field(min_length=1, max_length=80)     # Adresse (slug) des einzuladenden Teams


class EinladungAntwortIn(BaseModel):
    annehmen: bool


@router.post("/{slug}/events/{event_id}/teams")
def event_team_einladen(slug: str, event_id: int, body: TeamEinladenIn, user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    if T.ist_global(e):
        raise HTTPException(status.HTTP_409_CONFLICT, "global")
    # Freigegebene Teams nur unter ihrer freigegebenen Adresse (R2-T7): sonst verriet 404/200 eine noch nicht freigegebene
    # neue Adresse. Nie freigegebene Teams haben nur die eine.
    _s = body.team.strip().lower()
    ziel = db.query(models.Team).filter(or_(and_(models.Team.frei_am.isnot(None), models.Team.frei_slug == _s),
                                            and_(models.Team.frei_am.is_(None), models.Team.slug == _s)),
                                        models.Team.geloescht_am.is_(None)).first()
    if ziel is None or ziel.id == t.id:
        raise _404()
    TT = models.TeamEventTeam
    x = db.query(TT).filter(TT.event_id == e.id, TT.team_id == ziel.id).first()
    if x is None:
        db.add(TT(event_id=e.id, team_id=ziel.id, status="eingeladen", eingeladen_von=user.id))
    elif x.status == "abgelehnt":                      # erneut einladen
        x.status, x.eingeladen_von, x.eingeladen_am, x.beantwortet_von, x.beantwortet_am = "eingeladen", user.id, T._jetzt(), None, None
    db.commit()
    return {"teams_beteiligt": T.event_teams_out(db, e)}


@router.delete("/{slug}/events/{event_id}/teams/{team_slug}")
def event_team_entfernen(slug: str, event_id: int, team_slug: str, user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    TT, Tm = models.TeamEventTeam, models.Team
    x = (db.query(TT).join(Tm, Tm.id == TT.team_id)
         .filter(TT.event_id == e.id, or_(Tm.slug == team_slug, Tm.frei_slug == team_slug)).first())
    if x is None:
        raise _404()
    if T._aware(e.ende) <= T._jetzt():
        T.events_teilnehmer_sichern(db, t.id)          # nach dem Ende: Stand vor dem Entfernen festhalten
    db.delete(x)
    db.commit()
    return {"teams_beteiligt": T.event_teams_out(db, e)}


@router.get("/{slug}/event-einladungen")
def event_einladungen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Offene und beantwortete Einladungen dieses Teams zu Events anderer Teams (Leitung/Moderation)."""
    t, _m = _verwalter(db, slug, user)
    TT, E, Tm = models.TeamEventTeam, models.TeamEvent, models.Team
    out = []
    for x, e, h in (db.query(TT, E, Tm).join(E, E.id == TT.event_id).join(Tm, Tm.id == E.team_id)
                    .filter(TT.team_id == t.id, E.geloescht_am.is_(None), E.eingefroren_am.is_(None))
                    .order_by(E.start).all()):
        a = T.auftritt(h, h.frei_am is None)
        out.append({"event_id": e.id, "titel": e.titel, "start": T._aware(e.start).isoformat(), "ende": T._aware(e.ende).isoformat(),
                    "status": x.status, "team": {"slug": h.slug, "name": a["name"], "logo_url": a["logo_url"], "farbe": a["farbe"]},
                    "teams_beteiligt": T.event_teams_out(db, e)})
    return out


@router.post("/{slug}/event-einladungen/{event_id}")
def event_einladung_antworten(slug: str, event_id: int, body: EinladungAntwortIn, user: models.User = Depends(current_user),
                              db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    TT = models.TeamEventTeam
    x = db.query(TT).filter(TT.event_id == event_id, TT.team_id == t.id).first()
    e = db.get(models.TeamEvent, event_id)
    if x is None or e is None or e.geloescht_am is not None:
        raise _404()
    _nicht_eingefroren(e)
    if T._aware(e.ende) <= T._jetzt():
        raise HTTPException(status.HTTP_409_CONFLICT, "event_vorbei")   # nach dem Ende aendert sich die Besetzung nicht mehr
    x.status = "angenommen" if body.annehmen else "abgelehnt"
    x.beantwortet_von, x.beantwortet_am = user.id, T._jetzt()
    db.commit()
    return {"status": x.status}


# --- Als globales Event vorschlagen (Jan, 16.11.2026) ---------------------------------------------------------------
# Leitung/Moderation eines freigegebenen Teams schlaegt ein eigenes Event vor (mind. 3 Tage vor dem Start); der Admin
# nimmt an (Event wird global und bleibt beim Team: „promoted by"; Titel/Zeitraum/Wertung danach nur noch Admin) oder
# lehnt mit Begruendung ab. Keine Push — die Entscheidung zaehlt beim Team-Marker, bis die Leitung das Event oeffnet.

@router.post("/{slug}/events/{event_id}/vorschlag")
def event_vorschlagen(slug: str, event_id: int, user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    if T.ist_global(e) or t.id == T.offizielles_team_id(db):
        raise HTTPException(status.HTTP_409_CONFLICT, "global")
    if t.frei_am is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "team_nicht_frei")
    if e.vorschlag_status == "vorgeschlagen":
        raise HTTPException(status.HTTP_409_CONFLICT, "schon_vorgeschlagen")
    if T._aware(e.start) < T._jetzt() + T.VORSCHLAG_VORLAUF:
        raise HTTPException(status.HTTP_409_CONFLICT, "vorschlag_vorlauf")
    e.vorschlag_status, e.vorschlag_am, e.vorschlag_von = "vorgeschlagen", T._jetzt(), user.id
    e.vorschlag_entschieden_am = e.vorschlag_entschieden_von = e.vorschlag_notiz = None
    e.vorschlag_gesehen = None
    db.commit()
    return {"vorschlag": T.vorschlag_out(e)}


@router.delete("/{slug}/events/{event_id}/vorschlag")
def event_vorschlag_zurueckziehen(slug: str, event_id: int, user: models.User = Depends(current_user),
                                  db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    e = _event(db, t, event_id)
    if e.vorschlag_status != "vorgeschlagen":
        raise HTTPException(status.HTTP_409_CONFLICT, "kein_vorschlag")
    e.vorschlag_status = e.vorschlag_am = e.vorschlag_von = None
    db.commit()
    return {"vorschlag": None}


class FokusIn(BaseModel):
    fokus: str = Field(pattern=r"^\d{1,3},\d{1,3}$")


@router.post("/{slug}/events/{event_id}/banner")
async def event_banner(slug: str, event_id: int, file: UploadFile = File(...), user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)) -> dict:
    """Eventbild, gleiche Regeln wie das Teambild (01.11.2026). Leitung und Moderatoren."""
    from ..media import MAX_UPLOAD_BYTES, ImageError, delete_media, save_image
    t, _m = _event_verwalter(db, slug, event_id, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        url = save_image(raw, subdir="teams", max_dim=1600, min_breite=800, min_verhaeltnis=1.5)
    except ImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    alt, e.banner_url, e.banner_fokus = e.banner_url, url, "50,50"
    db.commit()
    if alt:
        delete_media(alt)
    return {"banner_url": url, "banner_fokus": e.banner_fokus}


@router.put("/{slug}/events/{event_id}/banner")
def event_banner_fokus(slug: str, event_id: int, body: FokusIn, user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)) -> dict:
    t, _m = _event_verwalter(db, slug, event_id, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    x, y = (min(100, int(v)) for v in body.fokus.split(","))
    e.banner_fokus = f"{x},{y}"
    db.commit()
    return {"banner_fokus": e.banner_fokus}


@router.delete("/{slug}/events/{event_id}/banner")
def event_banner_entfernen(slug: str, event_id: int, user: models.User = Depends(current_user),
                           db: Session = Depends(get_db)) -> dict:
    from ..media import delete_media
    t, _m = _event_verwalter(db, slug, event_id, user)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    alt, e.banner_url = e.banner_url, None
    db.commit()
    if alt:
        delete_media(alt)
    return {"banner_url": None}


def _nicht_eingefroren(e: models.TeamEvent) -> None:
    """Eingefrorene Events stehen fest, auch das Eventbild (Jan, 08.11.2026: „der snapshot muss alles snapshotten")."""
    if e.eingefroren_am is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "event_eingefroren")


@router.put("/{slug}/events/{event_id}")
@zeitverbergen.antwort   # Antwort enthaelt die Bestenlisten wie event_einzeln (R2-T2)
def event_aendern(slug: str, event_id: int, body: EventIn, sprint: bool = False, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Aenderbar bis zum Einfrieren — danach steht das Ergebnis."""
    t, _m = _event_verwalter(db, slug, event_id, user)   # Events auch fuer Moderatoren (Jan, 01.11.2026)
    e = _event(db, t, event_id)
    if e.eingefroren_am is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "event_eingefroren")
    if T.ist_promoted(e) and not T.global_verwalter(db, user):
        # Angenommener Global-Vorschlag (Jan, 16.11.2026): Titel, Zeitraum, Wertung usw. nur noch pumpfoil.org; das Team
        # pflegt weiter Beschreibung und Bild (Banner ueber die eigenen Endpunkte).
        e.beschreibung, e.teambild_zeigen = (body.beschreibung or "").strip() or None, body.teambild_zeigen
        db.commit()
        return T.event_out(db, t, e, sprint=sprint)
    alt_tafeln = json.loads(e.tafeln_json or "[]")
    try:  # Federation: Regeln federationsweiter Events nach Beginn/erster Teilnahme fest
        from ..federation.fedweit import sperre_vorher, sperre_pruefen
        _fed_vorher = sperre_vorher(db, e)
    except ImportError:
        _fed_vorher, sperre_pruefen = None, None
    e.tafeln_json, e.spots_json = _event_pruefen(db, body)
    if not sprint:
        # Ein Client ohne `?sprint=1` (alte App) bekommt die Sprint-Bestenlisten nie zu sehen und schickte sie beim
        # Speichern deshalb nicht mit — sie blieben sonst stillschweigend auf der Strecke. Also behalten.
        bleiben = [x for x in alt_tafeln if x.get("kennzahl") in T.SPRINT]
        if bleiben:
            e.tafeln_json = json.dumps([x for x in json.loads(e.tafeln_json) if x.get("kennzahl") not in T.SPRINT]
                                       + bleiben)
    _global_pruefen(db, t, body, e)
    e.global_event, e.team_wertung_n = body.global_event, body.team_wertung_n
    e.titel, e.beschreibung = body.titel.strip(), (body.beschreibung or "").strip() or None
    e.start, e.ende, e.zeitzone, e.vorlage = body.start, body.ende, body.zeitzone, body.vorlage
    e.ohne_dateien, e.teambild_zeigen = body.ohne_dateien, body.teambild_zeigen
    e.summen_json = _event_summen(body)
    e.summen_sportart, e.summen_accel_only = body.summen_sportart, body.summen_accel_only
    neu_k = _kunst_json(body)
    if neu_k and e.kunst_json:
        # Testmodus und von Hand gesetzte Phasen (nur Admins, /api/kunst/<id>/test) beim Bearbeiten behalten.
        alt_k = json.loads(e.kunst_json or "{}") or {}
        neu_k = json.dumps({**json.loads(neu_k), **{x: alt_k[x] for x in ("test", "phasen") if x in alt_k}})
    e.kunst_json = neu_k
    # Wieder laufend (Ende in die Zukunft verlegt): die beim frueheren Ende festgehaltenen Teilnehmer gelten nicht mehr,
    # es zaehlen wieder die aktuellen Mitglieder. Sonst fehlte jeder, der nach dem ALTEN Ende beigetreten ist (Jan,
    # 02.11.2026: Foil Scoot im Event leer, in der Team-Ansicht nicht — das Ende war verlaengert worden).
    if T._aware(e.ende) > T._jetzt():
        e.teilnehmer_json = None
    if sperre_pruefen is not None:
        sperre_pruefen(db, e, _fed_vorher)
    db.commit()
    return T.event_out(db, t, e, sprint=sprint)


@router.delete("/{slug}/events/{event_id}")
def event_loeschen(slug: str, event_id: int, user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)) -> dict:
    """Weich loeschen: ausgeblendet, aber noch in der DB (spaeter Papierkorb). Abzeichen daraus verschwinden.
    Eingefrorene Events nicht (Jan, 09.11.2026: „das ist mir zu gefaehrlich, lieber nur hier ueber direktes schreiben in
    die db") — der Endstand und die Abzeichen daraus bleiben; wer es wirklich will, fragt den Admin."""
    t, _m = _event_verwalter(db, slug, event_id, user)   # Events auch fuer Moderatoren (Jan, 01.11.2026)
    e = _event(db, t, event_id)
    _nicht_eingefroren(e)
    if T.ist_promoted(e) and not T.global_verwalter(db, user):
        raise HTTPException(status.HTTP_409_CONFLICT, "promoted")    # global angenommen: nur pumpfoil.org loescht
    e.geloescht_am, e.geloescht_von = T._jetzt(), user.id
    db.commit()
    return {"ok": True}


@router.get("/{slug}/mitglieder")
def mitglieder(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t, m = _team_fuer(db, slug, user)
    darf = T.aktiv(m) or (T.oeffentlich_sichtbar(t) and t.mitglieder_sichtbar == "angemeldete")
    if not darf:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nur_mitglieder")
    M, U = models.TeamMitglied, models.User
    rang = {"leiter": 0, "moderator": 1, "mitglied": 2}
    aktive, anfragen = [], []
    for mm, u in (db.query(M, U).join(U, U.id == M.user_id)
                  .filter(M.team_id == t.id, U.blocked.isnot(True)).order_by(M.seit.asc()).all()):
        z = {"user_id": u.id, "name": u.display_name or f"User #{u.id}", "avatar_url": u.avatar_url,
             "rolle": mm.rolle, "seit": mm.seit.isoformat() if mm.seit else None}
        if mm.status == "aktiv":
            aktive.append(z)
        elif T.darf_verwalten(m):
            anfragen.append({**z, "profil": T.anfrage_profil(db, u.id)})
    aktive.sort(key=lambda z: rang.get(z["rolle"], 9))
    return {"mitglieder": aktive, "anfragen": anfragen}


@router.post("/{slug}/mitglieder/{uid}/annehmen")
def annehmen(slug: str, uid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t, _m = _verwalter(db, slug, user)
    z = T.mitglied(db, t.id, uid)
    if z is None:
        raise _404()
    if z.status == "angefragt":
        T.events_teilnehmer_sichern(db, t.id)
        T.primaer_festhalten(db, [uid])   # bisheriges Team bleibt das primaere (11.11.2026)
        z.status, z.seit = "aktiv", T._jetzt()
        db.commit()
    return {"ok": True}


@router.delete("/{slug}/mitglieder/{uid}")
def entfernen(slug: str, uid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Anfrage ablehnen oder Mitglied entfernen. Moderatoren duerfen nur einfache Mitglieder/Anfragen."""
    t, m = _verwalter(db, slug, user)
    z = T.mitglied(db, t.id, uid)
    if z is None:
        raise _404()
    if z.rolle == "leiter" or (z.rolle == "moderator" and m.rolle != "leiter"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "nicht_erlaubt")
    T.events_teilnehmer_sichern(db, t.id)
    db.delete(z)
    db.flush()
    T.primaer_festhalten(db, [uid])   # s. austreten (11.11.2026)
    T.chat_raus(db, t.id, uid)
    db.commit()
    return {"ok": True}


class RolleIn(BaseModel):
    rolle: str


@router.put("/{slug}/mitglieder/{uid}/rolle")
def rolle_setzen(slug: str, uid: int, body: RolleIn, user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    """Leiter: Moderator ernennen/zuruecknehmen, oder die Leitung uebergeben (`rolle = "leiter"`)."""
    t = _leiter(db, slug, user)
    z = T.mitglied(db, t.id, uid)
    if not T.aktiv(z) or uid == user.id or body.rolle not in T.ROLLEN:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "rolle")
    if body.rolle == "leiter":
        T.mitglied(db, t.id, user.id).rolle = "moderator"
    z.rolle = body.rolle
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- Einstellungen ----

class EinstellungenIn(BaseModel):
    name: str | None = Field(default=None, max_length=T.NAME_MAX)
    slug: str | None = Field(default=None, max_length=T.SLUG_MAX)
    beschreibung: str | None = Field(default=None, max_length=T.BESCHREIBUNG_MAX)
    farbe: str | None = None
    anmeldungen_zulassen: bool | None = None
    automatisch_akzeptieren: bool | None = None
    oeffentlich: bool | None = None
    mitglieder_sichtbar: str | None = None
    banner_fokus: str | None = Field(default=None, pattern=r"^\d{1,3},\d{1,3}$")
    land: str | None = Field(default=None, max_length=10)     # "" = keine Angabe


@router.put("/{slug}")
def einstellen(slug: str, body: EinstellungenIn, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    t = _leiter(db, slug, user)
    T.events_zuordnung_sichern(db)   # Sichtbarkeit/Land aendern die Team-Wertung globaler Events
    if body.oeffentlich is not None and bool(body.oeffentlich) != bool(t.oeffentlich):
        T.primaer_festhalten(db, T.mitglieder_ids(db, t.id))   # ein neu zaehlendes Team uebernimmt nicht still
    if body.name is not None:
        t.name = _name_pruefen(db, body.name, t.id)
    if body.slug is not None and body.slug != t.slug:
        neu = _slug_pruefen(db, body.slug, t.id, admin=bool(user.is_admin))
        # Die alte Adresse bleibt gesperrt und leitet weiter — ausser sie ist die freigegebene, die
        # gilt aussen ohnehin weiter (`finde`) und wird erst bei der naechsten Freigabe gemerkt.
        if t.slug != t.frei_slug:
            T.slug_merken(db, t.slug, t.id)
        t.slug = neu
    if body.beschreibung is not None:
        t.beschreibung = body.beschreibung.strip() or None
    if body.farbe is not None:
        if body.farbe not in T.FARBEN:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "farbe")
        t.farbe = body.farbe
    for f in ("anmeldungen_zulassen", "automatisch_akzeptieren", "oeffentlich"):
        v = getattr(body, f)
        if v is not None:
            setattr(t, f, v)
    if body.banner_fokus is not None:
        x, y = (min(100, int(v)) for v in body.banner_fokus.split(","))
        t.banner_fokus = f"{x},{y}"
    if body.land is not None:
        try:
            t.land = T.land_pruefen(body.land)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "land") from None
    if body.mitglieder_sichtbar is not None:
        if body.mitglieder_sichtbar not in ("mitglieder", "angemeldete"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "mitglieder_sichtbar")
        t.mitglieder_sichtbar = body.mitglieder_sichtbar
    T.nach_aenderung(t)
    db.commit()
    return _team_out(db, t, T.mitglied(db, t.id, user.id))


@router.post("/{slug}/logo")
async def logo(slug: str, file: UploadFile = File(...), user: models.User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    from ..media import MAX_UPLOAD_BYTES, ImageError, delete_media, save_image
    t = _leiter(db, slug, user)
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        url = save_image(raw, subdir="teams", max_dim=512, square=True, transparenz=True)
    except ImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    alt = t.logo_url
    t.logo_url = url
    T.nach_aenderung(t)
    db.commit()
    if alt and alt != t.frei_logo_url:
        delete_media(alt)       # das freigegebene Logo bleibt, bis eine neue Fassung freigegeben ist
    return {"logo_url": url}


@router.post("/{slug}/banner")
async def banner(slug: str, file: UploadFile = File(...), user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    """Teambild ueber dem Kopf (01.11.2026): nie zugeschnitten, hoechstens 1600 px breit; mindestens 800 px breit und
    1,5-mal so breit wie hoch. Welcher Ausschnitt sichtbar bleibt, sagt `banner_fokus` (Einstellungen)."""
    from ..media import MAX_UPLOAD_BYTES, ImageError, delete_media, save_image
    t = _leiter(db, slug, user)
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        url = save_image(raw, subdir="teams", max_dim=1600, min_breite=800, min_verhaeltnis=1.5)
    except ImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    alt = t.banner_url
    t.banner_url, t.banner_fokus = url, "50,50"
    T.nach_aenderung(t)
    db.commit()
    if alt and alt != t.frei_banner_url:
        delete_media(alt)       # das freigegebene Bild bleibt, bis eine neue Fassung freigegeben ist
    return {"banner_url": url, "banner_fokus": t.banner_fokus}


@router.delete("/{slug}/banner")
def banner_entfernen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Teambild weg — innen UND aussen sofort: Entfernen braucht keine Freigabe, und wer ein Bild zurueckzieht,
    soll nicht warten muessen, bis es auch oeffentlich verschwindet."""
    from ..media import delete_media
    t = _leiter(db, slug, user)
    weg = [u for u in {t.banner_url, t.frei_banner_url} if u]
    t.banner_url = t.frei_banner_url = None
    T.nach_aenderung(t)
    db.commit()
    for u in weg:
        delete_media(u)
    return {"banner_url": None}


@router.post("/{slug}/freigabe")
def freigabe_beantragen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t = _leiter(db, slug, user)
    if t.freigabe != "frei" or T.auftritt_geaendert(t):
        wartend = int(db.query(func.count(models.Team.id))
                      .join(models.TeamMitglied, models.TeamMitglied.team_id == models.Team.id)
                      .filter(models.TeamMitglied.user_id == user.id, models.TeamMitglied.rolle == "leiter",
                              models.Team.freigabe == "wartet", models.Team.id != t.id,
                              models.Team.geloescht_am.is_(None)).scalar() or 0)
        if wartend >= T.MAX_WARTEND_JE_PERSON:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "zu_viele_wartend")
        t.freigabe, t.freigabe_notiz = "wartet", None
        db.commit()
    return {"freigabe": t.freigabe}


class TafelIn(BaseModel):
    kennzahl: str
    sportart: str = "pumpfoil"
    accel_only: bool = False
    nur_brett: bool = False
    foil_band: str = Field(default="all", max_length=30)
    nur_teamspots: bool = False


@router.put("/{slug}/tafeln")
def tafeln_setzen(slug: str, body: list[TafelIn], sprint: bool = False, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Fliegende Sprints auch als Team-Bestenliste (Jan, 17.11.2026, Nutzerwunsch) — nur bei Pumpfoil/Foil Scoot und nur
    von Clients mit `?sprint=1`. Ein alter Client kennt sie nicht und schickt die Liste ohne sie: dann bleiben die
    vorhandenen Sprint-Bestenlisten am Ende stehen (wie bei den Events, s. event_aendern)."""
    t = _leiter(db, slug, user)
    sporte = _sportarten()
    erlaubt = T.KENNZAHLEN + (T.SPRINT if sprint else ())
    for x in body:
        if x.kennzahl not in erlaubt or x.sportart not in sporte:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "tafel")
    bleiben = [] if sprint else [TafelIn(kennzahl=tf.kennzahl, sportart=tf.sportart, accel_only=tf.accel_only,
                                         nur_brett=tf.nur_brett, foil_band=tf.foil_band, nur_teamspots=tf.nur_teamspots)
                                 for tf in T.tafeln(db, t.id) if tf.kennzahl in T.SPRINT]
    body = list(body) + bleiben
    if len(body) > T.MAX_TAFELN:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "zu_viele_tafeln")
    db.query(models.TeamTafel).filter_by(team_id=t.id).delete()
    for i, x in enumerate(body):
        db.add(models.TeamTafel(team_id=t.id, reihenfolge=i, **x.model_dump()))
    db.commit()
    return {"tafeln": [T.tafel_out(tf) for tf in T.tafeln(db, t.id, sprint=sprint)]}


@router.put("/{slug}/spots")
def spots_setzen(slug: str, body: list[int], user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    t = _leiter(db, slug, user)
    ids = list(dict.fromkeys(body))[:T.MAX_TEAMSPOTS]
    gueltig = {i for (i,) in db.query(models.Spot.id).filter(models.Spot.id.in_(ids),
                                                             models.Spot.merged_into.is_(None)).all()} if ids else set()
    db.query(models.TeamSpot).filter_by(team_id=t.id).delete()
    for i in ids:
        if i in gueltig:
            db.add(models.TeamSpot(team_id=t.id, spot_id=i))
    db.commit()
    return {"spots": [i for i in ids if i in gueltig]}


@router.get("/{slug}/einladungen")
def einladungen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Beide Links (Leiter und Moderatoren — sie duerfen ohnehin Mitglieder aufnehmen)."""
    t, _m = _verwalter(db, slug, user)
    out = {a: T.einladung(db, t.id, a).token for a in T.EINLADUNGS_ARTEN}
    db.commit()
    return out


@router.post("/{slug}/einladungen/{art}/neu")
def einladung_neu(slug: str, art: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t = _leiter(db, slug, user)
    if art not in T.EINLADUNGS_ARTEN:
        raise _404()
    token = T.einladung(db, t.id, art, neu=True).token
    db.commit()
    return {art: token}


class LoeschenIn(BaseModel):
    name: str


@router.post("/{slug}/loeschen")
def loeschen(slug: str, body: LoeschenIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Nur der Leiter, und nur mit dem eingetippten Teamnamen (Jan: „sicher, nicht aus Versehen"). Seit 01.11.2026
    nur weich (`T.team_weich_loeschen`): ueberall weg, aber noch in der DB fuer einen spaeteren Papierkorb."""
    t = _leiter(db, slug, user)
    if " ".join(body.name.split()).lower() != t.name.lower():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "name_falsch")
    T.events_zuordnung_sichern(db)
    betroffen = T.mitglieder_ids(db, t.id)
    T.team_weich_loeschen(t, user.id)
    db.flush()
    T.primaer_festhalten(db, betroffen)   # war es deren primaeres: das groesste der verbleibenden, fest (11.11.2026)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------------------- Oeffentlich ----

@public_router.get("/{slug}")
def oeffentlich(slug: str, response: Response, period: str = "30d", mix: bool = False, sprint: bool = False, db: Session = Depends(get_db),
                _rl: None = Depends(rate_limit(120, 900, "team-oeffentlich"))) -> dict:
    """Ohne Login: nur oeffentliche, freigegebene Teams; Bestenlisten in Gast-Form. Nicht fuer Suchmaschinen."""
    from .community import PERIODS
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    t, _um = T.finde(db, slug)
    if t is None or not T.bestenlisten_oeffentlich(t):
        raise _404()
    period = period if period in PERIODS else "30d"
    ids = T.mitglieder_ids(db, t.id)
    return {**_kurz(t, False, db), "mitglieder_anzahl": len(ids), "period": period,
            "tafeln": [{**T.tafel_out(tf), "zeilen": T.fuer_gast(T.tafel_berechnen(db, t, tf, period, ids))}
                       for tf in T.tafeln(db, t.id, sprint=sprint)],
            # Events sind Bestenlisten mit Zeitfenster -> in derselben Gastform (ohne Spots).
            "events": [T.event_out(db, t, e, gast=True, mix=mix, sprint=sprint) for e in T.events_liste(db, t.id, beendete=10, gast=True)]}


@public_router.get("/{slug}/events/{event_id}")
def oeffentliches_event(slug: str, event_id: int, response: Response, mix: bool = False, sprint: bool = False, db: Session = Depends(get_db),
                        _rl: None = Depends(rate_limit(120, 900, "team-oeffentlich"))) -> dict:
    """Ein Event ohne Login (Teilen-Link, 01.11.2026): nur bei oeffentlichem, freigegebenem Team, in Gastform."""
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    t, _um = T.finde(db, slug)
    if t is None or t.geloescht_am is not None:
        raise _404()
    e = _event(db, t, event_id)
    # Globale Events auch aus einem nicht oeffentlichen offiziellen Team (06.11.2026); sonst wie bisher. Events mehrerer
    # Teams nie ohne Login (nur Beteiligte, 16.11.2026).
    if T.ist_mehrteam(db, e) or not (T.bestenlisten_oeffentlich(t) or (T.ist_global(e) and T.oeffentlich_sichtbar(t))):
        raise _404()
    if T.event_einfrieren(db, e):
        db.commit()
    # anmeldungen_zulassen: fuer den Knopf „Anmelden und beitreten" auf der Event-Seite (01.11.2026).
    return {"team": {**_kurz(t, False, db), "bestenlisten_oeffentlich": True,
                     "anmeldungen_zulassen": bool(t.anmeldungen_zulassen)},
            "event": T.event_out(db, t, e, gast=True, mix=mix, sprint=sprint)}


# ---------------------------------------------------------------------------------- Admin ----

@admin_router.get("")
def admin_liste(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Warteschlange: wartende Teams mit alter (freigegebener) und neuer Fassung."""
    out = []
    for t in (db.query(models.Team).filter(models.Team.freigabe == "wartet", models.Team.geloescht_am.is_(None))
              .order_by(models.Team.id).all()):
        leiter = (db.query(models.User).join(models.TeamMitglied, models.TeamMitglied.user_id == models.User.id)
                  .filter(models.TeamMitglied.team_id == t.id, models.TeamMitglied.rolle == "leiter").first())
        out.append({"id": t.id, "neu": T.auftritt(t, True), "alt": T.auftritt(t, False) if t.frei_am else None,
                    "oeffentlich": bool(t.oeffentlich),
                    "leiter": {"user_id": leiter.id, "name": leiter.display_name} if leiter else None})
    return out


class FreigabeIn(BaseModel):
    ok: bool
    notiz: str | None = Field(default=None, max_length=1000)


@admin_router.post("/{team_id}")
def admin_entscheiden(team_id: int, body: FreigabeIn, _a: models.User = Depends(current_admin),
                      db: Session = Depends(get_db)) -> dict:
    from ..media import delete_media
    t = db.get(models.Team, team_id)
    if t is None or t.geloescht_am is not None:
        raise _404()
    weg: list[str] = []
    T.events_zuordnung_sichern(db)   # Freigabe aendert Auftritt und Team-Wertung globaler Events
    T.primaer_festhalten(db, T.mitglieder_ids(db, t.id))   # ein neu zaehlendes Team uebernimmt nicht still (11.11.2026)
    if body.ok:
        weg = T.freigeben(db, t)
    else:
        t.freigabe, t.freigabe_notiz = "abgelehnt", (body.notiz or "").strip() or None
    db.commit()
    for u in weg:
        delete_media(u)
    return {"freigabe": t.freigabe}


@admin_router.get("/event-vorschlaege")
def admin_event_vorschlaege(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Vorgeschlagene globale Events (16.11.2026), aeltester Vorschlag zuerst."""
    E, Tm = models.TeamEvent, models.Team
    out = []
    for e, t in (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
                 .filter(E.vorschlag_status == "vorgeschlagen", E.geloescht_am.is_(None), Tm.geloescht_am.is_(None))
                 .order_by(E.vorschlag_am).all()):
        von = db.get(models.User, e.vorschlag_von) if e.vorschlag_von else None
        out.append({**_event_kurz(db, e, t, False, T._jetzt()), "team": {**T.promoted_by(t), "id": t.id},
                    "vorschlag": T.vorschlag_out(e), "von": {"user_id": von.id, "name": von.display_name} if von else None,
                    "kennzahlen": [tf.kennzahl for tf in T.event_tafeln(e)], "summen": T.event_summen_auswahl(e)})
    return out


class VorschlagEntscheidungIn(BaseModel):
    annehmen: bool
    notiz: str | None = Field(default=None, max_length=1000)
    team_wertung_n: int | None = Field(default=None, ge=0, le=50)
    fed_weit: bool = True       # Federation (27.11.2026): angenommen = gleich federationsweit


@admin_router.post("/event-vorschlaege/{event_id}")
def admin_event_vorschlag_entscheiden(event_id: int, body: VorschlagEntscheidungIn, a: models.User = Depends(current_admin),
                                      db: Session = Depends(get_db)) -> dict:
    e = db.get(models.TeamEvent, event_id)
    if e is None or e.geloescht_am is not None or e.vorschlag_status != "vorgeschlagen":
        raise _404()
    _nicht_eingefroren(e)
    if body.annehmen:
        try:  # Federation (02.12.2026): annehmen = globales Event -> Recht „Federation-Events verwalten"
            from ..federation.eventrecht import pruefen as _recht
            _recht(db, a)
        except ImportError:
            pass
        e.global_event = True
        if body.team_wertung_n is not None:
            e.team_wertung_n = body.team_wertung_n
        e.vorschlag_status, e.vorschlag_notiz = "angenommen", (body.notiz or "").strip() or None
        from ..federation.fedweit import standard_fed_weit
        db.flush()
        standard_fed_weit(db, e, a.id, body.fed_weit)
    else:
        e.vorschlag_status, e.vorschlag_notiz = "abgelehnt", (body.notiz or "").strip() or None
    e.vorschlag_entschieden_am, e.vorschlag_entschieden_von, e.vorschlag_gesehen = T._jetzt(), a.id, False
    T._cache.clear()
    db.commit()
    return {"vorschlag": T.vorschlag_out(e), "global": T.ist_global(e)}


# --- Kalender-Abo fuer globale Events (Jan, 09.11.2026) -------------------------------------------------------------
# „bei den global events haette ich gerne noch einen ical-link … public, oeffentlich, fuer alle der gleiche" / „also ein
# link fuer alle events". EIN Feed (iCalendar, RFC 5545) fuer alle, ohne Login — Kalender wie Google holen ihn von ihren
# eigenen Servern. Inhalt NUR, was die oeffentliche Eventseite ohnehin zeigt: Titel, Zeitraum, Beschreibung, Link. Keine
# Namen, keine Ergebnisse. Globale Events der letzten 90 Tage und alle kommenden.
ICS_RUECKBLICK = timedelta(days=90)
# Eigener Router: unter /api/public/teams/ wuerde „global-events.ics" als Team-Slug gelesen.
ics_router = APIRouter(prefix="/api/public/events", tags=["teams"])


def _ics_text(s: str) -> str:
    # Einzelnes CR und andere Steuerzeichen raus (R2-T6): ein CR allein beendet in manchen Kalendern die Zeile, und der
    # Rest der Beschreibung wuerde als eigene Eigenschaft gelesen.
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32 and ord(ch) != 127)
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _ics_falten(zeile: str) -> list[str]:
    """Zeilen hoechstens 75 Oktette, Fortsetzung mit einem Leerzeichen (RFC 5545 3.1), UTF-8 nicht zerschneiden."""
    out, rest = [], zeile
    grenze = 75
    while len(rest.encode("utf-8")) > grenze:
        k = grenze
        while len(rest[:k].encode("utf-8")) > grenze:
            k -= 1
        out.append(rest[:k])
        rest = " " + rest[k:]
        grenze = 75
    out.append(rest)
    return out


def _ics_zeit(t: datetime) -> str:
    return T._aware(t).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


@ics_router.get("/global.ics")
def global_events_ics(db: Session = Depends(get_db), _rl: None = Depends(rate_limit(60, 900, "events-ics"))) -> Response:
    from ..config import get_settings
    basis = get_settings().base_url
    jetzt = T._jetzt()
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//pumpfoil.org//Global events//EN", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", "X-WR-CALNAME:pumpfoil.org global events",
              "X-WR-CALDESC:Global pumpfoil events on pumpfoil.org - everyone who rides takes part automatically.",
              "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    # Alle globalen Events, auch vorgeschlagene aus anderen Teams (16.11.2026); Link zum ausrichtenden Team.
    E, Tm = models.TeamEvent, models.Team
    for e, t in (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
                 .filter(E.global_event.is_(True), E.geloescht_am.is_(None), Tm.geloescht_am.is_(None),
                         E.ende > jetzt - ICS_RUECKBLICK).order_by(E.start).all()):
        slug = T.auftritt(t, False)["slug"] or t.slug
        url = f"{basis}/teams/{slug}/events/{e.id}"
        beschreibung = ((e.beschreibung or "").strip() + "\n\n" + url).strip()
        zeilen += ["BEGIN:VEVENT", f"UID:global-event-{e.id}@pumpfoil.org", f"DTSTAMP:{_ics_zeit(jetzt)}",
                   f"DTSTART:{_ics_zeit(e.start)}", f"DTEND:{_ics_zeit(e.ende)}",
                   f"SUMMARY:{_ics_text(e.titel or 'pumpfoil.org event')}", f"DESCRIPTION:{_ics_text(beschreibung)}",
                   f"URL:{url}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    zeilen.append("END:VCALENDAR")
    text = "\r\n".join(z for zeile in zeilen for z in _ics_falten(zeile)) + "\r\n"
    return Response(text, media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=900",
                             "Content-Disposition": 'inline; filename="pumpfoil-global-events.ics"'})
