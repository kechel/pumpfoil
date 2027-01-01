"""Nur-Rechnen-Modus der Analyse: Ergebnis vorrechnen, ohne etwas zu speichern (02.12.2026, Jans OK).

Jan, 02.12.2026: rueckwirkende Aenderungen „werden in einer kopie ab 7 tage im voraus schon berechnet und dann nur noch
umgeschaltet" — `rechnen()` liefert den Schnappschuss einer Session mit dem AKTUELLEN Code, `anwenden()` schreibt ihn
spaeter als echtes Ergebnis (zum Vorrechnen einer Analyse-Aenderung vor dem Umschalten, auch fuer einen Vorschau-Abgleich).

Warum das sicher nichts hinterlaesst: `rechnen()` laesst `run_analysis` auf einer EIGENEN Verbindung laufen, deren
aeussere Transaktion am Ende zurueckgerollt wird. Die Sitzung arbeitet mit `join_transaction_mode="create_savepoint"`:
die vielen `db.commit()`/`db.rollback()` in run_analysis (Memory run-analysis-commits-itself) treffen nur Savepoints in
dieser Transaktion, nie die Datenbank. Seiteneffekte von run_analysis (Stand 02.12.2026, alle in der Datenbank, also mit
zurueckgerollt): AnalysisResult + Session-Felder (auto_fahrten, sport_auto_json/sport_source/sport_class/
needs_classification, status, updated_at), Brett-Regeln (Spalten des Ergebnisses), Brett-Lage-Cache (lage_cache), Lauf-
Zeitpunkte, Sprints, Schwuenge, pg-1 (alles Spalten).
Uferlinie: fehlt sie im Cache, holt run_analysis sie sonst im Hintergrund und rechnet die Session mit EIGENER Sitzung neu —
das schrieb am Rollback vorbei (31.12.2026: 71 Sessions bei einem Vergleichslauf). Deshalb `db.info["nur_rechnen"]`: kein
Abruf, kein Nachrechnen; gerechnet wird dann ohne Uferlinie, wie bei jeder ersten Auswertung an einem neuen Ort.
run_analysis verschickt KEINE Pushes/Benachrichtigungen und leert keine Prozess-Caches; skala.quelle liest mit eigener
Sitzung nur. Schreibt run_analysis kuenftig ausserhalb der Datenbank (Dateien, Pushes), muss das hier abgeklemmt werden —
test_schatten.py prueft den DB-Zustand vorher/nachher.

Schnappschuss (JSON-faehig): {"v": 1, "ergebnis": {spalte: wert}, "session": {spalte: wert}, "marke": iso, "algo": …}
  * ergebnis: alle Spalten von AnalysisResult ausser id/session_id/created_at;
  * session: nur die Session-Spalten, die run_analysis tatsaechlich geaendert hat (ohne status/updated_at — die setzt
    anwenden() selbst);
  * marke: `updated_at` der Session VOR dem Rechnen. Hat sich die Session seither geaendert (Bearbeiten, Zuschneiden,
    Zusammenfuehren, neue Daten), ist der Schnappschuss veraltet -> `aktuell()` False, dann frisch rechnen.

`anwenden()` schreibt Ergebnis + Session-Felder und setzt updated_at (ETag der Clients). Bewusst KEINE Rekord-/Push-
Benachrichtigungen: beim Umschalten ganzer Bestaende kaemen sonst hunderte „neuer Rekord"-Meldungen fuer alte Fahrten.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session as OrmSession

from .. import models

SCHNAPPSCHUSS_V = 1
_ERGEBNIS_OHNE = {"id", "session_id", "created_at"}
_SESSION_OHNE = {"status", "updated_at"}


def _kodieren(v):
    if isinstance(v, datetime):
        return {"__dt": (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()}
    if isinstance(v, date):
        return {"__d": v.isoformat()}
    return v


def _dekodieren(v):
    if isinstance(v, dict) and set(v) == {"__dt"}:
        return datetime.fromisoformat(v["__dt"])
    if isinstance(v, dict) and set(v) == {"__d"}:
        return date.fromisoformat(v["__d"])
    return v


def _spalten(obj, ohne: set[str]) -> dict:
    return {a.key: getattr(obj, a.key) for a in sa_inspect(obj).mapper.column_attrs if a.key not in ohne}


def rechnen(session_id: int) -> dict | None:
    """Schnappschuss der Session mit dem aktuellen Code — hinterlaesst nichts. None, wenn es die Session nicht gibt oder
    run_analysis nichts Neues gespeichert hat (festgehaltene Auswertung, fehlende Rohdaten mit vorhandenem Ergebnis)."""
    from ..db import engine
    from . import run_analysis
    conn = engine.connect()
    trans = conn.begin()
    db = OrmSession(bind=conn, join_transaction_mode="create_savepoint", autoflush=False, expire_on_commit=False)
    db.info["nur_rechnen"] = True                 # keine Hintergrund-Arbeit mit eigener Sitzung (s. Kopf)
    try:
        s = db.get(models.Session, session_id)
        if s is None:
            return None
        vor = _spalten(s, set())
        alt = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
        alt_stand = _spalten(alt, set()) if alt is not None else None
        if getattr(s, "auswertung_fest", False):
            return None                           # festgehalten: run_analysis rechnet ohnehin nicht neu
        r = run_analysis(db, s, final=True)
        db.flush()
        neu_stand = _spalten(r, set())
        nach = _spalten(s, set())
        if alt_stand is not None and nach.get("updated_at") == vor.get("updated_at"):
            return None                           # nicht gerechnet (Rohdaten fehlen, vorhandenes Ergebnis bleibt)
        session = {k: _kodieren(v) for k, v in nach.items() if k not in _SESSION_OHNE and vor.get(k) != v}
        return {"v": SCHNAPPSCHUSS_V, "marke": _kodieren(vor.get("updated_at")),
                "ergebnis": {k: _kodieren(v) for k, v in neu_stand.items() if k not in _ERGEBNIS_OHNE},
                "session": session}
    finally:
        db.close()
        trans.rollback()
        conn.close()


def aktuell(s: "models.Session", schnappschuss: dict) -> bool:
    """Gilt der Schnappschuss noch fuer diese Session (seit dem Rechnen unveraendert)?"""
    if not isinstance(schnappschuss, dict) or schnappschuss.get("v") != SCHNAPPSCHUSS_V:
        return False
    m = _dekodieren(schnappschuss.get("marke"))
    u = s.updated_at
    if m is None or u is None:
        return m is None and u is None
    if u.tzinfo is None:
        u = u.replace(tzinfo=timezone.utc)
    return u == m


def anwenden(db, s: "models.Session", schnappschuss: dict, commit: bool = True) -> "models.AnalysisResult":
    """Schnappschuss als echtes Ergebnis schreiben (so, als haette run_analysis ihn gespeichert). Ohne Pushes."""
    r = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    if r is None:
        r = models.AnalysisResult(session_id=s.id)
        db.add(r)
    for k, v in (schnappschuss.get("ergebnis") or {}).items():
        setattr(r, k, _dekodieren(v))
    for k, v in (schnappschuss.get("session") or {}).items():
        setattr(s, k, _dekodieren(v))
    s.status = "analyzed" if s.status not in ("recording", "live") else s.status
    s.updated_at = datetime.now(timezone.utc)
    if commit:
        db.commit()
    else:
        db.flush()
    return r


def als_json(schnappschuss: dict) -> str:
    return json.dumps(schnappschuss, separators=(",", ":"), ensure_ascii=False)
