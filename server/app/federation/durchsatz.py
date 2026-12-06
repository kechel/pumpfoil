"""Durchsatz je direkter Verbindung und Richtung (Jan 19.11.2026: „das mesh diagramm koennte noch irgendeinen
durchsatz anzeigen je linie und richtung … anfragen/sessions pro minute letzte 5/15/60min/24h umschaltbar").

Gezaehlt wird, was dieser Knoten selbst sieht — je Minute, Partner und Fluss-Richtung:
  * `raus`  = Daten von UNS zum Partner: er holt bei uns ab (FedVolumen-Middleware: Anfragen + Bytes; /changes und
              /relay zaehlen dazu die ausgelieferten Eintraege).
  * `rein`  = Daten vom Partner zu UNS: wir holen bei ihm ab (signatur.anfrage: Anfragen + Bytes; abgleich/relay zaehlen
              die eingespielten Eintraege).
Nur Zahlen, keine Inhalte, keine Nutzer (datensparsam). Zwei Prozesse zaehlen mit (Webserver, Abgleich-Timer): jeder
sammelt im Speicher und schreibt hoechstens alle 30 s bzw. am Ende des Takts per Upsert; Zeilen aelter als 25 h fallen weg.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import BigInteger, DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

FENSTER_MIN = (5, 15, 60, 1440)
HALTEN = timedelta(hours=25)
FLUSH_S = 30.0


class FedDurchsatz(Base):
    __tablename__ = "fed_durchsatz"
    minute: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    partner: Mapped[str] = mapped_column(String(120), primary_key=True)
    richtung: Mapped[str] = mapped_column(String(4), primary_key=True)      # raus | rein
    anfragen: Mapped[int] = mapped_column(Integer, default=0)
    bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    eintraege: Mapped[int] = mapped_column(Integer, default=0)


_LOCK = threading.Lock()
_PUFFER: dict[tuple[int, str, str], list[int]] = {}
_ZULETZT = [time.monotonic()]


def zaehlen(partner: str | None, richtung: str, anfragen: int = 0, bytes_: int = 0, eintraege: int = 0) -> None:
    """Nur im Speicher; billig, darf aus jedem Faden/der Ereignisschleife gerufen werden."""
    if not partner or richtung not in ("raus", "rein"):
        return
    k = (int(time.time() // 60), partner.lower()[:120], richtung)
    with _LOCK:
        a = _PUFFER.setdefault(k, [0, 0, 0])
        a[0] += anfragen
        a[1] += bytes_
        a[2] += eintraege


def faellig() -> bool:
    return time.monotonic() - _ZULETZT[0] >= FLUSH_S and bool(_PUFFER)


def schreiben(db: Session | None = None) -> int:
    """Puffer per Upsert in die Tabelle; alte Zeilen weg. Eigene kurze DB-Sitzung, wenn keine gegeben ist."""
    with _LOCK:
        daten = dict(_PUFFER)
        _PUFFER.clear()
        _ZULETZT[0] = time.monotonic()
    if not daten:
        return 0
    eigen = db is None
    if eigen:
        from ..db import SessionLocal
        db = SessionLocal()
    try:
        for (m, p, r), (a, b, e) in daten.items():
            db.execute(text(
                "INSERT INTO fed_durchsatz (minute, partner, richtung, anfragen, bytes, eintraege) "
                "VALUES (:m, :p, :r, :a, :b, :e) ON CONFLICT (minute, partner, richtung) DO UPDATE SET "
                "anfragen = fed_durchsatz.anfragen + :a, bytes = fed_durchsatz.bytes + :b, "
                "eintraege = fed_durchsatz.eintraege + :e"),
                {"m": datetime.fromtimestamp(m * 60, timezone.utc), "p": p, "r": r, "a": a, "b": b, "e": e})
        db.execute(text("DELETE FROM fed_durchsatz WHERE minute < :g"), {"g": datetime.now(timezone.utc) - HALTEN})
        db.commit()
        return len(daten)
    except Exception:  # noqa: BLE001 — Messung darf nie stoeren
        db.rollback()
        return 0
    finally:
        if eigen:
            db.close()


def uebersicht(db: Session) -> dict[str, dict]:
    """{partner: {fenster_min: {raus|rein: {anfragen, bytes, eintraege} je MINUTE (Mittel)}}} fuer FENSTER_MIN."""
    jetzt = datetime.now(timezone.utc)
    out: dict[str, dict] = {}
    for f in FENSTER_MIN:
        ab = jetzt - timedelta(minutes=f)
        for p, r, a, b, e in db.execute(text(
                "SELECT partner, richtung, sum(anfragen), sum(bytes), sum(eintraege) FROM fed_durchsatz "
                "WHERE minute >= :ab GROUP BY partner, richtung"), {"ab": ab}):
            out.setdefault(p, {}).setdefault(str(f), {})[r] = {
                "anfragen": round((a or 0) / f, 2), "bytes": round((b or 0) / f), "eintraege": round((e or 0) / f, 2)}
    return out
