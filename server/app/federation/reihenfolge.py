"""Reihenfolge signierter Eintraege je Herkunft (12.11.2026) — Schutz gegen wieder eingespielte alte Belege.

Anlass (Konformitaets-Auftrag Punkt 2: „wiederholt eingespielte alte Nachricht", „Loeschmarke und danach derselbe
Eintrag erneut"): Ueber Relay-Stufe 2 reichen Knoten fremde, von der Heimat signierte Eintraege weiter. Ohne
Zeitangabe im Beleg koennte ein Weiterreicher einen ALTEN gueltigen Beleg erneut schicken — eine geloeschte Session
lebte wieder auf, aeltere Kennzahlen ueberschrieben neuere. Deshalb traegt jeder Beleg `signiert` (UTC, Mikrosekunden,
Uhr der Heimat), und der Empfaenger merkt sich je (Herkunft, Familie, Schluessel) den neuesten. Aelter -> ohne
Wirkung; gleich -> derselbe Eintrag, ohne Wirkung (idempotent); neuer -> gilt. Loeschmarken zaehlen mit, die Zeile
bleibt also nach dem Loeschen stehen (nur Zeitstempel und Kennung, keine Inhalte).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base
from .konform import entscheiden  # noqa: F401  reine Regel, auch fuer die Pruefvektoren (ohne DB)

FAMILIE = {"session": "session", "loeschung_session": "session", "nutzer": "nutzer", "loeschung_nutzer": "nutzer",
           "teilnahme": "teilnahme", "loeschung_teilnahme": "teilnahme",
           "details": "details", "loeschung_details": "details",      # Stufe 2 netzweit (20.11.2026)
           "event_nutzer": "event_nutzer", "loeschung_event_nutzer": "event_nutzer",        # Event-Daten (20.11.2026)
           "event_session": "event_session", "loeschung_event_session": "event_session",
           "team": "team", "loeschung_team": "team",
           "plattform": "plattform", "loeschung_plattform": "plattform",
           "team_mitglied": "team_mitglied", "loeschung_team_mitglied": "team_mitglied",
           "name": "name", "loeschung_name": "name", "spot": "spot", "loeschung_spot": "spot",
           "spotnotiz": "spotnotiz", "loeschung_spotnotiz": "spotnotiz", "s2_erreichbar": "s2_erreichbar",
           # Likes + Kommentare netzweit (sozial_netz.py, 02.12.2026)
           "kommentar": "kommentar", "loeschung_kommentar": "kommentar",
           "kommentar_in": "kommentar_in", "loeschung_kommentar_in": "kommentar_in",
           "like_in": "like_in", "loeschung_like_in": "like_in",
           "meldung_in": "meldung_in", "loeschung_meldung_in": "meldung_in"}    # Plattform-Kennung ueber das Relay                    # Team im Netz ueber das Relay (27.11.2026)


class FedBelegStand(Base):
    __tablename__ = "fed_beleg_stand"
    herkunft: Mapped[str] = mapped_column(String(253), primary_key=True)
    familie: Mapped[str] = mapped_column(String(16), primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(80), primary_key=True)
    signiert: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # R2-F26 (22.11.2026): nach Entfernen/Blockieren bleibt der Stand stehen; beim Neuabgleich (E3 „neu_holen", Cursor 0)
    # gilt dann auch eine GLEICH alte Fassung einmal wieder (aeltere weiterhin nicht).
    gleich_ok: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


_LETZT = [datetime.min.replace(tzinfo=timezone.utc)]


def jetzt() -> str:
    """UTC mit Mikrosekunden, je Prozess streng steigend — zwei Aenderungen derselben Session in einer Sekunde duerfen
    sich nicht gegenseitig als „gleich alt" verwerfen."""
    from datetime import timedelta
    t = max(datetime.now(timezone.utc), _LETZT[0] + timedelta(microseconds=1))
    _LETZT[0] = t
    return t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _zeit(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except ValueError:
        return None


def pruefen(db: Session, p, art: str, k: str, d: dict | None, signiert: str | None = None) -> bool:
    """True = einspielen, False = aelter oder gleich alt wie Bekanntes (ohne Wirkung). Merkt den neuen Stand.
    `signiert` (01.12.2026, A19): Zeit eines frueher schon geprueften Belegs, dessen Rohform nicht aufgehoben wurde."""
    fam = FAMILIE.get(art)
    if fam is None:
        return True
    if signiert is not None:
        t = _zeit(signiert)
    else:
        from .stufe1 import beleg_pruefen
        b = beleg_pruefen((d or {}).get("beleg"), p.schluessel) if d else None
        t = _zeit(b.get("signiert")) if b else None
    alt = db.get(FedBelegStand, (p.instanz, fam, k))
    wieder = alt is not None and alt.gleich_ok and t is not None and t >= alt.signiert.astimezone(timezone.utc)
    if not wieder and not entscheiden(alt.signiert if alt is not None else None, t, bool(getattr(p, "nur_relay", False))):
        return False
    if alt is not None and alt.gleich_ok and t is not None:
        alt.gleich_ok = False
    if t is None:
        return True
    if alt is None:
        db.add(FedBelegStand(herkunft=p.instanz, familie=fam, schluessel=k, signiert=t))
    else:
        alt.signiert = t
    return True
