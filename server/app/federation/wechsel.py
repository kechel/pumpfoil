"""Wechsel der gemeinsamen Auswertung: Schatten-Ergebnisse und bewusste Event-Ausnahmen (02.12.2026).

Jan, 02.12.2026:
  * „rueckwirkende aenderungen … werden in einer kopie ab 7 tage im voraus schon berechnet und dann nur noch umgeschaltet"
    -> Tabelle `fed_schatten`: Schnappschuss je eigener Session mit dem NEUEN Code (analysis/schatten.py), gerechnet ab
    Ankuendigung, am Umschalt-Zeitpunkt der Fassung in Stapeln uebernommen (nachrechnen.py).
  * „bei events wollen wir auch die moeglichkeit das zu ueberschreiben, z.b. bei groben fehlern die waehrend des events
    erst auffallen soll auch das aktuelle event neu gerechnet werden koennen, aber nicht default"
    -> Standard: Sessions im Zeitraum laufender Events schalten erst nach dem Event um. Einzige Ausnahme: eine Fassung
    mit `auch_laufende_events` (Schalter beim Ankuendigen, signiert; als Notfall-Fassung nur ohne Vorlauf).
    Endgueltige/eingefrorene Events gelten nicht als laufend und bleiben damit unberuehrt.
  * 03.12.2026 STILLGELEGT: der Admin-Knopf je Event („mit neuer Analyse neu rechnen", Tabelle `fed_event_neu`, Feld
    `neue_analyse` im Event-Paket). Jan: „das sollte man nicht ausversehen einfach aendern koennen, es muss immer die
    erlaubte version benutzt werden, auch emergency muss den gleichen weg nehmen, halt dann nur ohne den vorlauf".
    Die Tabelle bleibt (Altbestand), wird aber weder geschrieben noch gelesen; `neue_analyse` in fremden Paketen zaehlt nicht.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

log = logging.getLogger(__name__)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


class FedSchatten(Base):
    """Vorgerechnetes Ergebnis einer eigenen Session mit dem Code-Stand `fingerabdruck` (noch NICHT angezeigt)."""
    __tablename__ = "fed_schatten"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerabdruck: Mapped[str] = mapped_column(String(32), index=True)
    schnappschuss_json: Mapped[str] = mapped_column(Text)
    gerechnet_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedEventNeu(Base):
    """STILLGELEGT 03.12.2026 (s. oben): frueherer Admin-Knopf je Event. Nur noch Altbestand, wird nicht gelesen."""
    __tablename__ = "fed_event_neu"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerabdruck: Mapped[str] = mapped_column(String(32))
    am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    admin_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    admin_name: Mapped[str | None] = mapped_column(String(120), nullable=True)


def tabellen_anlegen(conn) -> None:
    FedSchatten.__table__.create(bind=conn, checkfirst=True)
    FedEventNeu.__table__.create(bind=conn, checkfirst=True)


def schnappschuss_laden(z: FedSchatten) -> dict | None:
    try:
        return json.loads(z.schnappschuss_json)
    except (TypeError, ValueError):
        return None


def extra_fps(db: Session, event_id: int | None) -> set[str] | None:
    """Fuer die Wertung laufender Events: zusaetzlich gueltige Staende NUR aus geltenden Fassungen mit
    `auch_laufende_events` (sonst gilt dort der Stand zum Event-Beginn, netzprofil.zaehlt). Je Event gibt es keine
    eigene Ausnahme mehr (03.12.2026)."""
    from . import netzprofil
    return netzprofil.auch_laufende_fps() or None
