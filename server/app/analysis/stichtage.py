"""Analyse-Aenderungen mit Gueltigkeit nach SESSION-Startzeit (02.12.2026).

Jan, 02.12.2026: „wir brauchen 'neue analyse mit gueltigkeit erst ab datum x.y.' falls wir aenderungen nicht rueckwirkend
haben wollen, und die analyse soll je nach session-datum die entsprechende version verwenden, wenn ich dann eine neue
analyse rueckwirkend will muss ich halt ein datum in der vergangenheit festlegen".

Regel:
  * Jede Analyse-Aenderung, die NICHT rueckwirkend gelten soll, bekommt hier einen Eintrag mit `ab` = Live-Zeitpunkt
    (UTC, minutengenau — nicht Mitternacht: sonst springen schon gerechnete Sessions des Tages, Memory
    sprint-nie-rueckwirkend). Der Code verzweigt mit `gilt(id, session.started_at)`: alter Weg fuer aeltere Sessions,
    neuer fuer neuere — auch bei Reanalyse, Nachrechnen und Events.
  * Rueckwirkend gewollt = `ab` in der Vergangenheit (z. B. vor der ersten Session) oder gar keine Weiche.
  * `ab` eines bestehenden Eintrags nie verschieben; eine weitere Aenderung bekommt einen eigenen Eintrag.
  * `text`/`text_en`: kurz, erklaert die Aenderung (fuer Betreiber und Aenderungshinweise).

Wer Ergebnisse nachrechnen will, kann sich an der Liste orientieren: Sessions vor dem fruehesten `ab` neuer Eintraege
rechnen mit dem neuen Code genauso wie mit dem alten und muessen nicht nachgerechnet werden.

Ohne Startzeit (`started_at` None): IMMER der alte Weg — nie versehentlich neu (so hielt es sprint.version_fuer schon).
"""
from __future__ import annotations

from datetime import datetime, timezone

EINTRAEGE: tuple[dict, ...] = (
    {"id": "sprint_v7", "ab": "2026-11-18T07:00:00Z",
     "text": "Sprint-Strecke als Mischung aus Uhr-Tempo und geglaetteten Positionen (Sprint-Fassung 7).",
     "text_en": "Sprint distance as a mix of watch speed and smoothed positions (sprint version 7)."},
)


def _zeit(s: str) -> datetime:
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


_NACH_ID = {e["id"]: e for e in EINTRAEGE}


def ab(id_: str) -> datetime:
    """Stichtag eines Eintrags (UTC). KeyError fuer unbekannte ids — ein Tippfehler darf nie still „gilt nie" heissen."""
    return _zeit(_NACH_ID[id_]["ab"])


def gilt(id_: str, started_at: datetime | None) -> bool:
    """Gilt die Aenderung `id_` fuer eine Session mit diesem Start? Ohne Start: nein (alter Weg)."""
    if started_at is None:
        return False
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    return started_at >= ab(id_)


def liste() -> list[dict]:
    """Fuer Fassung/Anzeige: [{id, ab, text, text_en}] nach `ab` sortiert."""
    return sorted((dict(e) for e in EINTRAEGE), key=lambda e: e["ab"])


def neue_seit(vorher: list[dict] | None) -> list[dict]:
    """Eintraege, die gegenueber einer frueheren Liste (z. B. der vorigen Fassung) neu sind oder ein anderes `ab` haben."""
    alt = {str(e.get("id")): str(e.get("ab")) for e in (vorher or []) if isinstance(e, dict)}
    return [e for e in liste() if alt.get(e["id"]) != e["ab"]]
