"""Garmin-Connect-Daten nicht an fremde Betreiber — stattdessen die eigene Aufnahme derselben Fahrt (09.12.2026).

Anlass: Garmin Connect Developer Program Agreement Rev H, 5.2(o)/4.1 (docs/federation/GARMIN-REGELN.md): Daten, die ueber
die Garmin-Connect-API kommen, duerfen ohne schriftliche Genehmigung von Garmin nicht an Plattformen Dritter gehen — das
sind die Knoten anderer Betreiber. Jan, 09.12.2026: „die sperre fuer garmin connect sessions sollte dann (wenn vorhanden)
auf die schlechtere aufnahme umschalten … und daraus die fed-daten berechnen"; „muss natuerlich beides rechnen und
speichern … die lokalen leaderboards machen wir dann mit der besseren aufnahme, das fed-weite performance-board aber nur
mit der version die auch geteilt werden darf, und bei events genauso"; „per globalem umschalter aktiviert, und dann
sobald wir eine erlaubnis von garmin haben easy ausschaltbar … ohne dass dann nochmal neue app-releases noetig werden".

Schalter: `FED_GARMIN_NUR_EIGENE=1` in server/.env (schalter.py-Muster, Neustart). Aus = alles wie vorher.

Begriffe:
* **aus Garmin Connect**: `session_uuid` beginnt mit `garmin-`, oder die Session ist daraus geteilt (`split_from`, auch
  ueber mehrere Stufen) oder zusammengefuehrt (eine Quelle mit `merged_into` = diese Session beginnt mit `garmin-`).
  Von Hand hochgeladene FIT-Dateien (`fit-…`) sind die eigene Datei des Fahrers und zaehlen NICHT dazu (Jan 09.12.).
* **teilbare Fassung**: fuer eine Session aus Garmin Connect die eigene Aufnahme derselben Fahrt, die beim Verknuepfen
  in ihr aufgegangen ist (`merged_into` = Session, uuid nicht `garmin-`, mit Auswertung). Gibt es keine, ist die Session
  im Netz nicht teilbar. Fuer alle anderen Sessions die Session selbst.

Die eigene Aufnahme ist ausgeblendet (`deleted`, `merged_into`); ihre Auswertung haelt `nachziehen()` auf dem Stand der
sichtbaren Session (Zuschnitt, Sportart, Ausruestung, aussortierte Laeufe von Hand werden vorher uebernommen).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session as DbSession

from . import models, schalter

log = logging.getLogger(__name__)

PRAEFIX_GARMIN = "garmin-"
MAX_TIEFE = 6           # split_from-Kette (geteilt aus geteilt …)


def an() -> bool:
    return schalter._an("FED_GARMIN_NUR_EIGENE")


def _uuid_garmin(uuid: str | None) -> bool:
    return (uuid or "").startswith(PRAEFIX_GARMIN)


def aus_garmin_connect(db: DbSession, s: models.Session) -> bool:
    """Stammt die Session (auch ueber Teilen/Zusammenfuehren) aus Garmin Connect?"""
    S = models.Session
    gesehen: set[int] = set()
    x = s
    for _ in range(MAX_TIEFE):
        if x is None or x.id in gesehen:
            return False
        gesehen.add(x.id)
        if _uuid_garmin(x.session_uuid):
            return True
        if (x.session_uuid or "").startswith("merge-"):
            quellen = db.query(S.session_uuid, S.split_from).filter(S.merged_into == x.id).all()
            if any(_uuid_garmin(u) for u, _ in quellen):
                return True
        if not x.split_from:
            return False
        x = db.get(S, x.split_from)
    return False


def eigene_aufnahme(db: DbSession, s: models.Session) -> models.Session | None:
    """Die eigene (nicht aus Garmin Connect stammende) Aufnahme, die in dieser Session aufgegangen ist — mit Auswertung."""
    S, AR = models.Session, models.AnalysisResult
    kandidaten = (db.query(S).join(AR, AR.session_id == S.id)
                  .filter(S.merged_into == s.id, S.user_id == s.user_id)
                  .order_by(S.id.desc()).all())
    for e in kandidaten:
        u = e.session_uuid or ""
        if not _uuid_garmin(u) and not u.startswith("merge-") and not u.startswith("split-"):
            return e
    return None


def teilbar(db: DbSession, s: models.Session) -> tuple[models.Session, models.AnalysisResult] | None:
    """(Session, Auswertung), aus denen die Netz-Daten dieser Session kommen; None = darf nicht ins Netz.
    Schalter aus oder Session nicht aus Garmin Connect: die Session selbst."""
    AR = models.AnalysisResult
    if not an() or not aus_garmin_connect(db, s):
        ar = db.query(AR).filter_by(session_id=s.id).first()
        return (s, ar) if ar is not None else None
    e = eigene_aufnahme(db, s) if _uuid_garmin(s.session_uuid) else None
    if e is None:
        return None
    ar = db.query(AR).filter_by(session_id=e.id).first()
    return (e, ar) if ar is not None else None


def ersatz_je_session(db: DbSession, sessions: list[models.Session]) -> dict[int, int | None]:
    """Fuer viele Sessions auf einmal: {sichtbare id: id der teilbaren Fassung oder None}, NUR fuer die aus Garmin
    Connect (alle anderen fehlen im Ergebnis = unveraendert). Leer bei ausgeschaltetem Schalter."""
    if not an() or not sessions:
        return {}
    S, AR = models.Session, models.AnalysisResult
    betroffen = [s for s in sessions if aus_garmin_connect(db, s)]
    if not betroffen:
        return {}
    gids = [s.id for s in betroffen if _uuid_garmin(s.session_uuid)]
    eigene: dict[int, int] = {}
    if gids:
        for eid, ziel, uuid in (db.query(S.id, S.merged_into, S.session_uuid).join(AR, AR.session_id == S.id)
                                .filter(S.merged_into.in_(gids)).order_by(S.id.desc()).all()):
            u = uuid or ""
            if ziel not in eigene and not _uuid_garmin(u) and not u.startswith(("merge-", "split-")):
                eigene[ziel] = eid
    return {s.id: eigene.get(s.id) for s in betroffen}


def nachziehen(db: DbSession, g: models.Session, rechnen: bool = True) -> models.Session | None:
    """Die eigene Aufnahme einer Garmin-Connect-Session auf deren Stand bringen (Einstellungen von Hand) und neu
    auswerten. Ruft der Abgleich-Takt ueber faellige_nachziehen(), sobald die sichtbare Session neuer gerechnet ist; tut nichts
    bei ausgeschaltetem Schalter."""
    if not an() or not _uuid_garmin(g.session_uuid):
        return None
    e = eigene_aufnahme(db, g)
    if e is None:
        return None
    from . import manuell
    try:
        manuell.uebernehmen(g, e)
        for feld in ("sport_class", "sport", "foil_id", "stab_id", "board_id", "mast_len_cm", "placement",
                     "ort_sichtbarkeit", "spot_id", "place_name", "place_lat", "place_lon"):
            if hasattr(g, feld) and hasattr(e, feld):
                setattr(e, feld, getattr(g, feld))
        db.commit()
        if rechnen:
            from .analysis import run_analysis
            run_analysis(db, e)
    except Exception as exc:  # noqa: BLE001 — die sichtbare Session darf daran nie scheitern
        db.rollback()
        log.warning("garmin_teilbar: eigene Aufnahme #%s zu #%s nicht nachgezogen: %s", e.id, g.id, exc)
    return e


def paare_ersetzen(db: DbSession, paare: list, optionen: list | None = None) -> list[tuple]:
    """[(Session, Auswertung)] -> [(sichtbare Session, Session der Zahlen, Auswertung der Zahlen)]; Sessions aus Garmin
    Connect ohne teilbare Fassung fallen weg. `optionen`: Lade-Optionen fuer die Auswertungen der eigenen Aufnahmen
    (z. B. dieselben `defer` wie beim Aufrufer). Schalter aus: unveraendert (s, s, ar)."""
    ersatz = ersatz_je_session(db, [s for s, _ in paare])
    if not ersatz:
        return [(s, s, ar) for s, ar in paare]
    S, AR = models.Session, models.AnalysisResult
    eids = [e for e in ersatz.values() if e]
    ar_e = ({a.session_id: a for a in db.query(AR).options(*(optionen or [])).filter(AR.session_id.in_(eids))}
            if eids else {})
    s_e = {x.id: x for x in db.query(S).filter(S.id.in_(eids))} if eids else {}
    out = []
    for s, ar in paare:
        if s.id not in ersatz:
            out.append((s, s, ar))
        elif (eid := ersatz[s.id]) and eid in ar_e and eid in s_e:
            out.append((s, s_e[eid], ar_e[eid]))
    return out


def ziel_von_eigener(db: DbSession, e: models.Session) -> models.Session | None:
    """Fuer eine ausgeblendete eigene Aufnahme: die sichtbare Garmin-Connect-Session, in der sie aufgegangen ist."""
    if not e.merged_into or _uuid_garmin(e.session_uuid):
        return None
    g = db.get(models.Session, e.merged_into)
    return g if g is not None and not g.deleted and _uuid_garmin(g.session_uuid) else None


def netzweit_ersetzen(db: DbSession, sessions_query) -> tuple[set[int], list[int]]:
    """Fuer netzweite Wertungen (Performance-Board, federationsweite Events): aus einer Abfrage sichtbarer Sessions die
    aus Garmin Connect herausnehmen und die ids ihrer teilbaren Fassungen liefern -> (raus, eigene). Schalter aus: leer.
    Vorfilter in SQL (nur Kandidaten mit garmin-/merge-Kennung oder split_from), dann wie ersatz_je_session."""
    if not an():
        return set(), []
    from sqlalchemy import or_
    S = models.Session
    kand = sessions_query.filter(or_(S.session_uuid.like("garmin-%"), S.session_uuid.like("merge-%"),
                                     S.split_from.isnot(None))).all()
    ersatz = ersatz_je_session(db, kand)
    return set(ersatz), [e for e in ersatz.values() if e]


def faellige_nachziehen(db: DbSession, max_n: int = 5) -> int:
    """Abgleich-Takt (federation/sync.py): eigene Aufnahmen nachrechnen, deren Auswertung aelter ist als die ihrer
    Garmin-Connect-Session (die wurde seither neu gerechnet, z. B. nach einer Einstellung von Hand). Bewusst NICHT als
    Haken in run_analysis: Dateien unter analysis/ aendern den Fingerabdruck der Auswertungs-Fassung (09.12.2026)."""
    if not an():
        return 0
    from sqlalchemy import text
    zeilen = db.execute(text(
        "SELECT g.id FROM sessions g JOIN analysis_results ag ON ag.session_id = g.id "
        "JOIN sessions e ON e.merged_into = g.id JOIN analysis_results ae ON ae.session_id = e.id "
        "WHERE g.session_uuid LIKE 'garmin-%' AND g.deleted = false AND e.session_uuid NOT LIKE 'garmin-%' "
        "AND e.session_uuid NOT LIKE 'merge-%' AND e.session_uuid NOT LIKE 'split-%' AND ae.created_at < ag.created_at "
        # 22.12.2026: created_at aendert sich beim Neurechnen mit gleichem Ergebnis NICHT -> dieselben fuenf Sessions liefen
        # in jedem Takt (alle 20 s) erneut, die uebrigen kamen nie dran. Erledigt = nach der Garmin-Auswertung angefasst.
        "AND coalesce(e.updated_at, e.created_at) < ag.created_at "
        "ORDER BY g.id DESC LIMIT :n"), {"n": max_n}).all()
    n = 0
    for (gid,) in zeilen:
        g = db.get(models.Session, gid)
        e = nachziehen(db, g) if g is not None else None
        if e is not None:
            e.updated_at = datetime.now(timezone.utc)      # auch nach einem Fehler: sonst haengt der Takt an dieser Session
            db.commit()
            n += 1
    return n
