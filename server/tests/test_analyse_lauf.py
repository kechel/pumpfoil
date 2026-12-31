"""31.12.2026: je Aufnahme hoechstens EINE Hintergrund-Auswertung (app/analyse_lauf.py) — und kein `/complete` geht verloren.

Anlass: ein iPhone lud dieselbe Aufnahme fuenfmal gleichzeitig hoch, jede Anfrage nach dem letzten Chunk stiess eine eigene
Auswertung an, der DB-Pool war 30 s leer. Hier mit echten Threads und echter Sperre; nur das Rechnen ist ersetzt."""
from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app import analyse_lauf, models
from app.db import SessionLocal, engine


def _aufnahme(client, chunks=3, erwartet=3, status="live") -> int:
    with SessionLocal() as db:
        u = models.User(email=f"{uuid.uuid4().hex[:10]}@lauf.example.com", password_hash="x")
        db.add(u); db.flush()
        s = models.Session(session_uuid=str(uuid.uuid4()), user_id=u.id, status=status, expected_chunks=erwartet,
                           started_at=datetime.now(timezone.utc))
        db.add(s); db.flush()
        for i in range(chunks):
            db.add(models.IngestChunk(session_id=s.id, kind="gps", index=i, sample_count=1))
        db.commit()
        return s.id


def _setze(sid, **felder):
    with SessionLocal() as db:
        db.query(models.Session).filter_by(id=sid).update(felder)
        db.commit()


def _fertig(db, s, final):
    """Was die echte Auswertung am Ende tut: Ergebniszeile, Zeitstempel, Status."""
    if db.query(models.AnalysisResult).filter_by(session_id=s.id).first() is None:
        db.add(models.AnalysisResult(session_id=s.id, num_runs=1, algo_version="test"))
    s.updated_at = datetime.now(timezone.utc)
    if final:
        s.status = "analyzed"
    db.commit()


def _sperre_frei(sid) -> bool:
    with engine.connect() as c:
        frei = c.execute(text("select pg_try_advisory_lock(:a,:b)"), {"a": analyse_lauf.SPERR_KLASSE, "b": sid}).scalar()
        if frei:
            c.execute(text("select pg_advisory_unlock(:a,:b)"), {"a": analyse_lauf.SPERR_KLASSE, "b": sid})
        c.commit()
        return frei


def test_viele_anstoesse_rechnen_nur_einmal(client):
    sid = _aufnahme(client)
    laufend, hoechst, laeufe, schloss = 0, 0, 0, threading.Lock()
    begonnen, weiter = threading.Event(), threading.Event()

    def rechnen(db, s, final):
        nonlocal laufend, hoechst, laeufe
        with schloss:
            laufend += 1; laeufe += 1; hoechst = max(hoechst, laufend)
        begonnen.set()
        assert weiter.wait(20)
        _fertig(db, s, final)
        with schloss:
            laufend -= 1

    with ThreadPoolExecutor(31) as pool:
        erster = pool.submit(analyse_lauf.einzeln, sid, False, rechnen)
        assert begonnen.wait(10)
        rest = [pool.submit(analyse_lauf.einzeln, sid, False, rechnen) for _ in range(60)]
        assert [f.result(timeout=20) for f in rest] == [False] * 60      # kommen zurueck, WAEHREND der erste rechnet
        weiter.set()
        erster.result(timeout=20)
    assert (hoechst, laeufe) == (1, 1)
    analyse_lauf.einzeln(sid, False, rechnen)                              # verspaeteter Anstoss: nichts Neues
    assert laeufe == 1
    assert _sperre_frei(sid)


@pytest.mark.parametrize("zwischen_scheitert", [False, True])
def test_complete_waehrend_der_zwischenauswertung_wird_nachgeholt(client, zwischen_scheitert):
    sid = _aufnahme(client)
    arten = []

    def rechnen(db, s, final):
        arten.append(final)
        if not final:
            _setze(sid, status="complete", total_chunks=3)               # `/complete` trifft ein ...
            assert analyse_lauf.einzeln(sid, True, rechnen) is False       # ... und wird abgewiesen
            if zwischen_scheitert:
                raise ValueError("kaputt")
        _fertig(db, s, final)

    assert analyse_lauf.einzeln(sid, False, rechnen) is True
    assert arten == [False, True]
    with SessionLocal() as db:
        assert db.get(models.Session, sid).status == "analyzed"


def test_letzte_chunks_waehrend_des_rechnens(client):
    sid = _aufnahme(client, chunks=2, erwartet=3)
    arten = []

    def rechnen(db, s, final):
        arten.append(final)
        if len(arten) == 1:
            with SessionLocal() as d2:
                d2.add(models.IngestChunk(session_id=sid, kind="gps", index=2, sample_count=1))
                d2.commit()
        _fertig(db, s, final)

    analyse_lauf.einzeln(sid, False, rechnen)
    assert arten == [False, False]


def test_complete_ohne_aenderung_dreht_sich_nicht_im_kreis(client):
    """Festgehaltene Auswertung oder fehlende Rohdaten lassen den Status auf `complete` stehen."""
    sid = _aufnahme(client, status="complete")
    arten = []
    assert analyse_lauf.einzeln(sid, True, lambda db, s, final: arten.append(final)) is True
    assert arten == [True]


def test_fehler_wird_gemeldet_und_sperre_faellt(client):
    sid = _aufnahme(client, status="complete")

    def rechnen(db, s, final):
        raise ValueError("kaputt")

    with pytest.raises(ValueError):
        analyse_lauf.einzeln(sid, True, rechnen)
    assert _sperre_frei(sid)


def test_schreibt_wirklich_und_verschiedene_aufnahmen_stoeren_sich_nicht(client):
    a, b = _aufnahme(client, status="complete"), _aufnahme(client, status="complete")
    innen = []

    def rechnen(db, s, final):
        if s.id == a:
            innen.append(analyse_lauf.einzeln(b, True, lambda d, x, f: _fertig(d, x, f)))
        _fertig(db, s, final)

    assert analyse_lauf.einzeln(a, True, rechnen) is True and innen == [True]
    with SessionLocal() as db:
        assert {db.get(models.Session, i).status for i in (a, b)} == {"analyzed"}
        assert db.get(models.Session, a).updated_at > datetime.now(timezone.utc) - timedelta(minutes=1)
