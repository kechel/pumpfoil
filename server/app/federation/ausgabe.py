"""Aenderungs-Log dieser Instanz (Stufe 1 + 2) und der Abruf-Feed fuer die Partner.

Was je Stufe hineinkommt, steht in stufe1.py und stufe2.py; hier nur der gemeinsame Lauf (erst 1, dann 2, eine Sperre,
ein Commit) und die Auslieferung: Stufe-1-Eintraege an alle Partner, Stufe-2-Eintraege nur an ihren Partner, alles in
seq-Reihenfolge. Das Log entsteht aus dem Vergleich mit dem zuletzt weitergegebenen Stand (fed_ausgabe) — dadurch
braucht der oeffentliche Code keine Haken, und jede Art des Verschwindens kommt als Loeschmarke an.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import konfig
from .modelle import FedAenderung, FedAusgabe

log = logging.getLogger(__name__)
_sperre = threading.Lock()


def _hash(d: dict) -> str:
    return hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()


def _voll_noetig(db: Session) -> bool:
    """Alter Vollabgleich in EINEM Durchgang nur noch fuer Altbestand: Eintraege ohne nutzer_id (vor Sync-Architektur
    Schritt 2) lassen sich keinem Fahrer zuordnen, ihre Loeschungen faende der portionierte Weg nicht."""
    return db.query(FedAusgabe.id).filter(FedAusgabe.nutzer_id.is_(None),
                                         FedAusgabe.art.in_(("session", "nutzer", "details"))).first() is not None


def alle_markieren(db: Session) -> int:
    """Vollabgleich in Stuecken (12.11.2026): alle Fahrer — mit Konto ODER mit frueherer Ausgabe (auch inzwischen
    geloeschte) — in die Warteschlange. Der normale Takt arbeitet sie dann portioniert ab (geaendert.holen, max. 2000
    Sessions je Takt); Speicher je Takt bleibt damit unabhaengig vom Bestand.

    Seit 10.12.2026 (Jan: „es haben doch nur wenige bisher freigegeben, muessten da nicht 90% uebersprungen werden?")
    nur noch, wer ueberhaupt etwas ins Netz geben kann: Konten mit Ja (fed_global), Konten mit einer Freigabe je Partner
    (fed_freigabe, Bloecke ohne Ranglisten-Ja in Stufe 2) und alle mit frueherer Ausgabe (fuer Loeschmarken nach einem
    Widerruf). Vorher kamen alle Konten in die Warteschlange; die ohne Ja verbrauchten das Session-Budget je Takt
    (geaendert.holen zaehlt ALLE Sessions eines Fahrers) und fielen erst in stufe1.aktueller_stand heraus. Wer spaeter
    zustimmt, wird ohnehin ueber die Trigger in fed_geaendert vorgemerkt."""
    from sqlalchemy import text
    from .jugend import ohne_ja_ids
    from .. import models
    from .modelle import FedFreigabe
    alle = {uid for (uid,) in db.query(models.User.id)}
    ids = (alle - ohne_ja_ids(db)) | {uid for (uid,) in db.query(FedFreigabe.user_id).distinct()}
    ids |= {uid for (uid,) in db.query(FedAusgabe.nutzer_id).filter(FedAusgabe.nutzer_id.isnot(None)).distinct()}
    ids.discard(0)
    if not ids:
        return 0
    r = db.execute(text("""
        INSERT INTO fed_geaendert (user_id, at) SELECT x, now() FROM unnest(CAST(:ids AS integer[])) AS x
        ON CONFLICT (user_id) DO NOTHING"""), {"ids": sorted(ids)})
    return r.rowcount or 0


def aktualisieren(db: Session, voll: bool = False, max_nutzer: int = 500, max_sessions: int = 2000) -> int:
    """Aenderungs-Log nachziehen: erst Stufe 1, dann Stufe 2 (ein Commit). Gibt die Zahl der neuen Eintraege zurueck.
    Vollabgleich (`voll`, erster Lauf, Marke 0) heisst seit 12.11.2026 abends: alle Fahrer markieren und portioniert
    abarbeiten — nie mehr alles in einem Takt (Lasttest: 25 000 Sessions = 677 MB in einem Durchgang).
    Die Reihenfolge der seq-Nummern ist die Reihenfolge, in der der Partner einspielt.

    Sync-Architektur Schritt 2 (12.11.2026): verglichen werden nur die Fahrer,
    die die Trigger in fed_geaendert markiert haben (hoechstens max_nutzer je Takt, der Rest im naechsten). Vollabgleich
    nur ohne gueltigen Ausgangsstand, auf Anforderung (`voll`) oder bei Marke 0 (Partner-Aenderung). Nur EIN Prozess
    rechnet: Postgres-Advisory-Lock (vorher rechneten Abgleich-Takt und Webserver gleichzeitig -> UniqueViolation)."""
    from sqlalchemy import text
    from . import geaendert, stufe1, stufe2
    from datetime import datetime as _dt, timezone as _tz
    beginn = _dt.now(_tz.utc)                               # Stand-Meldung: alles bis hierhin ist danach im Log
    with _sperre:
        if not db.execute(text("select pg_try_advisory_xact_lock(hashtext('fed_ausgabe'))")).scalar():
            db.rollback()
            return 0                                        # rechnet gerade ein anderer Prozess
        gewechselt = _schluessel_gewechselt()               # immer pruefen (merkt den Schluessel auch bei voll)
        if voll or gewechselt or not db.query(FedAusgabe.id).filter_by(stufe=1).first():
            _kurz(alle_markieren)                           # Vollabgleich = alle markieren, portioniert abarbeiten
        marken = _entnehmen(max_nutzer, max_sessions)
        if 0 in marken:                                     # Marke 0 (Partner-Aenderung, Admin-Knopf): ebenso
            _kurz(alle_markieren)
            marken = _entnehmen(max_nutzer, max_sessions)
        try:
            nur = None if _voll_noetig(db) else set(marken)
            if nur is not None and not nur:
                # nichts markiert: nur die kleinen, bestandsunabhaengigen Staende (Spots, Teams, Namen) — Stufe 1 ohne Sessions
                n1, sessions = stufe1.ausgeben(db, _hash, nur_nutzer=set())
                n2 = 0
            else:
                n1, sessions = stufe1.ausgeben(db, _hash, nur_nutzer=nur)
                n2 = stufe2.ausgeben(db, sessions, _hash, nur_nutzer=nur)
            db.commit()
        except Exception:
            db.rollback()
            _zurueck(marken)                                # nichts verloren: im naechsten Takt wieder dran
            raise
        if n1 or n2:
            log.info("Federation: %d neue Aenderungen im Log (Stufe 1: %d, Stufe 2: %d, %s)", n1 + n2, n1, n2,
                     "voll" if nur is None else f"{len(nur)} Fahrer")
        try:
            if not geaendert.anzahl(db):                     # nichts mehr vorgemerkt -> bis `beginn` vollstaendig
                stand_setzen(beginn)
        except Exception:  # noqa: BLE001 — die Meldung ist Beiwerk
            log.exception("Federation: Stand-Meldung")
        return n1 + n2


# ------------------------------------------------------------------ Endgueltigkeit je Knoten (21.11.2026)
# AUFTRAG-2 Abschnitt 9 („Verspaetete Daten"): jeder Knoten meldet, bis wann ALLE seine Aenderungen im Log stehen
# (`stand_bis` im Feed = Beginn des letzten Takts, nach dem nichts mehr vorgemerkt war). Partner merken sich das, sobald
# sie sein Log bis zum Ende gelesen haben (FedPartner.stand_bis). Performance-Tage gelten bis dahin als vorlaeufig,
# federationsweite Events frieren erst ein, wenn jeder Knoten mit Teilnehmern bis Event-Ende gemeldet hat.
STAND_MERKER = "fed_stand_bis"


def stand_setzen(t) -> None:
    import json as _json
    from .auftritt import InstEinstellung, _jetzt

    def setzen(s):
        e = s.get(InstEinstellung, STAND_MERKER) or InstEinstellung(schluessel=STAND_MERKER, wert_json="null")
        e.wert_json, e.geaendert_at = _json.dumps(t.isoformat(timespec="seconds")), _jetzt()
        s.add(e)
    _kurz(setzen)


def stand_lesen(db: Session) -> str | None:
    import json as _json
    from .auftritt import InstEinstellung
    e = db.get(InstEinstellung, STAND_MERKER)
    return _json.loads(e.wert_json) if e is not None else None


SCHLUESSEL_MERKER = "fed_ausgabe_schluessel"
# Ausgabeformat (SYNC-ARCHITEKTUR 3: „automatisch einmal, wenn sich das Ausgabeformat aendert"). HOCHZAEHLEN, wenn sich
# ein ausgegebener Block aendert, der nicht durch eine Aenderung der Session selbst neu gebaut wird — sonst behalten die
# Partner fuer alte Sessions den alten Stand. 20.11.2026: lauf_tempo mit Pump-Takt/Puls je Punkt, `kurven` entfallen.
# EBENSO hochzaehlen, wenn sich die Regel aendert, WER/WAS rausgeht (Zustimmung, Filter): Befund 22.11.2026 — nach der
# Ja-Regel vom 21.11. lagen bei den Partnern noch 100 Sessions von Fahrern ohne Ja (node4 -> node2), bis ein Vollabgleich
# sie per Loeschmarke holte; der Takt vergleicht sonst nur Fahrer, deren Daten sich aendern.
# 22.11.2026: Protokoll 6 (Netz-Kennung statt session_uuid), Ja-Regel, hide_time im Netz.
# 01.12.2026 (Runde J): Stufe-2-Details ohne Ausruestung, Puls-Vorgabe des Fahrers aus, Kontenliste nur mit Ja — die
# Inhalte aendern sich fuer Fahrer, deren Daten sich sonst nicht aendern; einmal alles vergleichen (portioniert).
# 02.12.2026: Stab, Mast, Brett als `ausruestung` in Stufe 1 (Jan „das ist lvl1") — einmal alles vergleichen.
# 04.12.2026: Protokoll 9 — Fahrer-Kennung statt Konto-Nummer (kennung.fahrer): alles einmal neu ausgeben.
# 10.12.2026: Stufe 2 Sprint-Fenster auch bei zugeschnittenen Sessions (fedae8d5c) — alte Sessions neu vergleichen.
AUSGABE_FORMAT = "2026-12-10-sprint-trim"   # vorher 2026-12-04-protokoll-9; davor 2026-12-02-lauf-kennzahlen; davor 2026-12-02-ausruestung-s1; davor 2026-12-01-runde-j; davor 2026-11-22-protokoll-8: Kennung an Heimat gebunden, Belege fuer alle Arten


def _schluessel_gewechselt() -> bool:
    """Eigener Schluessel oder AUSGABE_FORMAT anders als beim letzten Takt? Dann alles neu (signiert) ausgeben
    (portioniert, wie Vollabgleich). Beim ersten Lauf mit dieser Pruefung ebenso — ob alte Belege noch den alten
    Schluessel tragen, weiss sonst keiner."""
    import json as _json
    from .auftritt import InstEinstellung, _jetzt

    def pruefen(s):
        k = f"{konfig.oeffentlich_b64() or ''}|{AUSGABE_FORMAT}"
        e = s.get(InstEinstellung, SCHLUESSEL_MERKER)
        if e is not None and _json.loads(e.wert_json) == k:
            return False
        e = e or InstEinstellung(schluessel=SCHLUESSEL_MERKER, wert_json="null")
        e.wert_json, e.geaendert_at = _json.dumps(k), _jetzt()
        s.add(e)
        log.warning("Federation: eigener Schluessel oder Ausgabeformat neu — alle Belege werden neu signiert ausgegeben")
        return True
    return _kurz(pruefen)


def _kurz(fn):
    """fn(session) in eigener kurzer Transaktion (Warteschlange nie lange sperren, s. _entnehmen)."""
    from ..db import SessionLocal
    s = SessionLocal()
    try:
        r = fn(s)
        s.commit()
        return r
    finally:
        s.close()


def _entnehmen(max_nutzer: int, max_sessions: int) -> list[int]:
    """Vormerkungen in einer EIGENEN kurzen Transaktion entnehmen und sofort committen. Vorher hielt der Takt die
    Zeilen von fed_geaendert bis zum Ende der Berechnung gesperrt — jeder Trigger fuer denselben Nutzer wartete, ein
    Upload scheiterte am lock_timeout mit 500 (Lauf 6, node1 02:22). Die Federation darf Nutzer nie aufhalten."""
    from ..db import SessionLocal
    from . import geaendert
    s = SessionLocal()
    try:
        ids = geaendert.holen(s, max_nutzer, max_sessions)
        s.commit()
        return ids
    finally:
        s.close()


def _zurueck(ids: list[int]) -> None:
    from ..db import SessionLocal
    from . import geaendert
    s = SessionLocal()
    try:
        geaendert.nutzer_markieren(s, [i for i in ids if i] + ([0] if 0 in ids else []))
        s.commit()
    except Exception:  # noqa: BLE001
        log.exception("Federation: Vormerkungen nach Fehler nicht zurueckgelegt (%s Nutzer)", len(ids))
    finally:
        s.close()


BELEG_FENSTER = 5000   # Log-Nummern zurueck: spaeter festgeschriebene Transaktionen mit kleinerer Nummer nicht verpassen


def loeschbelege_nachziehen(db: Session) -> int:
    """Jede Loeschmarke im Aenderungs-Log als Beleg OHNE Schluessel festhalten (fed_loesch_beleg, 11.12.2026), bevor die
    Verdichtung sie entfernen kann. Wiederholbar; Aufrufer committet (verdichten bzw. /changes)."""
    from .modelle import FedLoeschBeleg
    ab = max(0, int(db.query(func.max(FedLoeschBeleg.log_id)).scalar() or 0) - BELEG_FENSTER)
    da = {i for (i,) in db.query(FedLoeschBeleg.log_id).filter(FedLoeschBeleg.log_id > ab)}
    neu = [r for r in db.query(FedAenderung.id, FedAenderung.art, FedAenderung.at, FedAenderung.partner_id,
                               FedAenderung.schluessel)
           .filter(FedAenderung.id > ab, FedAenderung.art.like("loeschung\\_%")).order_by(FedAenderung.id)
           if r.id not in da]
    if not neu:
        return 0
    bestehend: set[int] = set()
    konten = [r for r in neu if r.art == "loeschung_konto"]
    if konten:                       # Widerruf vs. geloeschtes Konto — nur das Ergebnis bleibt, nicht die Kennung
        from .. import models
        from . import kennung
        lid = {r.id: kennung.fahrer_lokal_id(str(r.schluessel)) for r in konten}
        ids = {i for i in lid.values() if i is not None}
        da_u = {u for (u,) in db.query(models.User.id).filter(models.User.id.in_(ids))} if ids else set()
        bestehend = {k for k, v in lid.items() if v in da_u}
    for r in neu:
        db.add(FedLoeschBeleg(log_id=r.id, art=r.art[:32], at=r.at, partner_id=r.partner_id, widerruf=r.id in bestehend))
    db.flush()
    return len(neu)


def quittung_merken(db: Session, p, alt: int, neu: int) -> None:
    """Der Partner hat alles bis `neu` bestaetigt (vorher `alt`): liegt dazwischen eine Loeschmarke fuer ihn, den
    Zeitpunkt festhalten (fed_quittung). Aufrufer committet."""
    from sqlalchemy import or_
    from .modelle import FedLoeschBeleg, FedQuittung
    if neu <= alt:
        return
    loeschbelege_nachziehen(db)
    if db.query(FedLoeschBeleg.log_id).filter(FedLoeschBeleg.log_id > alt, FedLoeschBeleg.log_id <= neu,
                                             or_(FedLoeschBeleg.partner_id.is_(None),
                                                 FedLoeschBeleg.partner_id == p.id)).first():
        db.add(FedQuittung(instanz=p.instanz, bis=neu))


VERDICHTET_BIS = "fed_aenderung_verdichtet_bis"


def verdichten(db: Session) -> int:
    """AUFTRAG-1 S7 (Sweep-Befund 12): das Aenderungs-Log behielt jede fruehere Fassung (Namen, Bildunterschriften,
    Spuren, Kurven mit Puls), und ein neuer Partner bekam mit since=0 die ganze Historie. Jetzt je (Art-Basis,
    Schluessel, Ziel-Partner) nur der NEUESTE Eintrag — wie relay2.verdichten. Loeschmarken bleiben als neuester
    Eintrag stehen (ein spaeter Partner bekommt die Loeschung noch); Cursor bleiben gueltig, weil nie der neueste
    Eintrag eines Schluessels faellt. Inkrementell: nur Schluessel mit neuen Zeilen seit dem letzten Lauf."""
    from sqlalchemy import text
    from .auftritt import InstEinstellung, _jetzt, _lesen
    loeschbelege_nachziehen(db)          # Loeschmarken-Nachweis zuerst — die Verdichtung kann sie gleich entfernen
    db.commit()
    ab = int(_lesen(db, VERDICHTET_BIS, 0) or 0)
    bis = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).limit(1).scalar() or 0
    if bis <= ab:
        return 0
    n = db.execute(text("""
        WITH neu AS (SELECT DISTINCT replace(art, 'loeschung_', '') AS b, schluessel, coalesce(partner_id, -1) AS pid
                     FROM fed_aenderung WHERE id > :ab AND id <= :bis),
             letzt AS (SELECT neu.b, neu.schluessel, neu.pid,
                              (SELECT max(x.id) FROM fed_aenderung x WHERE x.schluessel = neu.schluessel
                                 AND coalesce(x.partner_id, -1) = neu.pid
                                 AND x.art IN (neu.b, 'loeschung_' || neu.b)) AS m
                       FROM neu)
        DELETE FROM fed_aenderung a USING letzt
        WHERE a.schluessel = letzt.schluessel AND coalesce(a.partner_id, -1) = letzt.pid
          AND a.art IN (letzt.b, 'loeschung_' || letzt.b) AND a.id < letzt.m"""), {"ab": ab, "bis": bis}).rowcount or 0
    e = db.get(InstEinstellung, VERDICHTET_BIS) or InstEinstellung(schluessel=VERDICHTET_BIS, wert_json="0")
    e.wert_json, e.geaendert_at = json.dumps(bis), _jetzt()
    db.add(e)
    db.commit()
    if n:
        log.info("Aenderungs-Log verdichtet: %s alte Fassungen entfernt (bis id %s)", n, bis)
    return n


MAX_SEITE_BYTES = 4 * 1024 * 1024   # eine /changes-Seite; Empfaenger nimmt hoechstens signatur.MAX_BODY (16 MB)


def feed(db: Session, seit: int, limit: int = 500, partner_id: int | None = None, nur_loeschungen: bool = False,
         stichtag=None) -> dict:
    """`stichtag`: SQL-Bedingung aus stichtag.feed_bedingung (Sessions erst ab dem wirksamen Tag der Verbindung)."""
    from sqlalchemy import and_, or_
    sichtbar = or_(FedAenderung.stufe <= 1,
                   and_(FedAenderung.stufe == 2, FedAenderung.partner_id == (partner_id if partner_id else -1)))
    if stichtag is not None:
        sichtbar = and_(sichtbar, stichtag)
    if nur_loeschungen:                 # AUFTRAG-5 E3: blockierte/entfernte Partner bekommen nur noch Loeschungen
        from .blockade import ARTEN as _B
        sichtbar = and_(sichtbar, or_(FedAenderung.art.like("loeschung_%"), FedAenderung.art.in_(_B)))
    zeilen = (db.query(FedAenderung).filter(FedAenderung.id > seit, sichtbar)
              .order_by(FedAenderung.id).limit(max(1, min(limit, 2000))).all())
    mehr = len(zeilen) == limit
    # Seite nach GROESSE deckeln (02.12.2026): 500 Stufe-2-Details mit Spur/Tempo/Pump-Takt je Punkt waren > 16 MB
    # (signatur.MAX_BODY) — der Empfaenger verwarf die Seite jede Minute, kam nie weiter und blockierte dabei seinen
    # Webprozess (node1 kurz „nicht erreichbar"). Mindestens ein Eintrag, Rest beim naechsten Abruf ab `bis`.
    summe = 0
    for i, z in enumerate(zeilen):
        summe += len(z.daten_json or "")
        if i > 0 and summe > MAX_SEITE_BYTES:
            zeilen, mehr = zeilen[:i], True
            break
    return {"instanz": konfig.instanz(), "version": 1, "stand_bis": stand_lesen(db),
            "bis": zeilen[-1].id if zeilen else seit,
            "mehr": mehr,
            "eintraege": [{"seq": z.id, "art": z.art, "schluessel": z.schluessel,
                           "daten": json.loads(z.daten_json) if z.daten_json else None} for z in zeilen]}
