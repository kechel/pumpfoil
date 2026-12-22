"""Einreichfrist des Performance-Boards (Jan, 22.12.2026).

Regel, fuer ALLE Wege gleich (Uhr, Handy, Kontoverknuepfung, FIT/GPX/TCX): eine Session zaehlt im Performance-Board, wenn sie
spaetestens FRIST_TAGE nach ihrem Ende beim Server eingegangen ist. Fuer die erste Saison gilt eine Kulanz: alles, was vor
KULANZ_BIS eingeht, zaehlt — wer bis dahin dazukommt, holt die Saison 2027 vollstaendig nach. Hochladen geht immer, und
Bestenlisten, Rekorde, Events bleiben unberuehrt; nur Tagesplaetze, Saisonpunkte und Mitmach-Punkt lassen sie weg.

Eingang = Serverzeit: `eingang_at`, sonst `created_at`. `eingang_at` steht nur, wo die Zeile juenger ist als die Aufnahme:
Zusammenfuehren (spaetester Teil), Teilen (wie das Original), Verknuepfen zweier Aufnahmen derselben Fahrt (frueheste).
Ausnahme: ein Admin setzt `perf_ausnahme` (mit Notiz), dann zaehlt die Session trotzdem.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_

from . import models

FRIST_TAGE = 14
KULANZ_BIS = datetime(2027, 7, 1, tzinfo=timezone.utc)


def _aware(t: datetime | None) -> datetime | None:
    return t if t is None or t.tzinfo else t.replace(tzinfo=timezone.utc)


def eingang(s: models.Session) -> datetime | None:
    return _aware(s.eingang_at or s.created_at)


def rechtzeitig(s: models.Session) -> bool:
    """Innerhalb der Frist eingegangen (ohne Ausnahme)?"""
    e, ende = eingang(s), _aware(s.ended_at or s.started_at)
    if e is None or ende is None or e < KULANZ_BIS:
        return True
    return e <= ende + timedelta(days=FRIST_TAGE)


def zaehlt(s: models.Session) -> bool:
    return bool(s.perf_ausnahme) or rechtzeitig(s)


def bedingung():
    """Dieselbe Regel als SQL-Bedingung auf models.Session."""
    S = models.Session
    e = func.coalesce(S.eingang_at, S.created_at)
    return or_(S.perf_ausnahme.is_(True), e.is_(None), e < KULANZ_BIS,
               e <= func.coalesce(S.ended_at, S.started_at) + timedelta(days=FRIST_TAGE))


def stand(s: models.Session) -> str | None:
    """Fuer die Anzeige: None (zaehlt normal) | "zu_spaet" | "ausnahme" (zu spaet, aber von einem Admin zugelassen)."""
    if rechtzeitig(s):
        return None
    return "ausnahme" if s.perf_ausnahme else "zu_spaet"


def nach_zusammenfuehren(ziel: models.Session, teile: list[models.Session]) -> None:
    """Spaetester Teil zaehlt — sonst kaeme eine verspaetete Aufnahme ueber das Zusammenfuehren doch hinein."""
    zeiten = [t for t in map(eingang, teile) if t is not None]
    ziel.eingang_at = max(zeiten) if zeiten else None
    if any(x.perf_ausnahme for x in teile) and all(zaehlt(x) for x in teile):
        ziel.perf_ausnahme = True
        ziel.perf_ausnahme_notiz = next((x.perf_ausnahme_notiz for x in teile if x.perf_ausnahme), None)


def nach_verknuepfen(bleibt: models.Session, geht_auf: models.Session) -> None:
    """Zwei Aufnahmen DERSELBEN Fahrt: war eine rechtzeitig da, war es die Fahrt."""
    zeiten = [t for t in (eingang(bleibt), eingang(geht_auf)) if t is not None]
    if zeiten:
        bleibt.eingang_at = min(zeiten)
    if geht_auf.perf_ausnahme and not bleibt.perf_ausnahme:
        bleibt.perf_ausnahme, bleibt.perf_ausnahme_notiz = True, geht_auf.perf_ausnahme_notiz
