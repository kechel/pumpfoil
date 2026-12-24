"""Admin-/Moderationsbereich. Nur für Nutzer mit is_admin.

Sessions: Übersicht, Moderationsqueue (gemeldet), freigeben/löschen/wiederherstellen.
Nutzer: auflisten/suchen, sperren, Admin-Rechte, Passwort zurücksetzen, Name ändern, löschen.
Fotos: einzelne Bilder blocken/freigeben/löschen, Profilbild entfernen.
Dashboard-Kennzahlen + Audit-Log aller Admin-Aktionen.
"""
from __future__ import annotations

import secrets
import shutil

from datetime import datetime, timedelta, timezone

import json

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from .. import models, sitzungen, storage
from ..suche import bedingung_oder_alles as _such_alles, wort_bedingung as _such
from ..accounts import NEW_ACCOUNT_AGE_S, is_new_account
from ..db import get_db
from ..naming import geraete_label
from ..media import delete_media, gesperrt_verschieben
from ..security import hash_password
from .deps import current_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _log(db: Session, admin: models.User, action: str, ttype: str, tid: int | None, detail: str | None = None) -> None:
    db.add(models.AdminAudit(admin_id=admin.id, action=action, target_type=ttype, target_id=tid, detail=detail))


# ---------------------------------------------------------------- Sessions ----
def _session_brief(db: Session, s: models.Session, u: models.User | None) -> dict:
    def vc(kind: str) -> int:
        return int(db.query(func.count()).select_from(models.SessionVote)
                   .filter_by(session_id=s.id, kind=kind).scalar() or 0)
    likes = int(db.query(func.count()).select_from(models.SessionLike).filter_by(session_id=s.id).scalar() or 0)
    nphotos = int(db.query(func.count()).select_from(models.SessionPhoto).filter_by(session_id=s.id).scalar() or 0)
    # Wer hat gemeldet (und wann)? Aus den Moderations-Votes (inappropriate/fake).
    reporters = [
        {"name": ru.display_name if ru else None, "kind": v.kind,
         "at": v.created_at.isoformat() if v.created_at else None}
        for v, ru in (db.query(models.SessionVote, models.User)
                      .join(models.User, models.SessionVote.user_id == models.User.id)
                      .filter(models.SessionVote.session_id == s.id)
                      .order_by(models.SessionVote.created_at.desc()).all())
    ]
    return {
        "session_id": s.id,
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "name": u.display_name if u else None,
        "email": u.email if u else None,
        "spot": s.place_name or None,
        "sport": s.sport,
        "is_pumpfoil": bool(s.is_pumpfoil),
        "pumpfoil_override": s.pumpfoil_override,   # False = admin-aussortiert; NULL = automatisch
        "deleted": bool(s.deleted),
        "flagged": bool(s.flagged),
        "mod_ok": bool(s.mod_ok),
        "inappropriate": vc("inappropriate"),
        "fake": vc("fake"),
        "gated_runs": _gated_runs(db, s.id),   # vom Physik-Gate verworfene Läufe (>40 km/h)
        "likes": likes,
        "photos": nphotos,
        "reporters": reporters,
    }


def _gated_runs(db: Session, session_id: int) -> int:
    r = db.query(models.AnalysisResult.metrics_json).filter_by(session_id=session_id).first()
    if not r or not r[0]:
        return 0
    try:
        import json as _json
        return int(_json.loads(r[0]).get("gated_runs") or 0)
    except (ValueError, TypeError):
        return 0


def _sessions_query(db: Session):
    return (db.query(models.Session, models.User)
            .join(models.User, models.Session.user_id == models.User.id)
            .order_by(models.Session.id.desc()))


def _suspect_cond():
    """Sessions, bei denen das Physik-Gate Läufe verworfen hat (metrics_json.gated_runs > 0)."""
    from sqlalchemy import Integer, cast, exists
    from sqlalchemy.dialects.postgresql import JSONB
    gated = func.coalesce(cast(func.jsonb_extract_path_text(
        cast(models.AnalysisResult.metrics_json, JSONB), "gated_runs"), Integer), 0)
    return exists().where(
        (models.AnalysisResult.session_id == models.Session.id) & (gated > 0))


@router.get("/flagged")
def flagged_sessions(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = _sessions_query(db).filter(models.Session.flagged.is_(True), models.Session.deleted.isnot(True)).all()
    return [_session_brief(db, s, u) for s, u in rows]


@router.get("/sessions")
def all_sessions(
    limit: int = 50, offset: int = 0, scope: str = "all", q: str | None = Query(None),
    user_id: int | None = Query(None),
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    """scope: all | flagged (versteckt) | fake (unecht gemeldet) | suspect (Physik-Gate) | deleted.
    q: Name/E-Mail/Spot. user_id: nur Sessions dieses Nutzers."""
    query = _sessions_query(db)
    if user_id is not None:
        query = query.filter(models.Session.user_id == user_id)
    if scope == "flagged":
        query = query.filter(models.Session.flagged.is_(True), models.Session.deleted.isnot(True))
    elif scope == "fake":
        voted = db.query(models.SessionVote.session_id).filter_by(kind="fake").subquery()
        query = query.filter(models.Session.id.in_(voted), models.Session.deleted.isnot(True))
    elif scope == "suspect":
        # Physik-Gate hat Läufe verworfen (>40 km/h) -> Kandidat für Moderation (NICHT auto-versteckt).
        # Nur was NOCH öffentlich als Pumpfoil zählt: bereits Aussortierte (is_pumpfoil=False),
        # Shadow-gebannte (flagged) und Geprüfte (mod_ok) sind erledigt -> raus aus der Liste.
        # Nur PUMPFOIL: das Gate ist die Pumpfoil-Grenze. Andere Sportarten rechnen mit eigenen
        # Grenzen (gps.grenzen_fuer) — wer umsortiert, ist damit von der Liste (Jan, 06.10.2026).
        query = query.filter(_suspect_cond(), models.Session.deleted.isnot(True),
                             or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil"),
                             models.Session.is_pumpfoil.is_(True),
                             models.Session.flagged.isnot(True),
                             models.Session.mod_ok.isnot(True))
    elif scope == "deleted":
        query = query.filter(models.Session.deleted.is_(True))
    else:
        query = query.filter(models.Session.deleted.isnot(True))
    bed = _such(q, [models.User.email, models.User.display_name, models.Session.place_name])
    if bed is not None:
        query = query.filter(bed)
    rows = query.offset(max(offset, 0)).limit(min(max(limit, 1), 200)).all()
    return [_session_brief(db, s, u) for s, u in rows]


def _get_session(db: Session, sid: int) -> models.Session:
    s = db.get(models.Session, sid)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return s


@router.post("/sessions/{session_id}/ok")
def approve(session_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    s = _get_session(db, session_id)
    s.flagged = False
    s.mod_ok = True
    _log(db, admin, "session_ok", "session", session_id)
    db.commit()
    return {"ok": True}


@router.post("/sessions/{session_id}/delete")
def delete(session_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    s = _get_session(db, session_id)
    alter_spot = s.spot_id
    s.deleted = True
    s.share_token = None   # s. delete_session in api/sessions.py
    _log(db, admin, "session_delete", "session", session_id)
    db.commit()
    # Letzte gueltige Session am Spot geloescht -> Spot mit weg (Jan, 26.08.).
    from .sessions import _spot_aufraeumen
    _spot_aufraeumen(db, alter_spot)
    return {"ok": True}


@router.post("/sessions/{session_id}/restore")
def restore(session_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    s = _get_session(db, session_id)
    s.deleted = False
    _log(db, admin, "session_restore", "session", session_id)
    db.commit()
    return {"ok": True}


@router.post("/sessions/{session_id}/sortout")
def sortout(session_id: int, undo: bool = False, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Aussortieren „als hätte der Detektor es aussortiert": is_pumpfoil=False per Override
    (überlebt Reanalysen). KEIN Shadow-Ban — der Besitzer sieht die Session in seinem
    Aussortiert-Tab; sie zählt nicht mehr für Community/Rekorde/Stats. mod_ok=True nimmt sie
    aus der Verdachtsliste. undo=True: Override löschen + neu analysieren (Detektor entscheidet).
    Shadow-Ban (hide/flagged) bleibt die Eskalation für penetrante Wiederholungsfälle."""
    s = _get_session(db, session_id)
    if undo:
        s.pumpfoil_override = None
        s.mod_ok = False
        db.commit()
        from ..analysis import run_analysis
        run_analysis(db, s)   # setzt is_pumpfoil + metrics wieder auf Detektor-Stand
        # Zurueckgeholte Session qualifiziert sich wieder fuer einen Spot (s. reanalysis.py).
        from .sessions import _spot_nachziehen
        _spot_nachziehen(db, s)
        _log(db, admin, "session_sortout_undo", "session", session_id)
        db.commit()
        return {"ok": True, "is_pumpfoil": bool(s.is_pumpfoil)}
    s.pumpfoil_override = False
    s.is_pumpfoil = False
    s.mod_ok = True
    _alter_spot = s.spot_id
    # metrics_json konsistent halten (Stats/Verlauf lesen is_pumpfoil daraus).
    ar = db.query(models.AnalysisResult).filter_by(session_id=session_id).first()
    if ar and ar.metrics_json:
        try:
            m = json.loads(ar.metrics_json)
            m["is_pumpfoil"] = False
            ar.metrics_json = json.dumps(m)
        except ValueError:
            pass
    _log(db, admin, "session_sortout", "session", session_id)
    db.commit()
    # Aussortiert = keine gueltige Session mehr an dem Spot? Dann Spot weg (Jan, 26.08.).
    from .sessions import _spot_aufraeumen
    _spot_aufraeumen(db, _alter_spot)
    return {"ok": True, "is_pumpfoil": False}


@router.post("/sessions/{session_id}/hide")
def hide(session_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Aus der Community verbergen bzw. eine Freigabe rückgängig machen."""
    s = _get_session(db, session_id)
    s.flagged = True
    s.mod_ok = False
    _log(db, admin, "session_hide", "session", session_id)
    db.commit()
    return {"ok": True}


class PerfAusnahmeIn(BaseModel):
    an: bool
    notiz: str = ""


@router.put("/sessions/{session_id}/perf-ausnahme")
def perf_ausnahme(session_id: int, body: PerfAusnahmeIn, admin: models.User = Depends(current_admin),
                  db: Session = Depends(get_db)) -> dict:
    """Zu spaet eingegangene Session trotzdem im Performance-Board zaehlen lassen (app/perf_frist.py). Wirkt nach
    hoechstens 10 Minuten (Cache des Boards)."""
    from .. import perf_frist
    s = _get_session(db, session_id)
    notiz = body.notiz.strip()[:300]
    if body.an and not notiz:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "note required")
    s.perf_ausnahme = True if body.an else None
    s.perf_ausnahme_notiz = notiz if body.an else None
    _log(db, admin, "session_perf_exception" if body.an else "session_perf_exception_undo", "session", session_id, detail=notiz or None)
    db.commit()
    return {"ok": True, "perf_frist": perf_frist.stand(s)}


@router.get("/performance-meldungen")
def performance_meldungen(q: str | None = Query(None), _a: models.User = Depends(current_admin),
                          db: Session = Depends(get_db)) -> dict:
    """Entscheidungshilfe fuer die Sperre im Performance-Board (Jan 24.12.2026, app/perf_sperre.py): je Fahrer die gemeldeten
    Sessions, die er nicht selbst umgestellt hat, im Verhaeltnis zu allen seinen Sessions. Mit `q` Suche nach Anzeigename (auch
    Fahrer ohne Meldung)."""
    from .. import perf_sperre
    ids = None
    if (q or "").strip():
        ids = [i for (i,) in db.query(models.User.id).filter(_such_alles(q.strip(), [models.User.display_name]))
               .order_by(models.User.display_name.asc()).limit(30)]
    return {"saison": perf_sperre.laufende_saison(), "fahrer": perf_sperre.uebersicht(db, ids)}


class PerfSperreIn(BaseModel):
    an: bool
    grund: str = ""


@router.put("/users/{uid}/perf-sperre")
def set_perf_sperre(uid: int, body: PerfSperreIn, admin: models.User = Depends(current_admin),
                    db: Session = Depends(get_db)) -> dict:
    """Fahrer fuer die ganze laufende Saison aus dem Performance-Board nehmen bzw. wieder aufnehmen. Wirkt sofort."""
    from .. import perf_sperre
    if db.get(models.User, uid) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    jahr, grund = perf_sperre.laufende_saison(), body.grund.strip()[:300] or None
    if body.an:
        perf_sperre.setzen(db, uid, jahr, grund, admin.id)
        _log(db, admin, "perf_ban", "user", uid, f"{jahr}: {grund or '-'}"[:255])
    elif perf_sperre.aufheben(db, uid, jahr):
        _log(db, admin, "perf_unban", "user", uid, str(jahr))
    db.commit()
    return {"ok": True, "sperre": perf_sperre.stand(db, uid, jahr)}


@router.post("/sessions/{session_id}/dismiss")
def dismiss_reports(
    session_id: int, kind: str = Query("fake"),
    admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Unbegründete Meldungen einer Art (fake|inappropriate) verwerfen -> Zähler/Prüfliste leeren."""
    if kind not in ("fake", "inappropriate"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind must be fake|inappropriate")
    _get_session(db, session_id)
    db.query(models.SessionVote).filter_by(session_id=session_id, kind=kind).delete()
    _log(db, admin, "reports_dismiss", "session", session_id, detail=kind)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------- Users ----
# Anzeige-Namen der Uhr-Plattformen (DeviceToken.platform).
_PLATFORM_NAME = {"garmin": "Garmin", "wear": "Wear OS", "apple": "Apple Watch", "zepp": "Amazfit"}


def _user_watches(db: Session, uid: int) -> list[dict]:
    """Gepaarte Uhren des Nutzers (aus DeviceToken): Plattform + Modell (Part-Number →
    partmap) + gemeldete App-Version + zuletzt gesehen. Nur nicht-widerrufene."""
    from .devices import _partmap

    pm = _partmap()
    rows = (
        db.query(models.DeviceToken)
        .filter_by(user_id=uid)
        .filter(models.DeviceToken.revoked_at.is_(None))
        .order_by(models.DeviceToken.last_seen_at.desc().nullslast())
        .all()
    )
    out = []
    for d in rows:
        model = None
        if d.part_number:
            m = pm.get(d.part_number)
            model = m["name"] if m else None
        out.append({
            "platform": d.platform,
            # Uhr-Label wie beim Badge kürzen (erster Teil vor "/"; lange partNumber-Gruppen).
            "name": model or ((geraete_label(d.label, d.platform) or "").split("/")[0].strip() or None)
                    or _PLATFORM_NAME.get(d.platform or "", d.platform or "?"),
            "version": d.app_version,
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        })
    return out


def _user_oauth(db: Session, uid: int) -> list[str]:
    """Verknüpfte Login-Identitäten (google|apple|strava|garmin)."""
    rows = db.query(models.OAuthIdentity.provider).filter_by(user_id=uid).distinct().all()
    return sorted({r[0] for r in rows if r[0]})


def _user_links(db: Session, uid: int) -> list[str]:
    """Verknüpfte Import-Konten (Datenquellen), die für diesen Nutzer bestehen."""
    out = []
    for name, Model in (("polar", models.PolarLink), ("coros", models.CorosLink),
                        ("suunto", models.SuuntoLink), ("strava", models.StravaLink)):
        if db.query(Model.id).filter_by(user_id=uid).first():
            out.append(name)
    return out


def _user_brief(db: Session, u: models.User) -> dict:
    nsess = int(db.query(func.count()).select_from(models.Session)
                .filter_by(user_id=u.id).filter(models.Session.deleted.isnot(True)).scalar() or 0)
    return {
        "id": u.id,
        "email": u.email,
        "display_name": u.display_name,
        "avatar_url": u.avatar_url,
        "is_admin": bool(u.is_admin),
        "blocked": bool(u.blocked),
        "hidden": bool(u.hidden),
        "new": is_new_account(u.created_at),
        # Age-Gate (Apple Declared Age Range): social_allowed=False -> Feed/Chat gesperrt.
        "social_allowed": bool(u.social_allowed is not False),
        "age_bracket": u.age_bracket,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
        "sessions": nsess,
        # Welche Uhren + Konten der Nutzer verwendet (nur Admin-Ansicht).
        "watches": _user_watches(db, u.id),
        "oauth": _user_oauth(db, u.id),
        "links": _user_links(db, u.id),
    }


def _filtered_users(
    db: Session, q: str | None, normal: bool, tester: bool, admin: bool, new: bool
):
    """Basis-Query mit Namensfilter + Kategorie-Filter (OR der angehakten Klassen).
    Kategorien: admin=is_admin, tester=hidden, neu=Konto < 24 h, normal=keines davon.
    Alle vier an = alle Nutzer; keiner an = leer."""
    query = db.query(models.User)
    bed = _such(q, [models.User.email, models.User.display_name])
    if bed is not None:
        query = query.filter(bed)
    U = models.User
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=NEW_ACCOUNT_AGE_S)
    c_admin = U.is_admin.is_(True)
    c_tester = U.hidden.is_(True)
    c_new = U.created_at > cutoff
    c_normal = (U.is_admin.isnot(True) & U.hidden.isnot(True)
                & (U.created_at <= cutoff))  # NULL created_at -> nicht "neu" -> ggf. normal über andere Klassen
    conds = []
    if admin:
        conds.append(c_admin)
    if tester:
        conds.append(c_tester)
    if new:
        conds.append(c_new)
    if normal:
        conds.append(c_normal | U.created_at.is_(None))
    if not conds:
        return query.filter(func.coalesce(U.id, 0) < 0)  # nichts angehakt -> leer
    return query.filter(or_(*conds))


def _stat_condition(stat: str):
    """SQL-Bedingung, die GENAU die in der Statistik gezählten Nutzer liefert
    (zum Klick-Filter). None = keine Einschränkung (Gesamt). Unbekannt -> None."""
    U = models.User
    now = datetime.now(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)                  # rollende letzte 7 Tage
    month = now - timedelta(days=30)                # rollende letzte 30 Tage
    week_ago = week
    return {
        "today": U.last_seen_at >= day,
        "week": U.last_seen_at >= week,
        "month": U.last_seen_at >= month,
        "total": None,
        "new_today": U.created_at >= day,
        "new_week": U.created_at >= week,
        "new_month": U.created_at >= month,
        "inactive_week": or_(U.last_seen_at < week_ago,
                             U.last_seen_at.is_(None) & (U.created_at < week_ago)),
    }.get(stat, None)


FED_KLASSEN = ("fed_s2", "fed_s1", "fed_nein", "fed_offen")


def _fed_bedingung(fed: dict[str, bool]):
    """Federation-Zustimmung (07.12.2026, Jan: „checkboxen zum filtern nach consent ja/nein und level"): settings_json
    fed_global (Ja/Nein/nie gefragt) und fed_details_netzweit (Stufe 2). OR der angehakten Klassen; alle an = kein
    Filter (dann wird settings_json gar nicht gelesen), keine an = leer."""
    if all(fed.get(k, True) for k in FED_KLASSEN):
        return None
    from sqlalchemy import cast
    from sqlalchemy.dialects.postgresql import JSONB
    U = models.User
    j = cast(func.nullif(U.settings_json, ""), JSONB)
    fg, fd = j["fed_global"].astext, j["fed_details_netzweit"].astext
    klassen = {
        "fed_s2": (fg == "true") & (fd == "true"),
        "fed_s1": (fg == "true") & or_(fd.is_(None), fd != "true"),
        "fed_nein": fg == "false",
        "fed_offen": or_(fg.is_(None), fg.notin_(["true", "false"])),
    }
    conds = [c for k, c in klassen.items() if fed.get(k, True)]
    return or_(*conds) if conds else (U.id < 0)


def _users_query(db: Session, q: str | None, normal: bool, tester: bool,
                 admin: bool, new: bool, stat: str | None, fed: dict[str, bool] | None = None):
    """Nutzer-Query: bei aktivem Stat-Klick-Filter NUR die Stat-Bedingung (+ Suche),
    damit die Liste exakt der gezählten Statistik entspricht; sonst die Kategorie-Filter."""
    if stat:
        query = db.query(models.User)
        bed = _such(q, [models.User.email, models.User.display_name])
        if bed is not None:
            query = query.filter(bed)
        cond = _stat_condition(stat)
        if cond is not None:
            query = query.filter(cond)
    else:
        query = _filtered_users(db, q, normal, tester, admin, new)
    fb = _fed_bedingung(fed or {})
    return query.filter(fb) if fb is not None else query


@router.get("/users")
def list_users(
    q: str | None = Query(None), limit: int = 50, offset: int = 0,
    normal: bool = Query(True), tester: bool = Query(True),
    admin: bool = Query(True), new: bool = Query(True),
    sort: str = Query("id"),   # id | seen (zuletzt aktiv) | created (neueste) | sessions
    stat: str | None = Query(None),   # Klick-Filter aus der Statistik (today|new_week|inactive_week|…)
    fed_s2: bool = Query(True), fed_s1: bool = Query(True), fed_nein: bool = Query(True), fed_offen: bool = Query(True),
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    query = _users_query(db, q, normal, tester, admin, new, stat,
                         {"fed_s2": fed_s2, "fed_s1": fed_s1, "fed_nein": fed_nein, "fed_offen": fed_offen})
    U = models.User
    if sort == "seen":
        order = U.last_seen_at.desc().nullslast()
    elif sort == "created":
        order = U.created_at.desc().nullslast()
    elif sort == "sessions":
        sub = (select(func.count()).select_from(models.Session)
               .where(models.Session.user_id == U.id, models.Session.deleted.isnot(True))
               .scalar_subquery())
        order = sub.desc()
    else:
        order = U.id.desc()
    rows = query.order_by(order).offset(max(offset, 0)).limit(min(max(limit, 1), 200)).all()
    return [_user_brief(db, u) for u in rows]


@router.get("/users/activity")
def users_activity(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Aktive (zuletzt gesehene) Nutzer je Zeitfenster (UTC-Kalender) + Gesamtzahl.
    Grundlage: User.last_seen_at (gedrosselt, kein Event-Tracking)."""
    now = datetime.now(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = now - timedelta(days=7)                  # rollende letzte 7 Tage
    month = now - timedelta(days=30)                # rollende letzte 30 Tage
    week_ago = week
    U = models.User

    def count(*conds) -> int:
        return int(db.query(func.count()).select_from(U).filter(*conds).scalar() or 0)

    # Inaktiv > 1 Woche: seit >7 Tagen nicht mehr gesehen — oder noch nie aktiv,
    # obwohl das Konto älter als 1 Woche ist (schlummernde Registrierungen).
    inactive_week = count(or_(U.last_seen_at < week_ago,
                              (U.last_seen_at.is_(None)) & (U.created_at < week_ago)))
    return {
        # Aktive (zuletzt gesehen) je Zeitfenster + Gesamtzahl.
        "today": count(U.last_seen_at.isnot(None), U.last_seen_at >= day),
        "week": count(U.last_seen_at.isnot(None), U.last_seen_at >= week),
        "month": count(U.last_seen_at.isnot(None), U.last_seen_at >= month),
        "total": count(),
        # Neue Registrierungen (created_at) je Zeitfenster.
        "new_today": count(U.created_at >= day),
        "new_week": count(U.created_at >= week),
        "new_month": count(U.created_at >= month),
        # Karteileichen: seit >1 Woche kein Login.
        "inactive_week": inactive_week,
    }


@router.get("/users/count")
def count_users(
    q: str | None = Query(None),
    normal: bool = Query(True), tester: bool = Query(True),
    admin: bool = Query(True), new: bool = Query(True),
    stat: str | None = Query(None),
    fed_s2: bool = Query(True), fed_s1: bool = Query(True), fed_nein: bool = Query(True), fed_offen: bool = Query(True),
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Anzahl der nach denselben Filtern gefundenen Nutzer (für die Trefferanzeige)."""
    total = _users_query(db, q, normal, tester, admin, new, stat,
                         {"fed_s2": fed_s2, "fed_s1": fed_s1, "fed_nein": fed_nein, "fed_offen": fed_offen}).count()
    return {"total": total}


@router.get("/users/{user_id}/stats")
def user_stats(user_id: int, _a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Kennzahlen/Rekorde eines Nutzers — wie die Self-Stats, für jeden Nutzer."""
    from .sessions import compute_overall_stats
    u = _get_user(db, user_id)
    return {"user": _user_brief(db, u), "stats": compute_overall_stats(db, user_id)}


def _get_user(db: Session, uid: int) -> models.User:
    u = db.get(models.User, uid)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return u


@router.post("/users/{user_id}/block")
def block_user(user_id: int, blocked: bool = Query(True), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    u = _get_user(db, user_id)
    if u.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sich selbst sperren? Nein.")
    u.blocked = blocked
    _log(db, admin, "user_block" if blocked else "user_unblock", "user", user_id)
    db.commit()
    return {"ok": True, "blocked": u.blocked}


@router.post("/users/{user_id}/hide")
def hide_user(user_id: int, hidden: bool = Query(True), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Testkonto (App-Store-Review): Inhalte für alle anderen ausblenden, Login bleibt aktiv."""
    u = _get_user(db, user_id)
    u.hidden = hidden
    _log(db, admin, "user_hide" if hidden else "user_unhide", "user", user_id)
    db.commit()
    return {"ok": True, "hidden": u.hidden}


@router.post("/users/{user_id}/admin")
def set_admin(user_id: int, is_admin: bool = Query(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    u = _get_user(db, user_id)
    if u.id == admin.id and not is_admin:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Eigene Admin-Rechte nicht entziehen.")
    u.is_admin = is_admin
    _log(db, admin, "user_admin", "user", user_id, detail=str(is_admin))
    db.commit()
    return {"ok": True, "is_admin": u.is_admin}


@router.post("/users/{user_id}/reset-password")
def reset_password(
    user_id: int, body: dict | None = Body(None),
    admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Setzt ein vom Admin gewähltes Passwort ({"password": …} im Body) ODER generiert ein Temp-PW.
    Überschreibt das alte Passwort unwiderruflich. Frueher als Query-Parameter — der landete in
    Zugriffsprotokollen (Security-Review 29.10.2026)."""
    password = (body or {}).get("password") or None
    u = _get_user(db, user_id)
    if password is not None:
        if len(password) < 8:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mindestens 8 Zeichen")
        u.password_hash = hash_password(password)
        sitzungen.alle_beenden(db, u)   # alte Anmeldungen gelten nicht mehr (Security-Review 29.10.2026)
        _log(db, admin, "user_set_pw", "user", user_id)
        db.commit()
        return {"ok": True, "set": True}
    temp = secrets.token_urlsafe(9)
    u.password_hash = hash_password(temp)
    sitzungen.alle_beenden(db, u)
    _log(db, admin, "user_reset_pw", "user", user_id)
    db.commit()
    return {"ok": True, "temp_password": temp}


@router.post("/users/{user_id}/display-name")
def set_display_name(user_id: int, name: str | None = Query(None), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    u = _get_user(db, user_id)
    clean = (name or "").strip() or None
    if clean and (len(clean) < 2 or len(clean) > 40):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "2–40 Zeichen")
    if clean:
        dup = (db.query(models.User)
               .filter(func.lower(models.User.display_name) == clean.lower(), models.User.id != user_id).first())
        if dup:
            raise HTTPException(status.HTTP_409_CONFLICT, "Name bereits vergeben")
    u.display_name = clean
    _log(db, admin, "user_rename", "user", user_id, detail=clean)
    db.commit()
    return {"ok": True, "display_name": u.display_name}


@router.post("/users/{user_id}/remove-avatar")
def remove_avatar(user_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    u = _get_user(db, user_id)
    delete_media(u.avatar_url)
    u.avatar_url = None
    _log(db, admin, "user_remove_avatar", "user", user_id)
    db.commit()
    return {"ok": True}


def _purge_session(db: Session, s: models.Session) -> None:
    sid = s.id
    db.query(models.AnalysisResult).filter_by(session_id=sid).delete()
    db.query(models.Label).filter_by(session_id=sid).delete()
    db.query(models.SessionLike).filter_by(session_id=sid).delete()
    db.query(models.SessionVote).filter_by(session_id=sid).delete()
    db.query(models.SessionVideo).filter_by(session_id=sid).delete()
    db.query(models.SessionBewertung).filter_by(session_id=sid).delete()
    for p in db.query(models.SessionPhoto).filter_by(session_id=sid).all():
        delete_media(p.url)
        db.delete(p)
    from ..loeschung import session_verweise_weg
    session_verweise_weg(db, sid)   # alle 14 Verweis-Tabellen, u. a. ingest_chunks (s. dort)
    try:
        d = storage.session_dir(s.session_uuid)
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    except ValueError:
        pass
    db.expire(s)
    db.delete(s)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Harte Löschung: Nutzer + alle Sessions/Rohdaten/Fotos/Likes/Votes/Geräte."""
    u = _get_user(db, user_id)
    if u.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sich selbst löschen? Nein.")
    # Derselbe Weg wie bei der Selbstloeschung (s. app/loeschung.py) — vorher standen hier vier
    # Tabellen von 44, die Loeschung scheiterte also an fast jedem Konto mit Chat-Verlauf.
    # Protokolleintrag VOR dem Commit, sonst faellt er mit dem Nutzer.
    _log(db, admin, "user_delete", "user", user_id, detail=u.email)
    from .. import loeschung
    loeschung.konto_loeschen(db, u)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ Fotos ----
@router.get("/photos")
def list_photos(
    limit: int = 60, offset: int = 0,
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(models.SessionPhoto, models.User.display_name, models.Session.place_name,
                 models.User.hidden, models.User.blocked)
        .join(models.Session, models.SessionPhoto.session_id == models.Session.id)
        .join(models.User, models.SessionPhoto.user_id == models.User.id)
        .order_by(models.SessionPhoto.id.desc())
        .offset(max(offset, 0)).limit(min(max(limit, 1), 200)).all()
    )
    return [{
        "id": p.id, "url": p.url, "session_id": p.session_id,
        "blocked": bool(p.blocked), "name": name, "spot": place or None,
        # Besitzer (12.11.2026): Konto-Knoepfe wie im Warteraum (verstecken / sperren)
        "user_id": p.user_id, "user_hidden": bool(u_hidden), "user_blocked": bool(u_blocked),
        "freigabe_offen": bool(p.freigabe_offen),
    } for p, name, place, u_hidden, u_blocked in rows]


@router.post("/photos/{photo_id}/block")
def block_photo(photo_id: int, blocked: bool = Query(True), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    p = db.get(models.SessionPhoto, photo_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    p.blocked = blocked
    _log(db, admin, "photo_block" if blocked else "photo_unblock", "photo", photo_id)
    db.commit()
    gesperrt_verschieben(p.url, blocked)   # Datei aus /media nehmen bzw. zurueck (S-043)
    return {"ok": True, "blocked": p.blocked}


@router.delete("/photos/{photo_id}")
def delete_photo(photo_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    p = db.get(models.SessionPhoto, photo_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    delete_media(p.url)
    db.delete(p)
    _log(db, admin, "photo_delete", "photo", photo_id)
    db.commit()
    return {"ok": True}


# -------------------------------------------------------------- Dashboard ----
def _fake_count(db: Session) -> int:
    """Nicht gelöschte Sessions mit mind. einer 'fake'-Stimme (= Unecht-Verdacht-Tab)."""
    voted = db.query(models.SessionVote.session_id).filter_by(kind="fake").subquery()
    return int(db.query(func.count()).select_from(models.Session)
               .filter(models.Session.id.in_(select(voted.c.session_id)),
                       models.Session.deleted.isnot(True)).scalar() or 0)


@router.get("/pending")
def pending(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Leichte Zählung offener Moderationsaufgaben für das Admin-Menü-Badge
    (nur für Admins erreichbar → keine Last für normale Nutzer)."""
    flagged = int(db.query(func.count()).select_from(models.Session)
                  .filter(models.Session.flagged.is_(True), models.Session.deleted.isnot(True)).scalar() or 0)
    fake = _fake_count(db)
    suspect = int(db.query(func.count()).select_from(models.Session)
                  .filter(_suspect_cond(), models.Session.deleted.isnot(True),
                          models.Session.is_pumpfoil.is_(True),
                          models.Session.flagged.isnot(True),
                          models.Session.mod_ok.isnot(True)).scalar() or 0)
    # Offene Chat-Meldungen = gemeldet (report_count>0) und noch nicht ausgeblendet.
    chat = int(db.query(func.count()).select_from(models.ChatMessage)
               .filter(models.ChatMessage.report_count > 0,
                       models.ChatMessage.hidden.isnot(True)).scalar() or 0)
    # Social-Feed: wartende Kanal-Einreichungen PLUS gemeldete Videos. Beides landet im selben
    # Reiter und beides braucht eine Entscheidung, deshalb eine Zahl (Jan, 18.09.2026: „heute
    # z.B. bei social-feed" fehlte die Anzeige — die Freigabe lag stumm im Reiter).
    social = int(db.query(func.count()).select_from(models.SocialChannel)
                 .filter(models.SocialChannel.pending_url.isnot(None)).scalar() or 0)
    social += int(db.query(func.count()).select_from(models.SocialItem)
                  .filter(models.SocialItem.reports > 0,
                          models.SocialItem.blocked.isnot(True)).scalar() or 0)
    # Rueckmeldungen: alles, was NICHT gesternt ist. Der Stern ist kein „erledigt", sondern ein
    # Aufheben — Jan sammelt dort Zitate fuer spaetere Werbung („die will ich mir nur aufheben
    # weil das schoene zitate sind"). Abgearbeitet wird per Loeschen; genau diese Trennung macht
    # `DELETE /feedback/all` schon, das ebenfalls nur die ungesternten nimmt.
    feedback = int(db.query(func.count()).select_from(models.Feedback)
                   .filter(models.Feedback.starred.isnot(True), models.Feedback.deleted_at.is_(None)).scalar() or 0)
    # Spot-Beschreibungen: eine Meldung blendet sofort aus, erst der Blick eines Admins
    # entscheidet endgueltig — bis dahin ist es eine offene Aufgabe.
    spots = int(db.query(func.count()).select_from(models.SpotNote)
                .filter(models.SpotNote.hidden.is_(True)).scalar() or 0)
    # Teams, die auf Freigabe ihres Auftritts nach aussen warten (docs/TEAMS.md).
    teams = int(db.query(func.count()).select_from(models.Team)
                .filter(models.Team.freigabe == "wartet", models.Team.geloescht_am.is_(None)).scalar() or 0)
    # Als globales Event vorgeschlagen (16.11.2026) — im selben Reiter „Teams".
    teams += int(db.query(func.count()).select_from(models.TeamEvent)
                 .filter(models.TeamEvent.vorschlag_status == "vorgeschlagen", models.TeamEvent.geloescht_am.is_(None))
                 .scalar() or 0)
    # Fotos (12.11.2026): Medien neuer Konten im Warteraum (medienfreigabe.py) + offene Medien-Meldungen.
    # Nur was noch fuer jemanden sichtbar werden koennte: Konten, die schon versteckt/gesperrt sind, zaehlen nicht
    # (Jan 12.11.2026: „die zahl sollte nur die anzahl der aktuell noch sichtbaren medien anzeigen").
    photos = sum(int(db.query(func.count()).select_from(M).join(models.User, models.User.id == M.user_id)
                     .filter(M.freigabe_offen.is_(True), M.blocked.isnot(True), models.User.hidden.isnot(True),
                             models.User.blocked.isnot(True)).scalar() or 0)
                 for M in (models.SessionPhoto, models.SessionVideo))
    photos += int(db.query(func.count(func.distinct(func.concat(models.MediaReport.art, models.MediaReport.media_id))))
                  .filter(models.MediaReport.erledigt_at.is_(None)).scalar() or 0)
    # Bewertungen („Rate this analysis"): noch offene (status offen) — Jan 12.11.2026: „bei ratings fehlt das auch".
    bewertungen = int(db.query(func.count()).select_from(models.SessionBewertung)
                      .filter(models.SessionBewertung.status == "offen").scalar() or 0)
    # Nutzer (Jan 12.11.2026): wie viele als NEU markiert sind (angelegt < 24 h, accounts.is_new_account).
    neue = int(db.query(func.count()).select_from(models.User)
               .filter(models.User.created_at >= datetime.now(timezone.utc) - timedelta(seconds=NEW_ACCOUNT_AGE_S)).scalar() or 0)
    return {"flagged": flagged, "fake": fake, "suspect": suspect, "chat": chat, "users": neue,
            "social": social, "feedback": feedback, "spots": spots, "teams": teams,
            "photos": photos, "bewertungen": bewertungen,
            # `suspect` zaehlt NICHT mehr mit (Jan, 12.10.2026): das Physik-Gate nimmt die Laeufe ueber
            # 40 km/h ohnehin aus Rekorden und Statistik, und ob eine Session ueberhaupt Pumpfoil
            # ist, klaert der Knopf „sieht nicht nach Pumpfoil aus" beim Besitzer. Der Reiter bleibt
            # (falls wir ihn wieder brauchen), die Zahl wird weiter geliefert, nur nicht gemeldet.
            "total": flagged + fake + chat + social + feedback + spots + teams}


@router.get("/overview")
def overview(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    c = lambda model, *f: int(db.query(func.count()).select_from(model).filter(*f).scalar() or 0)  # noqa: E731
    return {
        "users": c(models.User),
        "users_blocked": c(models.User, models.User.blocked.is_(True)),
        "users_hidden": c(models.User, models.User.hidden.is_(True)),
        "admins": c(models.User, models.User.is_admin.is_(True)),
        "sessions": c(models.Session, models.Session.deleted.isnot(True)),
        "sessions_deleted": c(models.Session, models.Session.deleted.is_(True)),
        "pumpfoil": c(models.Session, models.Session.is_pumpfoil.is_(True), models.Session.deleted.isnot(True)),
        "flagged": c(models.Session, models.Session.flagged.is_(True), models.Session.deleted.isnot(True)),
        "fake": _fake_count(db),
        "reported": int(db.query(func.count(func.distinct(models.SessionVote.session_id)))
                        .filter_by(kind="inappropriate").scalar() or 0),
        "photos": c(models.SessionPhoto),
        "photos_blocked": c(models.SessionPhoto, models.SessionPhoto.blocked.is_(True)),
        "likes": c(models.SessionLike),
    }


_STATS_PERIODS = {"today": 1, "10d": 10, "30d": 30, "365d": 365, "all": None}


def _stats_cut(period: str) -> datetime | None:
    days = _STATS_PERIODS.get(period, 30)
    if days is None:
        return None
    now = datetime.now(timezone.utc)
    if period == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return now - timedelta(days=days)


# Fensterlaengen der Admin-Statistik in Tagen (0 = seit Beginn) — dieselben Knoepfe wie im Web
# (Admin.tsx FENSTER). Fuer Reihen, die VERSCHIEDENE NUTZER zaehlen, geht die Fenster-Zahl nicht
# aus den Tageswerten: wer an 200 Tagen faehrt, ist eine Person und nicht 200.
_STATS_FENSTER = (1, 3, 10, 30, 365, 0)


def _fenster_distinct(paare, bis: str) -> dict[str, dict[str, int]]:
    """Je Fensterlaenge und Tag: wie viele VERSCHIEDENE Nutzer im nachlaufenden Fenster.

    `paare` = (Tag als "YYYY-MM-DD", user_id), je Paar hoechstens einmal. Liefert
    {"<n>": {"<tag>": zahl}} auf einer lueckenlosen Tagesachse vom ersten Tag bis `bis`.
    Befund Jan, 16.10.2026: „aktive Nutzer, 1 Jahr summiert" zeigte 10 143 — das war die Summe
    der Tageswerte, also Fahrer-TAGE, nicht Fahrer."""
    je_tag: dict[str, list[int]] = {}
    for tag, uid in paare:
        je_tag.setdefault(str(tag), []).append(uid)
    if not je_tag:
        return {str(n): {} for n in _STATS_FENSTER}
    tag0 = datetime.fromisoformat(min(je_tag)).date()
    ende = max(datetime.fromisoformat(bis).date(), datetime.fromisoformat(max(je_tag)).date())
    achse = [str(tag0 + timedelta(days=i)) for i in range((ende - tag0).days + 1)]
    out: dict[str, dict[str, int]] = {}
    for n in _STATS_FENSTER:
        zaehler: dict[int, int] = {}
        reihe: dict[str, int] = {}
        for i, tag in enumerate(achse):
            for uid in je_tag.get(tag, ()):
                zaehler[uid] = zaehler.get(uid, 0) + 1
            if n and i >= n:
                for uid in je_tag.get(achse[i - n], ()):
                    zaehler[uid] -= 1
                    if not zaehler[uid]:
                        del zaehler[uid]
            reihe[tag] = len(zaehler)
        out[str(n)] = reihe
    return out


@router.get("/stats-series")
def stats_series(period: str = "30d", _a: models.User = Depends(current_admin),
                 db: Session = Depends(get_db)) -> dict:
    """Tages-Verlauf (+ Fenster-Summen): neue Nutzer, aktive Nutzer, gefahrene Sessions,
    IMPORTIERTE Sessions, Fotos, Likes. Fenster wie die Community (heute/10d/30d/365d/all).

    ACHTUNG, ZWEI VERSCHIEDENE DATEN je Session — bis zum 08.09.2026 waren sie verwechselt:
      * `started_at` = wann GEFAHREN wurde. Das ist die Frage „wie viel wurde gepumpt".
      * `created_at` = wann die Zeile bei UNS entstand. Das ist eine Aussage ueber unseren
        Import, nicht ueber die Nutzer.

    Vorher zaehlte alles nach `created_at`. Am 07.09. holte die Nachhol-Aktion der
    Kontoverknuepfungen 1049 alte Suunto-Fahrten (aus 2021 bis 2026) an EINEM Tag — die Kurve
    zeigte daraufhin „1049 neue Sessions gestern" und die Besitzer als „aktive Nutzer", obwohl
    keiner von ihnen an dem Tag auf dem Wasser war. Jans Einwand: „es waren halt nicht 1000
    Sessions gestern".

    Jetzt zaehlen `sessions` und `active_users` nach dem FAHRTDATUM, und `imported` kommt als
    eigene Reihe dazu — die Import-Spitzen bleiben also sichtbar, stehen aber nicht mehr da, wo
    sie nicht hingehoeren."""
    cut = _stats_cut(period)

    def series(col, model, *, distinct=None, extra=None) -> dict[str, int]:
        d = func.date(col)
        agg = func.count(func.distinct(distinct)) if distinct is not None else func.count()
        q = db.query(d.label("d"), agg.label("n")).select_from(model)
        if extra is not None:
            q = q.filter(extra)
        if cut is not None:
            q = q.filter(col >= cut)
        return {str(r.d): int(r.n) for r in q.group_by(d).all()}

    def total(model, *, distinct=None, col=None, extra=None) -> int:
        agg = func.count(func.distinct(distinct)) if distinct is not None else func.count()
        q = db.query(agg).select_from(model)
        if extra is not None:
            q = q.filter(extra)
        if cut is not None and col is not None:
            q = q.filter(col >= cut)
        return int(q.scalar() or 0)

    S, U, P, L = models.Session, models.User, models.SessionPhoto, models.SessionLike
    D = models.DeviceToken
    C = models.ClientSeen
    H = models.PageHit

    # Plattform eines Geraets. `platform` meldet die Uhr selbst beim ersten `/config` — bei Apple
    # und Wear bleibt es oft LEER, weil die Handy-App das Token mintet und die Uhr sich nie
    # meldet (devices.mint_device). Deshalb als Rueckfall das Etikett, das die App beim Minten
    # mitgibt. Ohne diesen Rueckfall zaehlten Apple und Wear systematisch zu niedrig.
    plattform = case(
        (D.platform.in_(("garmin", "apple", "wear", "zepp", "huawei")), D.platform),
        (func.lower(func.coalesce(D.label, "")).like("%huawei%"), literal("huawei")),
        (func.lower(func.coalesce(D.label, "")).like("%apple%"), literal("apple")),
        (func.lower(func.coalesce(D.label, "")).like("%wear%"), literal("wear")),
        # Handy-Recorder getrennt nach System (Jan, 06.11.2026): das iPhone meldet sich mit platform "ios", die
        # Android-App laesst das Feld leer (beide Label „Phone"). Geprueft am Geraetemodell: ios = nur iPhones.
        (D.platform == "ios", literal("phone_ios")),
        (func.lower(func.coalesce(D.label, "")).like("%phone%"), literal("phone_android")),
        else_=literal("other"),
    )

    def plat_serie() -> tuple[dict[str, dict[str, int]], dict[str, int]]:
        """Je Tag und Plattform: wie viele NUTZER haben an dem Tag etwas uebertragen.

        NUTZER und nicht Sessions (Vorgabe Jan, 11.09.2026): wer ein Konto neu verknuepft, holt
        auf einen Schlag seine ganze Historie nach — am 07.09. waren das 1049 alte Suunto-Fahrten
        an EINEM Tag. Als Sessionzahl ist das ein Ausreisser, der die Kurve unlesbar macht; als
        Nutzerzahl ist derselbe Vorgang eine 1.

        JE TAG gezaehlt, und derselbe Nutzer an zwei Tagen zaehlt zweimal (Jan ausdruecklich).
        Das ist dieselbe Lesart wie „aktive Nutzer" darueber: gemessen wird Aktivitaet, nicht
        Reichweite. Die Diagramme kumulieren ueber das gewaehlte Fenster, die Fenster-Summe unten
        ist deshalb die SUMME der Tageswerte — so endet die Kurve genau auf der Zahl daneben.

        Datum ist `created_at`, also wann es BEI UNS ankam — die Frage ist, ob eine Plattform
        noch liefert, nicht wann gefahren wurde.
        """
        d = func.date(S.created_at)
        je_tag: dict[str, dict[str, int]] = {}
        q = (db.query(d.label("d"), plattform.label("p"),
                      func.count(func.distinct(S.user_id)).label("n"))
             .select_from(S).join(D, D.id == S.device_id).filter(live))
        if cut is not None:
            q = q.filter(S.created_at >= cut)
        for r in q.group_by(d, plattform).all():
            je_tag.setdefault(str(r.d), {})[str(r.p)] = int(r.n)

        # Sessions OHNE Geraet kommen aus einer Kontoverknuepfung oder aus einer hochgeladenen
        # Datei. WOHER genau, steht im Praefix der session_uuid (s. sessions.py: „suunto-",
        # „polar-", „coros-", „fit-" fuer FIT und „imp-" fuer TCX/GPX). Ein eigenes Feld gibt es
        # dafuer nicht — das Praefix ist die einzige Quelle, und es wird beim Anlegen gesetzt.
        # FIT und TCX/GPX sind fuer den Blick von aussen dasselbe: eine hochgeladene Datei.
        quelle = case(
            (S.session_uuid.like("suunto-%"), literal("suunto")),
            (S.session_uuid.like("polar-%"), literal("polar")),
            (S.session_uuid.like("coros-%"), literal("coros")),
            (S.session_uuid.like("garmin-%"), literal("garmin_connect")),   # Garmin-Connect-Push (05.11.2026)
            (S.session_uuid.like("fit-%"), literal("datei")),
            (S.session_uuid.like("imp-%"), literal("datei")),
            else_=literal("datei"),
        )
        # Garmin Connect auch MIT Geraet: geht die eigene Aufnahme in der Garmin-Session auf, bekommt diese die Geraete-ID
        # (garmin.UEBERNEHMEN, „Foilen je Uhr") — sie kam trotzdem ueber Garmin Connect und zaehlt hier (06.11.2026; vorher
        # stand die Kurve nach allen Tests auf 0). Unter der Uhr-Plattform zaehlt sie zusaetzlich.
        qi = (db.query(d.label("d"), quelle.label("q"),
                       func.count(func.distinct(S.user_id)).label("n"))
              .select_from(S).filter(live, or_(S.device_id.is_(None), S.session_uuid.like("garmin-%"))))
        if cut is not None:
            qi = qi.filter(S.created_at >= cut)
        for r in qi.group_by(d, quelle).all():
            je_tag.setdefault(str(r.d), {})[str(r.q)] = int(r.n)

        gesamt: dict[str, int] = {}
        for tag in je_tag.values():
            for p_, n_ in tag.items():
                gesamt[p_] = gesamt.get(p_, 0) + n_
        return je_tag, gesamt

    def client_serie() -> tuple[dict[str, dict[str, int]], dict[str, int]]:
        """Je Tag und Client: wie viele NUTZER haben hereingeschaut — ohne jede Aufnahme.

        Quelle ist `client_seen` (eine Zeile je Nutzer, Client und Tag, s. models.ClientSeen),
        NICHT ein Zugriffs-Protokoll: wann und wie oft jemand da war, steht nirgends. Damit
        beantwortet die Kurve genau eine Frage — schauen ueberhaupt noch Leute herein, und ueber
        welchen Weg. Ein Einbruch in einer Spur heisst: von dort kommt keiner mehr.

        Gleiche Lesart wie bei den Plattform-Kurven: derselbe Nutzer an zwei Tagen zaehlt zweimal.
        Die Reihe beginnt erst am 12.09.2026 — vorher wurde das nicht festgehalten.
        """
        je_tag: dict[str, dict[str, int]] = {}
        q = db.query(C.tag.label("d"), C.client.label("c"),
                     func.count(func.distinct(C.user_id)).label("n"))
        if cut is not None:
            q = q.filter(C.tag >= cut.date())
        for r in q.group_by(C.tag, C.client).all():
            je_tag.setdefault(str(r.d), {})[str(r.c)] = int(r.n)
        gesamt: dict[str, int] = {}
        for tag in je_tag.values():
            for c_, n_ in tag.items():
                gesamt[c_] = gesamt.get(c_, 0) + n_
        return je_tag, gesamt

    PLATTFORMEN = ("garmin", "apple", "wear", "zepp", "huawei", "phone_android", "phone_ios",
                   "suunto", "polar", "coros", "garmin_connect", "datei")
    # Clients, ueber die jemand hereinschaut. "unbekannt" ist kein Fehler, sondern eine
    # App-Fassung, die die Kennung noch nicht schickt (bzw. ein Aufruf ohne sie).
    CLIENTS = ("web", "android", "ios", "unbekannt")
    # Seitenaufrufe der oeffentlichen Website (models.PageHit) — reine Tageszahlen, keine Nutzer.
    HITS = ("web", "bot")
    live = S.deleted.isnot(True)
    nu = series(U.created_at, U)
    # Gefahren, nicht importiert — s. Docstring.
    au = series(S.started_at, S, distinct=S.user_id, extra=live)
    se = series(S.started_at, S, extra=live)
    # Importiert = ueber eine KONTOVERKNUEPFUNG gekommen (Suunto, Polar, COROS), ohne dass die
    # Pumpfoil-App aufgenommen hat (Jan, 16.10.2026). Vorher zaehlte hier JEDE Session nach
    # Ankunftsdatum — „Gesamt" war damit dieselbe Zahl wie bei den Sessions. Quelle ist das
    # Praefix der session_uuid (s. plat_serie); Datei-Uploads zaehlen nicht dazu. Datum bleibt
    # `created_at`, damit eine Nachhol-Aktion als Spitze zu sehen ist.
    importiert = and_(live, S.device_id.is_(None),
                      or_(*(S.session_uuid.like(f"{q}-%") for q in ("suunto", "polar", "coros", "garmin"))))
    im = series(S.created_at, S, extra=importiert)
    ph = series(P.created_at, P)
    li = series(L.created_at, L)
    # Kommentare zu Sessions = Chat-Raum `session:<id>` (app/kommentare.py); Chatnachrichten = ALLE Raeume (DM, global,
    # Spot, Team, Session) — Jan, 22.11.2026. Ausgeblendete zaehlen mit: geschrieben wurde trotzdem.
    CM = models.ChatMessage
    kommentar = CM.scope.like("session:%")
    ko = series(CM.created_at, CM, extra=kommentar)
    ch = series(CM.created_at, CM)
    # Erst hier: `plat_serie` liest `live`, das weiter oben gesetzt wird.
    plat_tage, plat_gesamt = plat_serie()
    cli_tage, cli_gesamt = client_serie()
    # Seitenaufrufe: schon als Tageszahl gespeichert, hier nur einlesen.
    # MCP-Nutzung (Jan, 25.09.2026: „wieviele user mcp aufrufe gemacht haben und wieviele
    # einzel-aufrufe insgesamt ueber die zeit / fenster etc."). Quelle ist `mcp_call_stats`, ein
    # Zaehler je Tag, Nutzer und Werkzeug — kein Zugriffs-Protokoll. Deshalb sind zwei Zahlen zu
    # haben und auch nur zwei: wie viele LEUTE (verschiedene user_id) und wie viele AUFRUFE
    # (Summe). Die Werkzeug-Aufteilung kommt als Fenster-Summe dazu, damit ablesbar ist, welche
    # Aufrufe wirklich gebraucht werden.
    M = models.McpCallStat
    mcp_nutzer: dict[str, int] = {}
    mcp_aufrufe: dict[str, int] = {}
    mq = db.query(M.tag, func.count(func.distinct(M.user_id)), func.sum(M.zahl))
    if cut is not None:
        mq = mq.filter(M.tag >= cut.date())
    for tag_, n_, summe_ in mq.group_by(M.tag).all():
        mcp_nutzer[str(tag_)] = int(n_ or 0)
        mcp_aufrufe[str(tag_)] = int(summe_ or 0)
    wq = db.query(M.werkzeug, func.sum(M.zahl))
    if cut is not None:
        wq = wq.filter(M.tag >= cut.date())
    mcp_werkzeuge = {str(w): int(n or 0) for w, n in wq.group_by(M.werkzeug).all()}
    # Verschiedene Nutzer ueber das GANZE Fenster — nicht die Summe der Tageswerte: wer an drei
    # Tagen fragt, ist eine Person und nicht drei.
    mq2 = db.query(func.count(func.distinct(M.user_id)))
    if cut is not None:
        mq2 = mq2.filter(M.tag >= cut.date())
    mcp_nutzer_fenster = int(mq2.scalar() or 0)

    hit_tage: dict[str, dict[str, int]] = {}
    hq = db.query(H.tag, H.art, H.zahl)
    if cut is not None:
        hq = hq.filter(H.tag >= cut.date())
    for r in hq.all():
        hit_tage.setdefault(str(r.tag), {})[str(r.art)] = int(r.zahl or 0)
    hit_gesamt: dict[str, int] = {}
    for tag in hit_tage.values():
        for a_, n_ in tag.items():
            hit_gesamt[a_] = hit_gesamt.get(a_, 0) + n_
    dates = sorted(set(nu) | set(au) | set(se) | set(im) | set(ph) | set(li) | set(ko) | set(ch)
                   | set(plat_tage) | set(cli_tage) | set(hit_tage) | set(mcp_aufrufe))
    buckets = [{
        "date": d, "new_users": nu.get(d, 0), "active_users": au.get(d, 0),
        "sessions": se.get(d, 0), "imported": im.get(d, 0),
        "photos": ph.get(d, 0), "likes": li.get(d, 0),
        "comments": ko.get(d, 0), "chat": ch.get(d, 0),
        **{f"p_{p}": plat_tage.get(d, {}).get(p, 0) for p in PLATTFORMEN},
        **{f"c_{c}": cli_tage.get(d, {}).get(c, 0) for c in CLIENTS},
        **{f"h_{a}": hit_tage.get(d, {}).get(a, 0) for a in HITS},
        "mcp_users": mcp_nutzer.get(d, 0), "mcp_calls": mcp_aufrufe.get(d, 0),
    } for d in dates]
    totals = {
        "new_users": total(U, col=U.created_at),
        # distinct über das Fenster, ebenfalls nach Fahrtdatum
        "active_users": total(S, distinct=S.user_id, col=S.started_at, extra=live),
        "sessions": total(S, col=S.started_at, extra=live),
        "imported": total(S, col=S.created_at, extra=importiert),
        "photos": total(P, col=P.created_at),
        "likes": total(L, col=L.created_at),
        "comments": total(CM, col=CM.created_at, extra=kommentar),
        "chat": total(CM, col=CM.created_at),
        **{f"p_{p}": plat_gesamt.get(p, 0) for p in PLATTFORMEN},
        **{f"c_{c}": cli_gesamt.get(c, 0) for c in CLIENTS},
        **{f"h_{a}": hit_gesamt.get(a, 0) for a in HITS},
        "mcp_users": mcp_nutzer_fenster,
        "mcp_calls": sum(mcp_aufrufe.values()),
    }
    # Verschiedene Nutzer je Fenster, fuer die beiden Reihen, die Personen zaehlen. Immer ueber
    # die ganze Historie (das Web beschneidet erst danach auf den Zeitraum).
    heute = str(datetime.now(timezone.utc).date())
    d_fahrt = func.date(S.started_at)
    fenster = {
        "active_users": _fenster_distinct(
            db.query(d_fahrt, S.user_id).filter(live, S.started_at.isnot(None), S.user_id.isnot(None))
            .distinct().all(), heute),
        "mcp_users": _fenster_distinct(
            db.query(M.tag, M.user_id).distinct().all(), heute),
    }
    return {"period": period, "buckets": buckets, "totals": totals,
            "mcp_werkzeuge": mcp_werkzeuge, "fenster_distinct": fenster}


def _news_row(db: Session) -> "models.NewsBanner":
    row = db.query(models.NewsBanner).first()
    if row is None:
        row = models.NewsBanner(version=1, enabled=False, text_json="{}")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _news_dict(row: "models.NewsBanner") -> dict:
    return {"version": int(row.version or 0), "enabled": bool(row.enabled),
            "texts": json.loads(row.text_json) if row.text_json else {},
            # Wann der Banner zuletzt angefasst wurde. Klingt nebensaechlich, war aber der Grund,
            # warum ein zwei Monate alter Text (02.09.: nur `fi`, persoenlich adressiert) niemandem
            # auffiel: die Admin-Ansicht zeigte weder ihn noch sein Alter.
            "updated_at": row.updated_at.isoformat() if row.updated_at else None}


@router.get("/promo")
def promo_liste(_a: models.User = Depends(current_admin)) -> list[dict]:
    """Was unter `pumpfoil.org/promo/<datei>` oeffentlich liegt (server/media/promo/, Route in main.py), damit Jan
    die Links im Admin-Bereich findet statt zu fragen (04.11.2026). Nur Name, Groesse, Zeit, bei Bildern die Masse."""
    from ..config import get_settings
    from ..main import PROMO_TYPEN
    ordner = get_settings().media_dir / "promo"
    aus = []
    for f in sorted(ordner.iterdir()) if ordner.is_dir() else []:
        if not f.is_file() or f.name.startswith(".") or f.suffix.lower() not in PROMO_TYPEN:
            continue
        st = f.stat()
        e = {"name": f.name, "bytes": st.st_size, "geaendert": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
             "typ": PROMO_TYPEN[f.suffix.lower()], "breite": None, "hoehe": None}
        if e["typ"].startswith("image/") and f.suffix.lower() != ".svg":
            try:
                from PIL import Image
                with Image.open(f) as im:
                    e["breite"], e["hoehe"] = im.size
            except Exception:   # noqa: BLE001 - Liste darf an einem kaputten Bild nicht scheitern
                pass
        aus.append(e)
    return aus


@router.get("/news")
def news_get(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return _news_dict(_news_row(db))


@router.put("/news")
def news_set(payload: dict = Body(...), admin: models.User = Depends(current_admin),
             db: Session = Depends(get_db)) -> dict:
    """News-Banner setzen: version (Zahl), enabled (bool), texts ({lang: text}).
    Version bumpen -> alle Nutzer sehen den Banner erneut. Kein PWA-Rebuild nötig."""
    from datetime import datetime as _dt, timezone as _tz

    row = _news_row(db)
    if "version" in payload:
        row.version = int(payload["version"])
    if "enabled" in payload:
        row.enabled = bool(payload["enabled"])
    if "texts" in payload and isinstance(payload["texts"], dict):
        clean = {str(k): str(v) for k, v in payload["texts"].items() if str(v).strip()}
        row.text_json = json.dumps(clean, ensure_ascii=False)
    row.updated_at = _dt.now(_tz.utc)
    _log(db, admin, "news_set", "news", row.id, detail=f"v{row.version} enabled={row.enabled}")
    db.commit()
    db.refresh(row)
    return _news_dict(row)


@router.get("/blocks")
def list_blocks(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Alle 1:1-Chat-Blockierungen (wer hat wen blockiert) — für die Moderations-Übersicht."""
    def brief(uid: int) -> dict:
        u = db.get(models.User, uid)
        return {"id": uid, "email": u.email if u else None,
                "display_name": u.display_name if u else None}
    out = []
    for b in db.query(models.UserBlock).order_by(models.UserBlock.id.desc()).all():
        out.append({"id": b.id, "created_at": b.created_at.isoformat() if b.created_at else None,
                    "blocker": brief(b.blocker_id), "blocked": brief(b.blocked_id)})
    return out


@router.get("/audit")
def audit_log(
    limit: int = 100, _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(models.AdminAudit, models.User.display_name, models.User.email)
        .join(models.User, models.AdminAudit.admin_id == models.User.id)
        .order_by(models.AdminAudit.id.desc()).limit(min(max(limit, 1), 500)).all()
    )
    return [{
        "id": a.id, "action": a.action, "target_type": a.target_type, "target_id": a.target_id,
        "detail": a.detail, "at": a.created_at.isoformat() if a.created_at else None,
        "admin": name or email,
    } for a, name, email in rows]


@router.get("/feedback")
def feedback_list(
    limit: int = 200, _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(models.Feedback, models.User.display_name, models.User.email)
        .join(models.User, models.Feedback.user_id == models.User.id)
        .filter(models.Feedback.deleted_at.is_(None))
        .order_by(models.Feedback.id.desc()).limit(min(max(limit, 1), 500)).all()
    )
    # Anhaenge in EINER Abfrage dazu (nicht je Meldung einzeln).
    anh: dict[int, list[dict]] = {}
    for a in (db.query(models.FeedbackAttachment)
              .filter(models.FeedbackAttachment.feedback_id.in_([f.id for f, _, _ in rows] or [0]))
              .all()):
        anh.setdefault(a.feedback_id, []).append(
            {"id": a.id, "kind": a.kind, "filename": a.filename, "bytes": a.bytes})
    return [{
        "id": f.id, "text": f.text, "url": f.url,
        "at": f.created_at.isoformat() if f.created_at else None,
        "name": name or email, "email": email,
        "starred": bool(f.starred),
        "attachments": anh.get(f.id, []),
    } for f, name, email in rows]


@router.get("/feedback/attachment/{att_id}")
def feedback_attachment(att_id: int, _a: models.User = Depends(current_admin),
                        db: Session = Depends(get_db)):
    """Anhang ausliefern — NUR fuer Admins, direkt aus `data_dir/feedback`.

    Bilder liegen als WebP vor (beim Annehmen neu kodiert). Text wird als `text/plain` UND mit
    `Content-Disposition: attachment` ausgeliefert: ein als `.log` getarntes HTML soll im Browser
    des Admins nicht als Seite laufen. `nosniff` setzt die App ohnehin global."""
    from fastapi.responses import Response
    from ..config import get_settings

    a = db.get(models.FeedbackAttachment, att_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden")
    pfad = get_settings().data_dir / "feedback" / a.stored
    # Der Name kommt aus der DB und ist beim Anlegen erzeugt worden; der Vergleich schuetzt
    # trotzdem gegen alles, was sich je aus dem Ordner herausbewegen wollte.
    if pfad.parent != (get_settings().data_dir / "feedback") or not pfad.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Datei fehlt")
    daten = pfad.read_bytes()
    if a.kind == "image":
        return Response(content=daten, media_type="image/webp",
                        headers={"Cache-Control": "private, max-age=3600"})
    return Response(content=daten, media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{a.stored}"',
                             "Cache-Control": "private, max-age=3600"})


@router.post("/feedback/{feedback_id}/star")
def star_feedback(
    feedback_id: int, starred: bool = Query(True),
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """⭐ Testimonial-Markierung: gesternte Zitate überleben 'Alle löschen' (Werbe-Archiv).
    Vor ÖFFENTLICHER Verwendung den Autor um Erlaubnis fragen (Privacy)."""
    fb = db.get(models.Feedback, feedback_id)
    if fb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Feedback not found")
    fb.starred = bool(starred)
    db.commit()
    return {"ok": True, "starred": fb.starred}


@router.delete("/feedback/all")
def delete_all_feedback(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Alle NICHT gesternten Feedback-Einträge löschen (Admin, nach Abarbeitung).
    ⭐-Testimonials bleiben. Route VOR /{feedback_id} registriert.
    Soft-Delete seit 17.12.2026: nur `deleted_at` setzen, Zeile und Anhaenge bleiben."""
    n = (db.query(models.Feedback)
         .filter(models.Feedback.starred.isnot(True), models.Feedback.deleted_at.is_(None))
         .update({models.Feedback.deleted_at: func.now()}, synchronize_session=False))
    db.commit()
    return {"ok": True, "deleted": int(n)}


@router.delete("/feedback/{feedback_id}")
def delete_feedback(feedback_id: int, _a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    fb = db.get(models.Feedback, feedback_id)
    if fb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Feedback not found")
    # Soft-Delete (17.12.2026): ausblenden statt loeschen, Anhaenge bleiben.
    if fb.deleted_at is None:
        fb.deleted_at = func.now()
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------- Spots ----
@router.get("/spots")
def list_spots(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Alle (nicht zusammengeführten) Spots + Session-Zahl — zum Einsehen/Mergen."""
    rows = db.query(models.Spot).filter(models.Spot.merged_into.is_(None)).order_by(models.Spot.name).all()
    out = []
    for sp in rows:
        n = (db.query(func.count()).select_from(models.Session)
             .filter(models.Session.spot_id == sp.id, models.Session.deleted.isnot(True)).scalar() or 0)
        out.append({"id": sp.id, "name": sp.name, "name_source": sp.name_source,
                    "water": sp.water_name, "lat": sp.lat, "lon": sp.lon, "sessions": int(n)})
    return out


@router.post("/spots/merge")
def merge_spots(body: dict, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Spots zusammenführen: alle Quell-Spots -> Ziel-Spot (into). Sessions umgehängt
    (spot_id + place_name/place_water = Ziel), Quell-Spots als merged_into markiert,
    Ziel-Polygon vereinigt."""
    from shapely import wkt as _wkt
    from shapely.ops import unary_union
    into = body.get("into")
    frm = [int(x) for x in (body.get("from") or []) if str(x).isdigit() and int(x) != int(into)]
    target = db.get(models.Spot, int(into)) if str(into).isdigit() else None
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ziel-Spot nicht gefunden")
    polys = [target.poly_wkt] if target.poly_wkt else []
    moved = 0
    for sid in frm:
        sp = db.get(models.Spot, sid)
        if sp is None or sp.merged_into is not None:
            continue
        (db.query(models.Session).filter(models.Session.spot_id == sid)
         .update({models.Session.spot_id: target.id, models.Session.place_name: target.name,
                  models.Session.place_water: target.water_name}))
        if sp.poly_wkt:
            polys.append(sp.poly_wkt)
        sp.merged_into = target.id
        moved += 1
    if len(polys) > 1:
        try:
            target.poly_wkt = unary_union([_wkt.loads(p) for p in polys]).wkt
        except Exception:  # noqa: BLE001
            pass
    _log(db, admin, "spot_merge", "spot", target.id, f"from={frm}")
    db.commit()
    return {"ok": True, "into": target.id, "merged": moved}


@router.get("/abstuerze")
def abstuerze(tage: int = Query(30, ge=1, le=3650), _a: models.User = Depends(current_admin),
              db: Session = Depends(get_db)) -> dict:
    """Absturz-Meldungen der Uhren je Modell (Jan, 21.11.2026: Logbuch + Zaehler je Modell).
    `bisher_*` = die Zaehler der heute verknuepften Uhren (seit Einfuehrung, ohne Zeitpunkte, gehen mit Loeschungen);
    `log_*` = die Tageszaehlung je Modell (models.ModellAbsturzTag, seit 21.11.2026, ohne Personenbezug) im Zeitraum
    `tage`. Dazu die letzten 100 Zeilen des Logbuchs je Uhr (personenbezogen, nur Admin)."""
    from datetime import timedelta
    from ..api.devices import _partmap
    pm = _partmap()

    def modell(pn: str | None, label: str | None, platform: str | None) -> str:
        m = pm.get(pn) if pn else None
        return (m["name"] if m else None) or label or pn or platform or "?"

    agg: dict[str, dict] = {}
    for pn, label, pf, n, n_crash, s_crash, s_sf, s_layout in (
            db.query(models.DeviceToken.part_number, models.DeviceToken.label, models.DeviceToken.platform,
                     func.count(models.DeviceToken.id),
                     func.sum(case((models.DeviceToken.crash_count > 0, 1), else_=0)),
                     func.sum(func.coalesce(models.DeviceToken.crash_count, 0)),
                     func.sum(func.coalesce(models.DeviceToken.storage_full_count, 0)),
                     func.sum(func.coalesce(models.DeviceToken.layout_canary_count, 0)))
            .filter(models.DeviceToken.revoked_at.is_(None))
            .group_by(models.DeviceToken.part_number, models.DeviceToken.label, models.DeviceToken.platform).all()):
        name = modell(pn, label, pf)
        a = agg.setdefault(name, {"modell": name, "plattform": pf, "geraete": 0, "geraete_mit_absturz": 0,
                                  "bisher_lauf": 0, "bisher_speicher": 0, "bisher_layout": 0,
                                  "log_lauf": 0, "log_speicher": 0, "log_layout": 0, "log_phasen": {}})
        a["geraete"] += int(n or 0); a["geraete_mit_absturz"] += int(n_crash or 0)
        a["bisher_lauf"] += int(s_crash or 0); a["bisher_speicher"] += int(s_sf or 0); a["bisher_layout"] += int(s_layout or 0)
    # Zeitraum aus der Tageszaehlung (nicht personenbezogen, ueberlebt Loeschungen; models.ModellAbsturzTag)
    seit = (datetime.now(timezone.utc) - timedelta(days=tage - 1)).date()
    T = models.ModellAbsturzTag
    for m, pf, art, phase, n in (db.query(T.modell, T.platform, T.art, T.phase, func.sum(T.anzahl))
                                 .filter(T.tag >= seit).group_by(T.modell, T.platform, T.art, T.phase).all()):
        name = modell(m, m, pf or None)
        a = agg.setdefault(name, {"modell": name, "plattform": pf or None, "geraete": 0, "geraete_mit_absturz": 0,
                                  "bisher_lauf": 0, "bisher_speicher": 0, "bisher_layout": 0,
                                  "log_lauf": 0, "log_speicher": 0, "log_layout": 0, "log_phasen": {}})
        a[f"log_{art}"] = a.get(f"log_{art}", 0) + int(n or 0)
        if art == "lauf" and phase is not None and phase >= 0:
            a["log_phasen"][str(phase)] = a["log_phasen"].get(str(phase), 0) + int(n or 0)
    C = models.DeviceCrash
    D = models.DeviceToken
    modelle = [a for a in agg.values() if a["bisher_lauf"] or a["bisher_speicher"] or a["bisher_layout"]
               or a["log_lauf"] or a["log_speicher"] or a["log_layout"]]
    modelle.sort(key=lambda a: (-(a["log_lauf"] + a["log_speicher"] + a["log_layout"]), -a["bisher_lauf"], a["modell"]))
    letzte = [{"at": c.at.isoformat(), "art": c.art, "phase": c.phase, "kb": c.kb, "app_version": c.app_version,
               "modell": modell(c.part_number, label, c.platform), "device_id": c.device_id, "user_id": c.user_id}
              for c, label in db.query(C, D.label).join(D, D.id == C.device_id)
              .order_by(C.at.desc(), C.id.desc()).limit(100)]
    return {"tage": tage, "modelle": modelle, "letzte": letzte}


@router.get("/layout-health")
def layout_health(_a: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Zustand der dynamischen Uhr-Layouts je Modell — Grundlage des selbstlernenden
    Kill-Switch. Zeigt nur Modelle, die überhaupt gepairt sind: Speicherbudget, wie viele
    Uhren dieses Modells einen Canary gemeldet haben, den Admin-Override und was daraus
    effektiv folgt."""
    from ..api.devices import (LAYOUT_MIN_MEMORY, _catalog_by_id, _partmap,
                               _model_layouts_allowed)
    pm, cat = _partmap(), _catalog_by_id()
    rows = (db.query(models.DeviceToken.part_number,
                     func.count(models.DeviceToken.id),
                     func.sum(func.coalesce(models.DeviceToken.layout_canary_count, 0)),
                     func.sum(case((models.DeviceToken.layout_canary_count > 0, 1), else_=0)))
            .filter(models.DeviceToken.part_number.isnot(None))
            .group_by(models.DeviceToken.part_number).all())
    agg: dict[str, dict] = {}
    for pn, ndev, ncanary, ndev_canary in rows:
        m = pm.get(pn)
        if not m:
            continue
        a = agg.setdefault(m["id"], {"model_id": m["id"], "name": m["name"], "devices": 0,
                                     "canary_events": 0, "canary_devices": 0})
        a["devices"] += int(ndev or 0)
        a["canary_events"] += int(ncanary or 0)
        a["canary_devices"] += int(ndev_canary or 0)
    flags = {f.model_id: f for f in db.query(models.WatchModelFlag).all()}
    out = []
    for mid, a in agg.items():
        c = cat.get(mid) or {}
        f = flags.get(mid)
        a["mem"] = c.get("mem")
        a["capable"] = (c.get("mem") or 0) >= LAYOUT_MIN_MEMORY
        a["override"] = None if f is None else f.layouts_allowed
        a["note"] = f.note if f else None
        # „default_on" = was eine frische Uhr dieses Modells bekommt (ohne eigenen Absturz und
        # ohne dass der Nutzer den Schalter angefasst hat). Ein Absturz sperrt nur die betroffene
        # UHR — diese Liste ist die Datenbasis für spätere Voreinstellungen, kein Kill-Switch.
        a["default_on"] = bool(a["capable"] and _model_layouts_allowed(db, mid))
        out.append(a)
    out.sort(key=lambda x: (-x["canary_devices"], x["name"]))
    return out


@router.post("/layout-health/{model_id}")
def set_layout_flag(model_id: str, allowed: str = Query("auto"), note: str | None = Query(None),
                    admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Override je Modell: allowed=on | off | auto (auto = Automatik aus den Canary-Meldungen).
    Nötig, damit ein Fehlalarm ein Modell nicht dauerhaft aussperrt — und umgekehrt, damit man
    ein zickiges Modell auch ohne App-Release sperren kann."""
    val = {"on": True, "off": False, "auto": None}.get(allowed)
    if allowed not in ("on", "off", "auto"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "allowed muss on|off|auto sein")
    f = db.query(models.WatchModelFlag).filter_by(model_id=model_id).first()
    if f is None:
        f = models.WatchModelFlag(model_id=model_id[:64])
        db.add(f)
    f.layouts_allowed = val
    f.note = (note or None) and note[:200]
    f.updated_at = datetime.now(timezone.utc)
    _log(db, admin, "layout_flag", "model", None, f"{model_id}={allowed}")
    db.commit()
    return {"ok": True, "model_id": model_id, "layouts_allowed": val}


@router.post("/spots/repair")
def repair_spots(apply: bool = Query(False), limit: int = Query(100, ge=1, le=500),
                 admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Spot-Daten generisch heilen statt Einzelfälle von Hand zu mergen: Waisen-Spots (0 Sessions)
    und überlappende Doppel-Spots zusammenführen, danach Sessions ohne Spot neu zuordnen.
    `apply=false` (Default) ist ein Dry-Run und ändert nichts. Wiederholbar."""
    from ..spots import repair
    out = repair(db, apply=apply, reassign_limit=limit)
    if apply:
        _log(db, admin, "spot_repair", "spot", None,
             f"orphans={len(out['orphans_merged'])+len(out['orphans_deleted'])} "
             f"overlaps={len(out['overlaps_merged'])} reassigned={len(out['sessions_reassigned'])}")
        db.commit()
    return out


@router.post("/spots/{spot_id}/rename")
def rename_spot(spot_id: int, name: str = Query(...),
                admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Spot umbenennen (manuell). Kaskadiert place_name auf alle Sessions und migriert
    Chat-Scope + Homespot vom alten auf den neuen Namen (Name ist kanonisch)."""
    sp = db.get(models.Spot, spot_id)
    if sp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Spot nicht gefunden")
    from ..spots import rename_spot_row
    old, want = sp.name, (name or "").strip()[:120]
    if not want:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Name leer")
    # Kaskade (Sessions/Chat-Scope/Homespot) liegt in spots.rename_spot_row — eine Quelle.
    new = rename_spot_row(db, sp, want)
    _log(db, admin, "spot_rename", "spot", spot_id, f"{old!r}->{new!r}")
    db.commit()
    return {"ok": True, "name": new}


# =============== Sportart-Klassifikation: Warteschlange (docs/sport-classification.md) ===============

@router.get("/spot-notes")
def spot_notes(scope: str = "reported", _a: models.User = Depends(current_admin),
               db: Session = Depends(get_db)) -> list[dict]:
    """Spot-Beschreibungen zur Moderation. scope: reported (gemeldet/ausgeblendet) | all.

    Ohne diese Liste bliebe eine gemeldete Beschreibung fuer immer ausgeblendet — eine Meldung
    blendet sofort aus (wie bei Sessions), erst der Blick eines Admins entscheidet endgueltig.
    """
    q = db.query(models.SpotNote)
    if scope != "all":
        q = q.filter(models.SpotNote.hidden.is_(True))
    rows = q.order_by(models.SpotNote.updated_at.desc()).limit(200).all()
    ids = [n.id for n in rows]
    meldungen: dict[int, int] = {}
    if ids:
        for nid, anz in (db.query(models.SpotNoteVote.note_id, func.count(models.SpotNoteVote.id))
                         .filter(models.SpotNoteVote.note_id.in_(ids))
                         .group_by(models.SpotNoteVote.note_id).all()):
            meldungen[nid] = anz
    spots = dict(db.query(models.Spot.id, models.Spot.name).all())
    users = {u.id: u.display_name for u in db.query(models.User).filter(
        models.User.id.in_([n.user_id for n in rows] or [0])).all()}
    fotos: dict[int, list[str]] = {}
    if ids:
        for nid, url in db.query(models.SpotNotePhoto.note_id, models.SpotNotePhoto.url).filter(
                models.SpotNotePhoto.note_id.in_(ids)).all():
            fotos.setdefault(nid, []).append(url)
    return [{
        "id": n.id, "spot_id": n.spot_id, "spot": spots.get(n.spot_id),
        "user_id": n.user_id, "name": users.get(n.user_id),
        "text": n.text, "photos": fotos.get(n.id, []),
        "hidden": bool(n.hidden), "mod_ok": bool(n.mod_ok),
        "reports": meldungen.get(n.id, 0),
        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
    } for n in rows]


@router.post("/spot-notes/{note_id}/ok")
def spot_note_ok(note_id: int, admin: models.User = Depends(current_admin),
                 db: Session = Depends(get_db)) -> dict:
    """Freigeben: wieder sichtbar UND gegen weiteres Auto-Ausblenden geschuetzt (wie bei Sessions)."""
    n = db.get(models.SpotNote, note_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    n.hidden = False
    n.mod_ok = True
    db.query(models.SpotNoteVote).filter_by(note_id=n.id).delete()
    _log(db, admin, "spot_note_ok", "spot_note", note_id)
    db.commit()
    return {"ok": True}


@router.post("/spot-notes/{note_id}/delete")
def spot_note_delete(note_id: int, admin: models.User = Depends(current_admin),
                     db: Session = Depends(get_db)) -> dict:
    """Endgueltig loeschen (samt Fotodateien) — fuer echte Verstoesse."""
    from .spotnotes import _note_weg
    n = db.get(models.SpotNote, note_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    _note_weg(db, n)
    _log(db, admin, "spot_note_delete", "spot_note", note_id)
    db.commit()
    return {"ok": True}


@router.get("/classification-queue")
def classification_queue(
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    """NUR Widersprüche — Fälle, in denen der Besitzer sagt „war doch Pumpfoiling".

    Jan ausdrücklich (2026-07-27): „im admin-bereich mir aber nur anzeigen wenn der nutzer einspruch
    eingelegt hat, sonst will ich damit nichts zu tun haben." Sessions, die bloß auf die Zuordnung
    durch den Besitzer warten, erscheinen hier also NICHT — die klärt er selbst, und eine Liste, die
    sich von allein leert, erzeugt nur Druck ohne Nutzen.
    Anders als der Besitzer sieht der Admin, WER gemeldet hat und was sie geschrieben haben."""
    rows = (db.query(models.Session)
            .filter(models.Session.deleted.isnot(True),
                    models.Session.needs_classification.is_(True),
                    models.Session.appeal_at.isnot(None))
            .order_by(models.Session.appeal_at.desc())
            .limit(200).all())
    out = []
    for s in rows:
        u = db.get(models.User, s.user_id)
        flags = (db.query(models.SessionFlag, models.User.display_name)
                 .join(models.User, models.User.id == models.SessionFlag.user_id)
                 .filter(models.SessionFlag.session_id == s.id).all())
        ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
        d = _session_brief(db, s, u)
        d.update({
            "sport_class": s.sport_class, "data_quality": s.data_quality,
            "sport_source": s.sport_source,
            "appeal_text": s.appeal_text,
            "appeal_at": s.appeal_at.isoformat() if s.appeal_at else None,
            # Entscheidungshilfe: was sagt der Detektor?
            "detection": getattr(ar, "detection", None),
            "num_runs": getattr(ar, "num_runs", None),
            "max_speed": getattr(ar, "max_speed", None),
            "flags": [{"user_id": f.user_id, "name": name, "note": f.note,
                       "at": f.created_at.isoformat() if f.created_at else None}
                      for f, name in flags],
        })
        out.append(d)
    return out


@router.post("/sessions/{sid}/keep-pumpfoil")
def keep_pumpfoil(
    sid: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """„Doch Pumpfoil" — endgültig. Setzt `pumpfoil_override=True`: das überlebt Reanalysen UND
    sperrt weitere Meldungen (sonst könnten zwei neue Melder die Entscheidung überstimmen)."""
    s = _get_session(db, sid)
    if s.data_quality == "betreiber":     # eigene Messung des Betreibers (REST): bleibt unvergleichbar
        raise HTTPException(status.HTTP_409_CONFLICT, "eigene_messung")
    s.sport_class = "pumpfoil"
    s.data_quality = "ok"
    s.sport_source = "admin"
    from .. import manuell
    manuell.merken(s, "sportart")
    s.needs_classification = False
    s.appeal_text = None
    s.appeal_at = None
    s.pumpfoil_override = True
    _log(db, admin, "keep_pumpfoil", "session", sid, None)
    db.commit()
    try:
        from ..push import send_push, wants
        if wants(db, s.user_id, "analyzed"):
            send_push(db, s.user_id, "Pumpfoil", "Deine Session zählt weiter als Pumpfoil ✓",
                      f"/sessions/{sid}")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}


@router.get("/session-flags")
def session_flags(
    limit: int = 100, _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    """Alle „Sieht nicht nach Pumpfoil aus"-Meldungen, neueste zuerst.

    Seit eine EINZELNE Meldung wirkt (Jan, 2026-07-27), ist das der Missbrauchs-Blick: `by_user`
    sagt, wie viele Meldungen dieser Nutzer INSGESAMT abgegeben hat — ein Serien-Melder fällt damit
    sofort auf, und `flag_blocked` zeigt, ob ihm die Funktion schon entzogen ist."""
    rows = (db.query(models.SessionFlag, models.User, models.Session)
            .join(models.User, models.User.id == models.SessionFlag.user_id)
            .join(models.Session, models.Session.id == models.SessionFlag.session_id)
            # OFFENE zuerst: die Liste ist auf `limit` gedeckelt, und der Admin-Blick soll nie an
            # abgearbeiteten Meldungen hängen bleiben (die PWA klappt sie zusätzlich weg).
            .order_by(models.Session.needs_classification.desc(), models.SessionFlag.id.desc())
            .limit(min(limit, 500)).all())
    counts = dict(db.query(models.SessionFlag.user_id, func.count(models.SessionFlag.id))
                  .group_by(models.SessionFlag.user_id).all())
    out = []
    for f, u, s in rows:
        owner = db.get(models.User, s.user_id)
        out.append({
            "id": f.id, "session_id": s.id, "at": f.created_at.isoformat() if f.created_at else None,
            "note": f.note,
            "by": {"id": u.id, "name": u.display_name, "flags_total": int(counts.get(u.id, 0)),
                   "flag_blocked": bool(getattr(u, "flag_blocked", False))},
            "owner": {"id": s.user_id, "name": owner.display_name if owner else None},
            "sport_class": s.sport_class, "data_quality": s.data_quality,
            "needs_classification": bool(s.needs_classification),
            "appeal_text": s.appeal_text,
        })
    return out


@router.post("/users/{uid}/flag-block")
def set_flag_block(
    uid: int, blocked: bool = True, admin: models.User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Einem Nutzer das Melden entziehen bzw. zurückgeben (Jan: „wenn dann jemand stoert sperren wir
    dem die funktion"). Bestehende Meldungen bleiben stehen — sie können ja berechtigt gewesen sein;
    wer sie loswerden will, klassifiziert die Session oder entscheidet den Widerspruch."""
    u = db.get(models.User, uid)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    u.flag_blocked = bool(blocked)
    _log(db, admin, "flag_block" if blocked else "flag_unblock", "user", uid, None)
    db.commit()
    return {"ok": True, "flag_blocked": bool(u.flag_blocked)}


# =============== Sportart JE NUTZER (docs/sport-classification.md) ===============
# Für Nutzer, die auf die Bitte „bitte richtig zuordnen" nicht reagieren. Vorher musste das in der
# Datenbank passieren. DREI GETRENNTE Aktionen, absichtlich ohne stille Nebenwirkungen:
#   1) Profil-Standard setzen  -> wirkt nur für KÜNFTIGE Sessions (settings_json.default_sport_class)
#   2) offene Aufforderungen auflösen -> wirkt nur auf BESTEHENDE Sessions mit needs_classification
#   3) alle Sessions setzen -> alle BESTEHENDEN Sessions ohne menschliches Urteil, auch die ohne
#      Aufforderung (genau die Lücke von (2): niemand muss gemeldet haben)
# Wer nur (1) klickt, ändert keine einzige bestehende Session; wer nur (2) klickt, ändert den
# Profil-Standard nicht. Alles läuft im Audit-Log mit.

def _open_classification_q(db: Session, uid: int):
    return (db.query(models.Session)
            .filter(models.Session.user_id == uid,
                    models.Session.deleted.isnot(True),
                    models.Session.needs_classification.is_(True)))


# Wer hat die Sportart gesetzt? `sport_source` kennt genau drei Werte (s. models.Session):
# „default" = Voreinstellung aus dem Import (api/ingest.py, niemand hat hingesehen),
# „owner"/„admin" = MENSCHLICHES Urteil. Nur „default" darf eine Massenaktion überschreiben.
_HUMAN_SPORT_SOURCES = ("owner", "admin")


def _unjudged_q(db: Session, uid: int):
    """Sessions dieses Nutzers OHNE menschliches Urteil (und nicht gelöscht) — genau die, die eine
    Massenaktion anfassen darf. NULL wird mitgenommen: Alt-Zeilen aus der Zeit vor der Spalte."""
    return (db.query(models.Session)
            .filter(models.Session.user_id == uid,
                    models.Session.deleted.isnot(True),
                    or_(models.Session.sport_source.is_(None),
                        models.Session.sport_source.notin_(_HUMAN_SPORT_SOURCES))))


def _default_sport(u: models.User) -> str:
    try:
        return str((json.loads(u.settings_json or "{}") or {}).get("default_sport_class")
                   or "pumpfoil")
    except (ValueError, TypeError):
        return "pumpfoil"


def _sport_or_400(payload: dict) -> str:
    """Eine Sportart aus der EINEN Quelle (sessions.SPORTS). Ungültig -> 400, nie ein 500er."""
    from .sessions import SPORTS
    sport = (payload or {}).get("sport")
    if not isinstance(sport, str) or sport not in SPORTS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültige Sportart")
    return sport


@router.get("/user-sport")
def user_sport_list(
    q: str | None = Query(None), limit: int = 20,
    _a: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    """Nutzersuche nach ANZEIGENAME + die Zahlen, die für die Entscheidung zählen: aktueller
    Profil-Standard, Sessions insgesamt, offene Aufforderungen und die Aufteilung nach Urteil
    (ohne menschliches Urteil = würde eine Massenaktion ändern, mit Urteil = bleibt).
    Ohne Suchbegriff: die Nutzer MIT offenen Aufforderungen (die Arbeitsliste), meiste zuerst."""
    U = models.User
    term = (q or "").strip()
    if term:
        rows = (db.query(U)
                .filter(_such_alles(term, [U.display_name]))
                .order_by(U.display_name.asc()).limit(min(max(limit, 1), 50)).all())
    else:
        open_q = (db.query(models.Session.user_id, func.count(models.Session.id).label("n"))
                  .filter(models.Session.deleted.isnot(True),
                          models.Session.needs_classification.is_(True))
                  .group_by(models.Session.user_id).subquery())
        rows = (db.query(U).join(open_q, open_q.c.user_id == U.id)
                .order_by(open_q.c.n.desc()).limit(min(max(limit, 1), 50)).all())
    out = []
    for u in rows:
        nsess = int(db.query(func.count()).select_from(models.Session)
                    .filter(models.Session.user_id == u.id,
                            models.Session.deleted.isnot(True)).scalar() or 0)
        nopen = int(_open_classification_q(db, u.id)
                    .with_entities(func.count(models.Session.id)).scalar() or 0)
        nunjudged = int(_unjudged_q(db, u.id)
                        .with_entities(func.count(models.Session.id)).scalar() or 0)
        out.append({
            "id": u.id, "display_name": u.display_name, "avatar_url": u.avatar_url,
            "default_sport_class": _default_sport(u),
            "sessions": nsess, "open_classifications": nopen,
            # Für den Knopf „alle Sessions setzen": Anzahl VOR dem Klick, getrennt nach Urteil.
            "sessions_unjudged": nunjudged, "sessions_judged": max(nsess - nunjudged, 0),
        })
    return out


@router.post("/users/{uid}/default-sport")
def set_default_sport(
    uid: int, payload: dict = Body(...), admin: models.User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Profil-Standard setzen — NUR der Schlüssel `default_sport_class`, alles andere im
    Einstellungs-JSON bleibt unangetastet. Wirkt für KÜNFTIGE Sessions (s. api/ingest.py)."""
    u = db.get(models.User, uid)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    sport = _sport_or_400(payload)
    try:
        cur = json.loads(u.settings_json or "{}") or {}
    except (ValueError, TypeError):
        cur = {}
    if not isinstance(cur, dict):
        cur = {}
    cur["default_sport_class"] = sport
    u.settings_json = json.dumps(cur)
    _log(db, admin, "user_default_sport", "user", uid, sport)
    db.commit()
    return {"ok": True, "default_sport_class": sport}


@router.post("/users/{uid}/resolve-classification")
def resolve_open_classifications(
    uid: int, payload: dict = Body(...), admin: models.User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Offene Aufforderungen dieses Nutzers auflösen: alle Sessions mit `needs_classification`
    bekommen die gewählte Sportart, das Flag fällt.

    `sport_source = "admin"` — genau wie beim Einzelurteil in sessions.set_classification; es ist ein
    menschliches/administratives Urteil, kein Detektor- und kein Voreinstellungs-Wert ("default").
    `data_quality` wird NICHT angefasst (andere Achse, s. docs/sport-classification.md), und es wird
    keine Reanalyse angestoßen. Bei „pumpfoil" setzt das — wieder wie beim Einzelurteil — zusätzlich
    `pumpfoil_override`, sonst würde eine einzige neue Meldung die Entscheidung sofort aushebeln."""
    u = db.get(models.User, uid)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    sport = _sport_or_400(payload)
    rows = _open_classification_q(db, uid).all()
    for s in rows:
        s.sport_class = sport
        s.sport_source = "admin"
        from .. import manuell
        manuell.merken(s, "sportart")
        s.needs_classification = False
        s.appeal_text = None
        s.appeal_at = None
        if sport == "pumpfoil" and (s.data_quality or "ok") == "ok":
            s.pumpfoil_override = True
    _log(db, admin, "resolve_classification", "user", uid, f"{sport} n={len(rows)}")
    db.commit()
    return {"ok": True, "sport": sport, "resolved": len(rows)}


@router.post("/users/{uid}/set-all-sport")
def set_all_sessions_sport(
    uid: int, payload: dict = Body(...), admin: models.User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """ALLE Sessions dieses Nutzers auf eine Sportart setzen — die dritte Aktion, weil die beiden
    anderen einen ganzen Fall nicht erreichen: „Offene auflösen" fasst nur Sessions mit
    `needs_classification` an, und wer viele hundert falsch geführte Sessions hat, hat oft **null**
    offene Aufforderungen (niemand hat gemeldet). Der Profil-Standard wirkt nur auf KÜNFTIGE
    Sessions. Es blieb also nur Handarbeit je Session bzw. der Griff in die Datenbank.

    ANGEFASST wird ausschließlich, was noch **kein menschliches Urteil** hat
    (`sport_source = "default"`, s. `_unjudged_q`): wer seine Session selbst eingeordnet hat
    („owner") oder wo ein Admin schon entschieden hat („admin"), behält sie. Gelöschte Sessions
    bleiben außen vor.

    Gesetzt wird wie beim Einzelurteil in sessions.set_classification: `sport_source = "admin"`
    (es IST ein administratives Urteil), eine etwaige offene Aufforderung fällt, und bei „pumpfoil"
    zusätzlich `pumpfoil_override` — sonst hebelt eine einzige neue Meldung die Entscheidung aus.
    `data_quality` bleibt unangetastet (andere Achse, s. docs/sport-classification.md), und es wird
    KEINE Reanalyse angestoßen: das hier ändert nur die Klassifikation, nicht die Messung."""
    u = db.get(models.User, uid)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    sport = _sport_or_400(payload)
    total = int(db.query(func.count()).select_from(models.Session)
                .filter(models.Session.user_id == uid,
                        models.Session.deleted.isnot(True)).scalar() or 0)
    rows = _unjudged_q(db, uid).all()
    for s in rows:
        s.sport_class = sport
        s.sport_source = "admin"
        from .. import manuell
        manuell.merken(s, "sportart")
        s.needs_classification = False
        s.appeal_text = None
        s.appeal_at = None
        if sport == "pumpfoil" and (s.data_quality or "ok") == "ok":
            s.pumpfoil_override = True
    _log(db, admin, "user_set_all_sport", "user", uid,
         f"{sport} n={len(rows)} kept={max(total - len(rows), 0)}")
    db.commit()
    return {"ok": True, "sport": sport, "changed": len(rows),
            "skipped": max(total - len(rows), 0), "sessions": total}


# ------------------------------------------------------ Sportart-Regel (Gegenprobe) ----
# Regel ohne KI (analysis/sportregel.py) gegen die aktuelle Einordnung. Die Liste AENDERT NICHTS.
# Angewandt wird nur per Knopf, und dann ueber den Auto-Weg: sport_source „auto" + Begruendung,
# damit der Besitzer in der Session sieht, dass automatisch eingeordnet wurde, und es mit einem
# Klick ueberstimmt (Jan, 06.10.2026: „transparent den usern gegenueber … manuelles zuordnen soll
# das automatisch immer ueberschreiben koennen und als manual markiert bleiben"). Ein Urteil des
# Besitzers (owner) wird nie ueberschrieben.

def _sportregel_stimmen(db: Session) -> dict:
    """{spot_id: {user_id: gruppe}} aus label-tauglichen Urteilen — EIN Abfrage-Durchgang statt je
    Session (Definition wie sportregel.spot_stimmen)."""
    from sqlalchemy import text
    from ..analysis.sportregel import GRUPPE
    je: dict = {}
    for sp, u, k, n in db.execute(text(
            "SELECT spot_id, user_id, sport_class, count(*) FROM sessions "
            "WHERE spot_id IS NOT NULL AND NOT coalesce(deleted, false) "
            "AND coalesce(data_quality, 'ok') = 'ok' "
            "AND (sport_source IN ('admin', 'owner') OR (sport_class = 'pumpfoil' AND sport_source = 'default')) "
            "GROUP BY 1, 2, 3")).fetchall():
        g = GRUPPE.get(k)
        if g:
            je.setdefault(sp, {}).setdefault(u, {}).setdefault(g, 0)
            je[sp][u][g] += n
    return {sp: {u: max(c, key=c.get) for u, c in us.items()} for sp, us in je.items()}


def _sportregel_vorschlag(gruppe: str, datei_sport: str | None) -> str:
    """Sportart zum Gruppen-Urteil. Kite gegen Wing trennt die Regel nicht -> Uhr-Tag als Vorschlag,
    der Admin kann beim Anwenden umstellen."""
    if gruppe == "welle":
        return "surf_wave"
    if gruppe == "wind":
        return "kitefoil" if (datei_sport or "").lower() == "kitesurfing" else "wingfoil"
    return "pumpfoil"


@router.get("/sportregel")
def sportregel_liste(
    limit: int = Query(300, ge=1, le=2000),
    admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Sessions, bei denen die Regel eine andere GRUPPE (Pump/Wind/Welle) sieht als die aktuelle
    Sportart. Besitzer-Urteile stehen mit drin (Information), sind aber nicht anwendbar."""
    from sqlalchemy import text
    from ..analysis.sportregel import GRUPPE, VERSION, regel
    stimmen = _sportregel_stimmen(db)
    rows = db.execute(text(
        "SELECT s.id, s.user_id, s.spot_id, s.sport_class, s.sport_source, s.sport, s.place_name, "
        "s.started_at, u.display_name, r.metrics_json::json -> 'sportregel' "
        "FROM sessions s JOIN analysis_results r ON r.session_id = s.id "
        "LEFT JOIN users u ON u.id = s.user_id "
        "WHERE NOT coalesce(s.deleted, false) AND coalesce(s.data_quality, 'ok') = 'ok' "
        "AND s.sport_class IN ('pumpfoil', 'wingfoil', 'kitefoil', 'parawing', 'surf_wave') "
        "AND r.metrics_json LIKE '%\"sportregel\"%'")).fetchall()
    geprueft, abw = 0, []
    for sid, uid, spot, klasse, quelle, datei, ort, start, name, m in rows:
        if not m or (m.get("laeufe") or 0) < 3:
            continue
        geprueft += 1
        andere = [g for u, g in stimmen.get(spot, {}).items() if u != uid]
        g = regel(m, andere)
        if g == GRUPPE.get(klasse):
            continue
        abw.append({
            "session_id": sid, "started_at": start.isoformat() if start else None, "name": name,
            "ort": ort, "sport_class": klasse, "sport_source": quelle, "datei_sport": datei,
            "urteil": g, "vorschlag": _sportregel_vorschlag(g, datei),
            "anwendbar": quelle != "owner",
            "merkmale": {k: m.get(k) for k in ("tempo_med", "dauer_med", "anteil_foil", "flaeche_km",
                                                "kueste_km", "zw_weg_m", "zw_kmh", "laeufe")},
            "spot_andere": len(andere), "spot_pump": andere.count("pump"),
        })
    # Zuerst, was niemand je angesehen hat (Standard), dann Automatik, dann Admin, Besitzer zuletzt.
    rang = {"default": 0, "auto": 1, "admin": 2, "owner": 3}
    abw.sort(key=lambda x: (rang.get(x["sport_source"] or "default", 0), -(x["session_id"])))
    return {"version": VERSION, "geprueft": geprueft, "abweichend": len(abw), "items": abw[:limit]}


@router.post("/sportregel/{sid}/anwenden")
def sportregel_anwenden(
    sid: int, body: dict = Body(...),
    admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Regel-Urteil anwenden — als AUTOMATISCHE Einordnung mit Begruendung, die der Besitzer sieht
    und mit einem Klick ueberstimmt. Nie gegen ein Besitzer-Urteil."""
    from ..analysis.sportregel import GRUPPE, VERSION, grund_text, regel
    from .sessions import SPORTS, ClassifyIn, set_classification
    s = db.get(models.Session, sid)
    if s is None or s.deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session nicht gefunden")
    if s.sport_source == "owner":
        raise HTTPException(status.HTTP_409_CONFLICT, "Der Besitzer hat selbst eingeordnet")
    sport = (body or {}).get("sport")
    if sport not in SPORTS or sport not in GRUPPE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sportart fehlt oder passt nicht zur Regel")
    r = db.query(models.AnalysisResult).filter_by(session_id=sid).first()
    m = (json.loads(r.metrics_json or "{}") if r else {}).get("sportregel")
    if not m:
        raise HTTPException(status.HTTP_409_CONFLICT, "Keine Regel-Merkmale — Session erst neu analysieren")
    andere = [g for u, g in _sportregel_stimmen(db).get(s.spot_id, {}).items() if u != s.user_id]
    gruppe = regel(m, andere)
    if GRUPPE[sport] != gruppe:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Die Regel sagt {gruppe}, nicht {GRUPPE[sport]}")
    vorher_override = s.pumpfoil_override
    set_classification(sid, ClassifyIn(sport=sport), user=admin, db=db)
    s = db.get(models.Session, sid)
    # Auto-Weg: Besitzer sieht „automatisch eingeordnet als …" und ueberstimmt mit einem Klick.
    # Bewusst KEIN Feld `merkmale`: die Apps bauen daraus die Begruendung der alten Langlauf-Erkennung
    # („ein Pumplauf dauert 27 s"), die hier falsch waere — ohne das Feld zeigen sie nur die Kopfzeile.
    s.sport_source = "auto"
    s.needs_classification = False
    s.pumpfoil_override = vorher_override   # ein Regel-Urteil ist keine Admin-Sperre gegen Meldungen
    s.sport_auto_json = json.dumps({
        "sport_class": sport, "hinweis": f"regel.{gruppe}", "grund": grund_text(gruppe, m),
        "regel": {k: m.get(k) for k in ("tempo_med", "dauer_med", "anteil_foil", "flaeche_km",
                                         "kueste_km", "zw_weg_m", "zw_kmh", "laeufe")},
        "version": VERSION,
    }, ensure_ascii=False)
    s.updated_at = datetime.now(timezone.utc)
    _log(db, admin, "sportregel_anwenden", "session", sid, f"{sport} ({gruppe}, {VERSION})")
    db.commit()
    return {"ok": True, "sport_class": s.sport_class, "sport_source": s.sport_source}


# Demo-Modus (nur PWA, nur Admin; web/src/lib/demoNames.ts): gruene Spots + „gerade am Pumpen"
# als Wiederholung eines vergangenen Zeitpunkts (Jan, 20.10.2026). Standard ist der bisher
# vollste Moment: So 04.10.2026 13:05 UTC, 26-27 Spots / ~30 Fahrer gleichzeitig (ausgezaehlt
# am 20.10. in 5-min-Schritten ueber alle Sessions mit Spot und Endzeit).
DEMO_AKTIV_START = "2026-10-04T13:05:00+00:00"
DEMO_AKTIV_DAUER_MIN = 40


@router.get("/demo-aktiv")
def demo_aktiv(t: str | None = None, _a: models.User = Depends(current_admin),
               db: Session = Depends(get_db)) -> dict:
    from datetime import datetime, timezone
    from .devices import aktive_spots_um
    try:
        zeit = datetime.fromisoformat(t or DEMO_AKTIV_START)
    except ValueError:
        raise HTTPException(400, "t: ISO-Zeitpunkt")
    if zeit.tzinfo is None:
        zeit = zeit.replace(tzinfo=timezone.utc)
    if zeit > datetime.now(timezone.utc):
        raise HTTPException(400, "t liegt in der Zukunft")
    d = aktive_spots_um(db, zeit)
    # Dazu zwei echte Freunde des Admins „gerade am Pumpen" (Jan, 20.10.2026: „nimm halt meine echten
    # freunde und lass in den daten 2 davon gerade irgendwo zusaetzlich am pumpen sein") — an zwei
    # der in der Wiederholung gruenen Spots. Die Namen ersetzt der Demo-Modus im Browser.
    from ..freunde import freund_ids
    ziele = (d["spots"] or d["area"])[:2]
    freunde = []
    for uid, sid in zip(sorted(freund_ids(db, _a.id)), ziele * 2):
        u, sp = db.get(models.User, uid), db.get(models.Spot, sid)
        if u is not None and sp is not None:
            freunde.append({"user_id": uid, "name": u.display_name, "avatar_url": u.avatar_url,
                            "spot_id": sid, "spot": sp.name})
        if len(freunde) == 2:
            break
    return {**d, "t": zeit.isoformat(), "friends": [], "freunde": freunde}
