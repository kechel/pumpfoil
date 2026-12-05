"""Zwei Geraete, eine Fahrt (Ski/Snowboard alpin, 05.12.2026).

Anlass: Jan im Skiurlaub nahm dieselbe Abfahrt mit Uhr UND Handy gleichzeitig auf — daraus wurden zwei Sessions, die
beide in Statistik und Rekorden zaehlten. Jan: „mach so, wie du es fuer sinnvoll haeltst".

Regel: zwei Aufnahmen DESSELBEN Nutzers von VERSCHIEDENEN Geraeten, beide Sportart-Gruppe `schnee`, die sich zu mindestens
`MIN_DECKUNG` der kuerzeren decken, sind dieselbe Fahrt. Die schwaechere bekommt `data_quality = "duplicate"`: sie bleibt
vollstaendig sichtbar, zaehlt aber nirgends mehr (Statistik, Rekorde, Spots — ueberall gilt nur `ok`). Der Besitzer
kann das jederzeit unter „Sportart/Datenqualitaet" zuruecksetzen; nichts wird geloescht.

Welche bleibt: die mit Puls, solange ihre Spur nicht deutlich duenner ist (>= `GPS_ANTEIL` der Punkte der anderen) —
Puls gibt es nur am Handgelenk, das Tempo liefern beide gleich. Sonst die mit mehr GPS-Punkten.

Bewusst NUR `schnee`: fuer Pumpfoil gibt es gewollte Paare (Handy am Brett + Uhr) und die Wertung je Lauf ist noch offen
(docs/TODO.md 15.11.2026 „Doppelte Laeufe aus paralleler Aufnahme nur einmal zaehlen" — dort gehoert die allgemeine
Loesung hin, die auch Puls und Spur kombiniert). Hier ist die Sache eindeutig: am Hang zeichnet niemand absichtlich doppelt
auf, um zu vergleichen, und es gibt (noch) keine Events.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy.orm import Session as DbSession

from . import models, sportprofil, storage

log = logging.getLogger(__name__)

GRUPPEN = ("schnee",)
MIN_DECKUNG = 0.6     # Anteil der kuerzeren Aufnahme, der zeitlich in der anderen liegt
GPS_ANTEIL = 0.8      # Puls-Aufnahme bleibt, solange sie mindestens so viele GPS-Punkte hat


def _gruppe(s) -> str | None:
    try:
        return sportprofil.profil(s.sport_class)["gruppe"]
    except (KeyError, TypeError):
        return None


def _ende(s):
    if s.ended_at is not None:
        return s.ended_at
    lm = storage.gps_last_ms(s.session_uuid)
    return s.started_at + timedelta(milliseconds=lm or 0)


def _deckung(a, b) -> float:
    a0, a1, b0, b1 = a.started_at, _ende(a), b.started_at, _ende(b)
    kurz = min((a1 - a0).total_seconds(), (b1 - b0).total_seconds())
    if kurz <= 0:
        return 0.0
    return max(0.0, (min(a1, b1) - max(a0, b0)).total_seconds()) / kurz


def _kennzahl(s) -> tuple[int, int]:
    """(GPS-Punkte, Pulswerte) der Rohspur — Puls steht in Spalte 4 (nie aus sessions.hr_samples, das ist meist leer)."""
    try:
        g = storage.load_gps(s.session_uuid)
    except Exception:  # noqa: BLE001
        return 0, 0
    return len(g), sum(1 for p in g if len(p) > 4 and p[4])


def bessere(a, b):
    """Die Aufnahme, die bleibt (s. Modulkopf)."""
    (ga, ha), (gb, hb) = _kennzahl(a), _kennzahl(b)
    if ha and not hb and ga >= GPS_ANTEIL * gb:
        return a
    if hb and not ha and gb >= GPS_ANTEIL * ga:
        return b
    return a if ga >= gb else b


def markieren(db: DbSession, s: models.Session, ausser: int | None = None) -> int | None:
    """Nach der Auswertung einer neuen Aufnahme: gibt es eine parallele desselben Nutzers (schnee), wird die schwaechere
    als Duplikat markiert. Gibt die id der markierten Session zurueck (oder None). Wirft nie.

    `ausser`: eine Aufnahme, die gleich in `s` aufgeht und deshalb kein Gegenueber ist — der Garmin-Import legt die
    Garmin-Session an, BEVOR unsere duenne Uhr-Aufnahme derselben Fahrt in ihr aufgeht (api/garmin.py
    `in_garmin_session_aufgehen`). Ohne das verlor die Garmin-Session gegen ihre eigene Vorlage (05.12.2026: Fahrt mit
    Uhr-App + Garmin-Datei + Handy, danach waren Garmin-Session UND Handy Duplikat, nichts zaehlte)."""
    try:
        if s.deleted or s.started_at is None or _gruppe(s) not in GRUPPEN or (s.data_quality or "ok") != "ok":
            return None
        S = models.Session
        ende = _ende(s)
        kandidaten = (db.query(S).filter(S.user_id == s.user_id, S.id != s.id, S.deleted.isnot(True),
                                         S.merged_into.is_(None), S.started_at < ende,
                                         S.started_at > s.started_at - timedelta(hours=12)).all())
        for o in kandidaten:
            if ausser is not None and o.id == ausser:
                continue
            if o.device_id == s.device_id and s.device_id is not None:
                continue      # dasselbe Geraet: Teile einer Fahrt (merge.py), keine Doppelaufnahme
            if _gruppe(o) not in GRUPPEN or (o.data_quality or "ok") != "ok" or _ende(o) <= s.started_at:
                continue
            if _deckung(s, o) < MIN_DECKUNG:
                continue
            weg = o if bessere(s, o) is s else s
            weg.data_quality = "duplicate"
            db.commit()
            log.info("doppelaufnahme: #%s als Duplikat von #%s markiert (user %s)",
                     weg.id, (s if weg is o else o).id, s.user_id)
            return weg.id
    except Exception as exc:  # noqa: BLE001 — darf die Auswertung nie kippen
        db.rollback()
        log.warning("doppelaufnahme: #%s nicht geprueft: %s", getattr(s, "id", None), exc)
    return None
