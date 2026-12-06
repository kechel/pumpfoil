"""Pumps laut Plattform (03.12.2026).

Ein Plattform-Partner: seine Uhr zaehlt die Pumps selbst und schreibt sie ins FIT (z. B. `PumpStrokes` je Lap); unsere
Auswertung fand bei 25-Hz-Aufnahmen seiner Uhr keine Pump-Zahl. Jan: „koennen wir machen, aber es muss halt markiert werden
als 'pumps laut <betreiber>' … betrifft also nur die normalen leaderboards nach anzahl pumps, das ist ok, dann muss die
rest-api das auch koennen und das feld zusaetzlich in unseren tabellen je run landen".

  * Quelle: beim REST-Upload aus den FIT-Runden (Developer- oder Standardfeld, dessen Name „pump" enthaelt), oder vom
    Anbieter direkt per REST (PATCH /sessions/{id} `pumps_laut_anbieter`: [{start_s, ende_s, pumps}]).
  * Gespeichert je Runde (Zeitfenster relativ zum Session-Start) in `fed_session_fremdpumps`, mit dem Namen der Quelle.
  * Gilt NUR, wenn unsere Auswertung keine Pump-Zahl hat: dann traegt Stufe 1 `pump_count` = Summe und `pumps_quelle`;
    Stufe-2-Laeufe ohne eigene Pumps bekommen die Runden, die zeitlich in sie fallen. Die Seiten zeigen „laut <Quelle>".
    Federationsweite Events und das Performance-Board nutzen keine Pump-Zahl.
"""
from __future__ import annotations

import io
import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

log = logging.getLogger(__name__)
_PUMP = re.compile(r"pump", re.IGNORECASE)
MAX_RUNDEN = 500


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedSessionFremdpumps(Base):
    __tablename__ = "fed_session_fremdpumps"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quelle: Mapped[str] = mapped_column(String(60))
    runden_json: Mapped[str] = mapped_column(Text)            # [{start_s, ende_s, pumps}]
    summe: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


def tabelle_anlegen(conn) -> None:
    FedSessionFremdpumps.__table__.create(bind=conn, checkfirst=True)


def runden_pruefen(runden) -> list[dict]:
    """Eingabe des Anbieters -> [{start_s, ende_s, pumps}] (ValueError bei Unsinn)."""
    if not isinstance(runden, list) or len(runden) > MAX_RUNDEN:
        raise ValueError(f"pumps_laut_anbieter: Liste mit hoechstens {MAX_RUNDEN} Eintraegen")
    aus = []
    for r in runden:
        try:
            a, e, p = float(r["start_s"]), float(r["ende_s"]), int(r["pumps"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("pumps_laut_anbieter: je Eintrag start_s, ende_s (Sekunden ab Session-Start), pumps")
        if a < 0 or e <= a or not 0 <= p <= 100000:
            raise ValueError("pumps_laut_anbieter: 0 <= start_s < ende_s, 0 <= pumps")
        aus.append({"start_s": round(a, 1), "ende_s": round(e, 1), "pumps": p})
    return aus


def setzen(db: Session, session_id: int, quelle: str, runden: list[dict] | None) -> dict | None:
    """Runden speichern (None/[] entfernt). Markiert den Fahrer fuer den Abgleich. Committet nicht."""
    from .. import models
    from . import geaendert
    z = db.get(FedSessionFremdpumps, session_id)
    if not runden:
        if z is not None:
            db.delete(z)
        neu = None
    else:
        z = z or FedSessionFremdpumps(session_id=session_id)
        z.quelle, z.runden_json, z.summe, z.at = (quelle or "?")[:60], json.dumps(runden), sum(r["pumps"] for r in runden), _jetzt()
        db.add(z)
        neu = {"quelle": z.quelle, "summe": z.summe, "runden": runden}
    s = db.get(models.Session, session_id)
    if s is not None:
        geaendert.nutzer_markieren(db, [s.user_id])
    return neu


def aus_fit(db: Session, session_id: int, roh: bytes, quelle: str) -> dict | None:
    """Pump-Zahlen der Uhr aus den FIT-Runden (Lap) lesen und speichern — nur wenn es ein Pump-Feld gibt."""
    from .. import models
    from ..fitimport import _toleranter_fitfile
    s = db.get(models.Session, session_id)
    if s is None or s.started_at is None:
        return None
    try:
        ff = _toleranter_fitfile()(io.BytesIO(roh))
        runden = []
        t0 = s.started_at if s.started_at.tzinfo else s.started_at.replace(tzinfo=timezone.utc)
        for m in ff.get_messages("lap"):
            werte = {f.name: f.value for f in m if f.name}
            pumps = next((v for k, v in werte.items() if _PUMP.search(str(k)) and isinstance(v, (int, float))), None)
            start, dauer = werte.get("start_time"), werte.get("total_elapsed_time") or werte.get("total_timer_time")
            if pumps is None or not isinstance(start, datetime) or not isinstance(dauer, (int, float)):
                continue
            start = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
            a = max(0.0, (start - t0).total_seconds())
            runden.append({"start_s": round(a, 1), "ende_s": round(a + float(dauer), 1), "pumps": int(pumps)})
    except Exception:  # noqa: BLE001 — eine unlesbare Datei verhindert den Upload nicht
        log.info("Fremdpumps: FIT %s nicht lesbar", session_id, exc_info=True)
        return None
    if not runden or not any(r["pumps"] for r in runden):
        return None
    return setzen(db, session_id, quelle, runden[:MAX_RUNDEN])


def je_session(db: Session, session_ids) -> dict[int, dict]:
    ids = sorted({int(i) for i in session_ids})
    if not ids:
        return {}
    out = {}
    for z in db.query(FedSessionFremdpumps).filter(FedSessionFremdpumps.session_id.in_(ids)):
        try:
            runden = json.loads(z.runden_json or "[]")
        except ValueError:
            runden = []
        out[z.session_id] = {"quelle": z.quelle, "summe": z.summe, "runden": runden}
    return out


def je_lauf(eintrag: dict | None, laeufe: list[dict]) -> list[int | None]:
    """Pumps je Lauf (Stufe-2-Laeufe mit start_s/dauer_s): Summe der Runden, deren Mitte im Lauf liegt; sonst None."""
    if not eintrag:
        return [None] * len(laeufe)
    aus = []
    for l in laeufe:
        a, d = l.get("start_s"), l.get("dauer_s")
        if not isinstance(a, (int, float)) or not isinstance(d, (int, float)):
            aus.append(None)
            continue
        n = [r["pumps"] for r in eintrag.get("runden") or [] if a <= (r["start_s"] + r["ende_s"]) / 2 <= a + d]
        aus.append(sum(n) if n else None)
    return aus
