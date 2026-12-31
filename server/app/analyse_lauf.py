"""Je Aufnahme laeuft hoechstens EINE Hintergrund-Auswertung (31.12.2026).

ANLASS: ein iPhone lud dieselbe Aufnahme fuenfmal gleichzeitig hoch. Sobald alle Chunks da sind, ist die Auswertung
faellig — und zwar fuer JEDE weitere Anfrage, bis die erste Auswertung fertig ist und `updated_at` setzt. So liefen viele
nebeneinander, jede hielt ihre DB-Verbindung, und der Pool war 30 s lang leer (500er bei fremden Anfragen).

WIE: eine Beratungssperre in Postgres je Aufnahme. Sie gilt ueber alle uvicorn-Worker und Skripte und faellt von selbst,
wenn der Prozess stirbt — keine Tabelle, nichts aufzuraeumen. Sie liegt auf DERSELBEN Verbindung, auf der gerechnet wird;
eine zweite je Auswertung wuerde den Pool wieder verknappen.

WER ZU SPAET KOMMT, GEHT WIEDER — und nichts geht verloren: alles, was eine neue Auswertung noetig macht, steht vorher
in der DB (Chunks, `status = complete`). Der laufende Durchgang schaut NACH dem Freigeben der Sperre nach, ob seit seinem
Beginn etwas dazukam, und rechnet dann noch einmal. Die Reihenfolge ist entscheidend: erst freigeben, dann nachsehen —
umgekehrt gaebe es eine Luecke, in der ein `/complete` unbemerkt abgewiesen wuerde.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import func, text

from . import models
from .db import SessionLocal, engine

log = logging.getLogger(__name__)

# Erste Haelfte des zweiteiligen Schluessels; die zweite ist die Session-ID. Zweiteilige Schluessel sind in Postgres ein
# eigener Raum und kollidieren nicht mit den einteiligen (nach_neustart, spots, federation).
SPERR_KLASSE = 1095650387            # ASCII „ANLS"
MAX_DURCHGAENGE = 4                  # Notbremse; ueblich sind 1, mit `/complete` waehrend der Zwischenauswertung 2


def _stand(db, session_id: int) -> tuple | None:
    """(Status, vollstaendig?, Fingerabdruck der Eingangsdaten) frisch aus der DB — None, wenn die Session weg ist."""
    S, C = models.Session, models.IngestChunk
    z = (db.query(S.status, S.expected_chunks, S.total_chunks, S.pause_windows).filter(S.id == session_id).first())
    if z is None:
        return None
    anzahl, letzter = db.query(func.count(C.id), func.max(C.received_at)).filter(C.session_id == session_id).one()
    return z.status, bool(z.expected_chunks and anzahl >= z.expected_chunks), (anzahl, letzter, z.total_chunks,
                                                                               z.pause_windows)


def _schon_gerechnet(db, session_id: int, daten: tuple) -> bool:
    """Seit der letzten Auswertung kam kein Chunk dazu -> ein Zwischenstand waere derselbe noch einmal. Trifft Anstoesse,
    die warteten, waehrend die laufende Auswertung ihre Daten schon mitgenommen hat."""
    S, A = models.Session, models.AnalysisResult
    if daten[1] is None or db.query(A.id).filter(A.session_id == session_id).first() is None:
        return False
    zuletzt = db.query(S.updated_at).filter(S.id == session_id).scalar()
    return zuletzt is not None and daten[1] <= zuletzt


def _naechster(final: bool, vorher: tuple, nachher: tuple | None) -> bool | None:
    """Muss noch einmal gerechnet werden? True = abschliessend, False = Zwischenstand, None = fertig."""
    if nachher is None:
        return None
    status, vollstaendig, daten = nachher
    neu = daten != vorher[2]
    if status == "complete":
        # `/complete` kam waehrend einer Zwischenauswertung. Lief schon die abschliessende und nichts ist neu, bleibt es
        # dabei (festgehaltene Auswertung und fehlende Rohdaten lassen den Status stehen — sonst Endlosschleife).
        return True if (neu or not final) else None
    if neu and vollstaendig:         # letzte Chunks kamen waehrend des Rechnens; unvollstaendig stoesst der Upload selbst an
        return status == "analyzed"
    return None


def einzeln(session_id: int, final: bool, rechnen: Callable) -> bool:
    """`rechnen(db, session, final)` ausfuehren, wenn fuer diese Aufnahme gerade nichts laeuft. Rueckgabe: wurde
    abschliessend gerechnet? (Danach folgen Ort, Spot, Wind.) Ein Fehler im letzten Durchgang wird weitergereicht."""
    war_final = False
    for durchgang in range(MAX_DURCHGAENGE):
        fehler: Exception | None = None
        with engine.connect() as conn:
            frei = conn.execute(text("select pg_try_advisory_lock(:a, :b)"), {"a": SPERR_KLASSE, "b": session_id}).scalar()
            conn.commit()            # sonst haengt sich die Session unten in diese Transaktion und committet nicht wirklich
            if not frei:
                log.info("Session %s: Auswertung laeuft schon — die laufende uebernimmt", session_id)
                return war_final
            db = SessionLocal(bind=conn)
            try:
                vorher = _stand(db, session_id)
                s = db.get(models.Session, session_id)
                if vorher is None or s is None:
                    return war_final
                final = final or vorher[0] == "complete"
                if durchgang == 0 and not final and _schon_gerechnet(db, session_id, vorher[2]):
                    return war_final
                try:
                    rechnen(db, s, final)
                    war_final = war_final or final
                except Exception as e:  # noqa: BLE001 — ein `/complete` von eben darf nicht mit untergehen
                    fehler = e
                    db.rollback()
            finally:
                db.close()
                _freigeben(conn, session_id)
            db = SessionLocal(bind=conn)
            try:
                naechster = _naechster(final, vorher, _stand(db, session_id))
            finally:
                db.close()
        if naechster is None or (fehler is not None and final):
            if fehler is not None:
                raise fehler
            return war_final
        if fehler is not None:
            log.error("Session %s: Zwischenauswertung fehlgeschlagen, abschliessende folgt", session_id, exc_info=fehler)
        final = naechster
    log.warning("Session %s: nach %d Durchgaengen abgebrochen — es kommen weiter Daten", session_id, MAX_DURCHGAENGE)
    return war_final


def _freigeben(conn, session_id: int) -> None:
    """Sperre loesen, BEVOR die Verbindung in den Pool zurueckgeht — sonst bliebe die Aufnahme gesperrt."""
    try:
        conn.rollback()
        conn.execute(text("select pg_advisory_unlock(:a, :b)"), {"a": SPERR_KLASSE, "b": session_id})
        conn.commit()
    except Exception:  # noqa: BLE001 — Verbindung kaputt: wegwerfen, damit faellt auch die Sperre
        conn.invalidate()
        raise
