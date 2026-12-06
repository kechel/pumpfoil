"""Stichtag je Verbindung: ab welchem Tag Sessions ausgetauscht werden (30.11.2026).

Jan, 29./30.11.2026: „nicht alle sessions auch rueckwirkend an neue nodes ausliefern, sondern ab beitrittsdatum und nur
manuell / falls gewuenscht ein anderes datum" — „das sollte aehnlich wie die stufe sein … genau umgekehrt das spaetere
datum mit dem beide nodes einverstanden sind" — „alle sessions sofort synchronisieren sobald beide ein datum bestaetigt
haben beginnend mit dem neueren der beiden stichtage rueckwirkend oder halt erst in zukunft", „es zaehlt das datum an
dem der fahrer auf dem wasser war", „das datum ist je node-link getrennt einstellbar".

Regeln:
- Jede Seite traegt fuer den Partner `ausliefern_ab` ein (Standard: Tag des Anlegens = Beitritt; im Admin aenderbar,
  auch rueckwirkend). Die Gegenseite lernen wir signiert aus /fed/v1/netz (`ab_gegen`, nur unser eigener Eintrag) und
  der Empfaenger nennt seinen Tag bei jedem /fed/v1/changes (`ab=`) — so gilt eine Aenderung ohne 10-min-Verzug.
- Wirksam ist das SPAETERE der beiden Daten. Fehlt eines (noch nicht beidseitig bestaetigt): keine Sessions.
- Gezaehlt wird der Beginn der Session (UTC-Tag des Starts) — nicht Hochladen oder Analyse.
- Betroffen sind Sessions (Stufe 1 und Stufe 2: `session`, `details`). Fahrer, Namen, Spots, Teams, Events und
  Loeschmarken laufen unabhaengig davon (Loeschungen muessen immer ankommen).
- Spaeter geschoben: der Empfaenger loescht selbst, was davor liegt (wie eine gesenkte Stufe, grenzen.py).
  Frueher geschoben bzw. erstmals bestaetigt: Abgleich mit diesem Partner ab Anfang (Cursor 0) — der Sender liefert
  dann alles ab dem neuen Tag nach.
- Relay bleibt dumm: es reicht weiter, ohne hinzusehen. Ablegen tut der Empfaenger nur, was fuer die Heimat gilt: ist
  sie direkter Partner, ihr Verbindungs-Tag; sonst (nur ueber Relay bekannt) der eigene Tag fuer sie, falls gesetzt.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

SESSION_ARTEN = ("session", "details")


def heute() -> date:
    return datetime.now(timezone.utc).date()


def als_tag(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def wirksam(p, gegen: date | None = None) -> tuple[bool, date | None]:
    """(erlaubt, ab): erlaubt=False -> gar keine Sessions; ab=None -> ohne Grenze (nur Relay-Herkunft ohne eigenen Tag).
    `gegen`: Tag, den der Empfaenger in der Anfrage nennt (sonst der gelernte `ab_gegen`)."""
    eigen = als_tag(getattr(p, "ausliefern_ab", None))
    if getattr(p, "nur_relay", False):
        return True, eigen
    g = gegen or als_tag(getattr(p, "ab_gegen", None))
    if eigen is None or g is None:
        return False, None
    return True, max(eigen, g)


def session_ok(p, start) -> bool:
    """Darf eine Session mit diesem Start zwischen uns und p (Heimat) liegen? Ohne Start (kommt bei echten Sessions
    nicht vor) nicht gefiltert — wie im Feed (tag NULL)."""
    erlaubt, ab = wirksam(p)
    if not erlaubt:
        return False
    t = als_tag(start)
    return ab is None or t is None or t >= ab


def feed_bedingung(p, gegen: date | None):
    """SQL-Bedingung fuer fed_aenderung im Feed an p: Session-Eintraege (`session`, `details`) nur ab dem wirksamen Tag
    (Spalte `tag` = Beginn der Session, beim Schreiben gesetzt; NULL wird nicht gefiltert). Loeschmarken immer."""
    from sqlalchemy import or_
    from .modelle import FedAenderung
    erlaubt, ab = wirksam(p, gegen)
    keine_session = FedAenderung.art.notin_(SESSION_ARTEN)
    if not erlaubt:
        return keine_session
    if ab is None:
        return None
    grenze = datetime(ab.year, ab.month, ab.day, tzinfo=timezone.utc)
    return or_(keine_session, FedAenderung.tag.is_(None), FedAenderung.tag >= grenze)


def _tag_setzen(mapper, connection, ziel) -> None:
    """before_insert auf fed_aenderung: `tag` aus dem Start der Session (session: aus den Daten; details: aus dem
    letzten session-Eintrag mit demselben Schluessel bzw. der Stufe-1-Ausgabe)."""
    if ziel.tag is not None or ziel.art not in SESSION_ARTEN:
        return
    import json
    start = None
    if ziel.daten_json:
        try:
            start = (json.loads(ziel.daten_json) or {}).get("start")
        except ValueError:
            start = None
    if start is None and ziel.art == "details":
        from sqlalchemy import text
        start = connection.execute(text(
            "SELECT tag FROM fed_aenderung WHERE art = 'session' AND schluessel = :k AND tag IS NOT NULL "
            "ORDER BY id DESC LIMIT 1"), {"k": ziel.schluessel}).scalar()
    if isinstance(start, datetime):
        ziel.tag = start
        return
    if start:
        try:
            t = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
            ziel.tag = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except ValueError:
            pass


def _einhaengen() -> None:
    from sqlalchemy import event
    from .modelle import FedAenderung
    if not event.contains(FedAenderung, "before_insert", _tag_setzen):
        event.listen(FedAenderung, "before_insert", _tag_setzen)


def pruefen(db: Session, p) -> list[str]:
    """Nach jeder Aenderung eines der beiden Tage: Folgen beim EMPFAENGER ziehen (Aufrufer committet)."""
    from .modelle import FedFremdSession
    from .reihenfolge import FedBelegStand
    folgen: list[str] = []
    erlaubt, ab = wirksam(p)
    neu = ab if erlaubt else None
    neu_erlaubt = erlaubt
    alt_erlaubt = bool(getattr(p, "ab_genutzt_erlaubt", False))
    alt = als_tag(getattr(p, "ab_genutzt", None))
    if (neu_erlaubt, neu) == (alt_erlaubt, alt):
        return folgen
    q = db.query(FedFremdSession).filter(FedFremdSession.partner_id == p.id)
    if not neu_erlaubt:
        n = q.delete(synchronize_session=False)
        folgen.append(f"{n} Sessions von {p.instanz} entfernt (Stichtag nicht beidseitig bestaetigt)")
    elif neu is not None:
        grenze = datetime(neu.year, neu.month, neu.day, tzinfo=timezone.utc)
        n = q.filter((FedFremdSession.started_at < grenze) | FedFremdSession.started_at.is_(None)).delete(synchronize_session=False)
        if n:
            folgen.append(f"{n} Sessions von {p.instanz} vor {neu} entfernt")
    weiter = neu_erlaubt and (not alt_erlaubt or (alt is not None and (neu is None or neu < alt)))
    if weiter:
        # wie sportarten.py: Reihenfolge-Stand verworfener Sessions weg, sonst gilt derselbe Beleg als „schon bekannt"
        bekannt = {u for (u,) in db.query(FedFremdSession.session_uuid).filter(FedFremdSession.partner_id == p.id)}
        m = 0
        for st in db.query(FedBelegStand).filter(FedBelegStand.familie == "session", FedBelegStand.herkunft == p.instanz):
            if st.schluessel not in bekannt:
                db.delete(st)
                m += 1
        p.cursor = 0
        if getattr(p, "nur_relay", False):
            from .modelle import FedPartner
            for q2 in db.query(FedPartner).filter(FedPartner.nur_relay.is_(False)):
                q2.relay_cursor = 0
        folgen.append(f"Abgleich mit {p.instanz} ab Anfang (Stichtag {neu or 'ohne'}; {m} Reihenfolge-Eintraege zurueckgesetzt)")
    p.ab_genutzt, p.ab_genutzt_erlaubt = neu, neu_erlaubt
    for f in folgen:
        log.info("Federation Stichtag: %s", f)
    return folgen
