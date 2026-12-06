"""Signierte Bestandslisten der Heimat (22.11.2026 — Security-Review 2, R2-F26, Jan: Loesung b; Protokoll 7).

Problem: Ueber Relay-Stufe 2 kommen Eintraege fremder Heimaten, die wir nie direkt fragen. Ein Weiterreicher konnte beim
ERSTKONTAKT alte, laengst geloeschte Fassungen schicken (wir kannten noch keinen Stand) und Loeschmarken einfach
zurueckhalten — geloeschte Daten lebten so unbegrenzt weiter.

Loesung: Jede Heimat signiert regelmaessig (alle BAU_S, sonst bei Bedarf) eine datierte Liste ihres aktuell
ausgelieferten Relay-Bestands — je Familie nur (Netz-Kennung/Schluessel, Signierzeit), keine Inhalte. Knoten holen die
Listen bei ihren direkten Partnern (`/fed/v1/bestaende` = Verzeichnis, `/fed/v1/bestand/<heimat>` = Liste), pruefen
Signatur und `signiert`-Zeit gegen den Schluessel der Heimat, und reichen gueltige weiter (sie liegen in fed_bestand).
Eine Liste gilt nur, wenn sie neuer ist als die zuletzt gesehene und hoechstens FRISCH_S alt.

Empfaenger, fuer Relay-Herkuenfte (nur_relay; direkte Partner liefern geordnet und antwort-signiert ueber /changes):
  * Eintraege dieser Herkunft, die nicht auf der Liste stehen und nicht NACH der Liste signiert wurden: loeschen (wie
    eine Loeschmarke); der Stand (fed_beleg_stand) wird auf die Listenzeit gesetzt -> alte Fassungen gelten nicht mehr.
  * Fuer gelistete Eintraege wird der Stand auf knapp vor deren Signierzeit gehoben -> aeltere Fassungen gelten nicht.
  * Ohne gueltige Liste seit AUSLAUF_S (7 Tage; fuer neue Herkuenfte ab dem Anlegen) werden ihre Daten geloescht.
Abwaegung (Jan: „kein Datenverlust bei kurzem Ausfall der Heimat, aber auch kein unbegrenztes Weiterleben"): neue
Relay-Eintraege werden NICHT zurueckgelegt, bis eine Liste da ist — sonst saehe man Fahrer einer Heimat erst nach bis
zu einem Tag. Ein alter Beleg beim Erstkontakt lebt dadurch hoechstens bis zur naechsten Liste (Stunden), eine
zurueckgehaltene Loeschmarke ebenso; faellt die Heimat aus, bleiben ihre Daten 7 Tage und verschwinden dann.
Groesse: ~60 Byte je Eintrag (5000 Sessions ~ 300 KB je Tag und Partner); bei deutlich mehr: in Bloecke je Hash-Praefix
teilen (nicht gebaut).
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base
from . import konfig

log = logging.getLogger(__name__)
FAMILIEN = ("session", "nutzer", "teilnahme", "details", "event_nutzer", "event_session", "team", "plattform", "team_mitglied", "name", "spot", "spotnotiz")   # team/plattform: 27.11.2026
BAU_S = 6 * 3600                 # eigene Liste hoechstens so alt ausliefern
FRISCH_S = 2 * 86400             # aeltere Listen gelten nicht
AUSLAUF_S = 7 * 86400            # ohne gueltige Liste: Daten der Relay-Herkunft weg
HOLEN_S = 3600                   # je Partner hoechstens stuendlich nach neuen Listen fragen
_ZULETZT: dict[int, float] = {}


class FedBestand(Base):
    """Zuletzt gesehene gueltige Bestandsliste je Heimat (auch die eigene) — zum Abgleich und zum Weiterreichen."""
    __tablename__ = "fed_bestand"
    herkunft: Mapped[str] = mapped_column(String(253), primary_key=True)
    erstellt: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    beleg_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _zeit(s) -> datetime | None:
    from .reihenfolge import _zeit as z
    return z(s)


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ Heimat: eigene Liste
def bauen(db: Session) -> dict:
    """Aus dem eigenen Relay-Log (herkunft = wir): je (Familie, Schluessel) der neueste Eintrag; Loeschmarken fehlen."""
    from .relay2 import FedRelayLog
    from .reihenfolge import FAMILIE
    ich = konfig.instanz()
    neu: dict[tuple[str, str], tuple[str, str]] = {}
    for art, k, daten in (db.query(FedRelayLog.art, FedRelayLog.schluessel, FedRelayLog.daten_json)
                          .filter(FedRelayLog.herkunft == ich).order_by(FedRelayLog.id)):
        fam = FAMILIE.get(art)
        if fam is None:
            continue
        neu[(fam, k)] = (art, daten)
    fam_out: dict[str, list] = {f: [] for f in FAMILIEN}
    for (fam, k), (art, daten) in neu.items():
        if art.startswith("loeschung_") or fam not in fam_out:
            continue
        try:
            sig = json.loads(json.loads(daten).get("beleg", {}).get("inhalt") or "{}").get("signiert")
        except (ValueError, TypeError, AttributeError):
            sig = None
        fam_out[fam].append([k, sig])
    for v in fam_out.values():
        v.sort()
    from .stufe1 import beleg_art
    return beleg_art("bestand", ich, {"familien": fam_out})


def eigene(db: Session) -> FedBestand:
    """Eigene Liste, neu gebaut, wenn aelter als BAU_S."""
    ich = konfig.instanz()
    z = db.get(FedBestand, ich)
    if z is not None and (_jetzt() - z.erstellt).total_seconds() < BAU_S:
        return z
    b = bauen(db)
    t = _zeit(json.loads(b["inhalt"])["signiert"])
    z = z or FedBestand(herkunft=ich, erstellt=t, beleg_json="{}", at=_jetzt())
    z.erstellt, z.beleg_json, z.at = t, json.dumps(b), _jetzt()
    db.add(z)
    db.commit()
    return z


def verzeichnis(db: Session, fuer: str) -> dict:
    eigene(db)
    return {"bestaende": {z.herkunft: z.erstellt.isoformat() for z in db.query(FedBestand)
                          if z.herkunft != fuer and (_jetzt() - z.erstellt).total_seconds() < FRISCH_S}}


# ------------------------------------------------------------------ Empfaenger
def _schluessel_von(db: Session, herkunft: str) -> str | None:
    from .events import gastgeber_schluessel
    return gastgeber_schluessel(db, herkunft)


def pruefen(db: Session, herkunft: str, b: dict) -> tuple[datetime, dict] | None:
    """(erstellt, Familien) einer gueltigen, frischen, neueren Liste dieser Heimat, sonst None."""
    from .stufe1 import beleg_pruefen
    k = _schluessel_von(db, herkunft)
    inhalt = beleg_pruefen(b, k) if k else None
    if not inhalt or inhalt.get("heimat") != herkunft or inhalt.get("art") != "bestand" or inhalt.get("schluessel") != herkunft:
        return None
    t = _zeit(inhalt.get("signiert"))
    if t is None or abs((_jetzt() - t).total_seconds()) > FRISCH_S:
        return None
    alt = db.get(FedBestand, herkunft)
    if alt is not None and t <= alt.erstellt.astimezone(timezone.utc):
        return None
    fam = inhalt.get("familien")
    if not isinstance(fam, dict):
        return None
    return t, fam


def annehmen(db: Session, herkunft: str, b: dict) -> bool:
    """Gueltige Liste speichern (zum Weiterreichen) und, fuer eine Relay-Herkunft, den Bestand abgleichen."""
    from .modelle import FedPartner
    if herkunft == konfig.instanz():
        return False
    erg = pruefen(db, herkunft, b)
    if erg is None:
        return False
    t, fam = erg
    z = db.get(FedBestand, herkunft) or FedBestand(herkunft=herkunft, erstellt=t, beleg_json="{}", at=_jetzt())
    z.erstellt, z.beleg_json, z.at = t, json.dumps(b), _jetzt()
    db.add(z)
    p = db.query(FedPartner).filter_by(instanz=herkunft).first()
    if p is not None and p.nur_relay:
        abgleichen(db, p, t, fam)
    db.commit()
    return True


def _lokal(db: Session, p) -> dict[str, set[str]]:
    from .event_daten import FedEventDaten
    from .modelle import FedFremdNutzer, FedFremdSession, FedFremdTeam, FedFremdTeilnahme
    from .teams_beitritt import FedFremdTeamMitglied
    from .modelle import FedFremdName, FedFremdSpot, FedFremdSpotNotiz
    return {
        "plattform": {"plattform"} if p.plattform_json else set(),
        "team_mitglied": {k for (k,) in db.query(FedFremdTeamMitglied.schluessel).filter_by(partner_id=p.id)},
        "name": {k for (k,) in db.query(FedFremdName.remote_id).filter_by(partner_id=p.id)},
        "spot": {k for (k,) in db.query(FedFremdSpot.remote_id).filter_by(partner_id=p.id)},
        "spotnotiz": {k for (k,) in db.query(FedFremdSpotNotiz.schluessel).filter_by(partner_id=p.id)},
        "team": {k for (k,) in db.query(FedFremdTeam.remote_id).filter_by(partner_id=p.id)},
        "session": {k for (k,) in db.query(FedFremdSession.session_uuid).filter_by(partner_id=p.id)},
        "details": {k for (k,) in db.query(FedFremdSession.session_uuid).filter(FedFremdSession.partner_id == p.id,
                                                                                 FedFremdSession.details_json.isnot(None))},
        "nutzer": {k for (k,) in db.query(FedFremdNutzer.remote_id).filter_by(partner_id=p.id)},
        "teilnahme": {k for (k,) in db.query(FedFremdTeilnahme.schluessel).filter_by(partner_id=p.id)},
        "event_nutzer": {k for (k,) in db.query(FedEventDaten.schluessel).filter_by(partner_id=p.id, art="nutzer")},
        "event_session": {k for (k,) in db.query(FedEventDaten.schluessel).filter_by(partner_id=p.id, art="session")},
    }


def _weg(db: Session, p, fam: str, k: str) -> None:
    from . import stufe1
    from .event_daten import FedEventDaten
    from .fedweit import teilnahme_einspielen
    from .modelle import FedFremdSession
    if fam == "session":
        stufe1._session(db, p, k, None)
    elif fam == "details":
        f = db.query(FedFremdSession).filter_by(partner_id=p.id, session_uuid=k).first()
        if f is not None:
            f.details_json, f.stufe = None, 1
    elif fam == "nutzer":
        stufe1._rueckruf_fahrer(db, p, k)
        stufe1._nutzer(db, p, k, None)
    elif fam == "teilnahme":
        teilnahme_einspielen(db, p, k, None)
    elif fam == "team":
        stufe1._team(db, p, k, None)
    elif fam == "plattform":
        p.plattform_json = None
    elif fam == "team_mitglied":
        from .teams_beitritt import einspielen as _tm
        _tm(db, p, k, None)
    elif fam == "name":
        stufe1._name(db, p, k, None)
    elif fam == "spot":
        stufe1._spot(db, p, k, None)
    elif fam == "spotnotiz":
        stufe1._spotnotiz(db, p, k, None)
    elif fam in ("event_nutzer", "event_session"):
        db.query(FedEventDaten).filter_by(partner_id=p.id, schluessel=k).delete(synchronize_session=False)


def abgleichen(db: Session, p, erstellt: datetime, fam_liste: dict) -> int:
    """Bestand einer Relay-Herkunft gegen ihre Liste: Fehlendes loeschen, Staende heben. Gibt die Zahl der Loeschungen."""
    from .reihenfolge import FedBelegStand
    lokal = _lokal(db, p)
    n = 0
    for fam in FAMILIEN:
        if fam not in fam_liste:
            continue        # Liste einer aelteren Fassung ohne diese Familie (z. B. `team` vor 27.11.2026): nichts loeschen
        gelistet: dict[str, datetime | None] = {}
        for x in fam_liste.get(fam) or []:
            if isinstance(x, list) and len(x) == 2 and isinstance(x[0], str):
                gelistet[x[0]] = _zeit(x[1])
        for k in lokal.get(fam, set()) - set(gelistet):
            st = db.get(FedBelegStand, (p.instanz, fam, k))
            if st is not None and st.signiert.astimezone(timezone.utc) > erstellt:
                continue                         # nach der Liste neu signiert: bleibt
            _weg(db, p, fam, k)
            if st is None:
                db.add(FedBelegStand(herkunft=p.instanz, familie=fam, schluessel=k, signiert=erstellt))
            else:
                st.signiert, st.gleich_ok = erstellt, False
            n += 1
        for k, t in gelistet.items():
            if t is None:
                continue
            vor = t - timedelta(microseconds=1)  # die gelistete Fassung selbst gilt noch, aeltere nicht
            st = db.get(FedBelegStand, (p.instanz, fam, k))
            if st is None:
                db.add(FedBelegStand(herkunft=p.instanz, familie=fam, schluessel=k, signiert=vor))
            elif st.signiert.astimezone(timezone.utc) < vor:
                st.signiert = vor
    if n:
        log.info("Bestandsliste %s: %d Eintraege nicht (mehr) gelistet -> geloescht", p.instanz, n)
    return n


def auslaufen(db: Session) -> int:
    """Relay-Herkuenfte ohne gueltige Liste seit AUSLAUF_S: ihre Daten loeschen (Stand bleibt)."""
    from .blockade import fremdes_loeschen
    from .modelle import FedFremdNutzer, FedFremdSession, FedFremdTeam, FedPartner
    n = 0
    grenze = _jetzt() - timedelta(seconds=AUSLAUF_S)
    for p in db.query(FedPartner).filter(FedPartner.nur_relay.is_(True)):
        z = db.get(FedBestand, p.instanz)
        letzt = z.erstellt if z is not None else p.angelegt_at
        if letzt is None or letzt.astimezone(timezone.utc) > grenze:
            continue
        hat = (db.query(FedFremdSession.id).filter_by(partner_id=p.id).first()
               or db.query(FedFremdNutzer.id).filter(FedFremdNutzer.partner_id == p.id, FedFremdNutzer.user_id.is_(None)).first()
               or db.query(FedFremdTeam.id).filter_by(partner_id=p.id).first())
        if hat:
            log.warning("Bestandsliste: von %s seit %s keine gueltige Liste — Daten geloescht", p.instanz, letzt)
            fremdes_loeschen(db, p)
            n += 1
    if n:
        db.commit()
    return n


def holen(db: Session, p) -> int:
    """Beim direkten Partner neue Listen holen (hoechstens stuendlich). Gibt die Zahl der angenommenen Listen."""
    from . import signatur
    if time.time() - _ZULETZT.get(p.id, 0) < HOLEN_S:
        return 0
    _ZULETZT[p.id] = time.time()
    r = signatur.anfrage(p, "GET", "/fed/v1/bestaende", timeout=30)
    if r.status_code == 404:
        return 0
    if r.status_code != 200 or not signatur.antwort_pruefen(p, r):
        raise RuntimeError(f"Bestaende: HTTP {r.status_code}")
    n = 0
    for h, t in (r.json().get("bestaende") or {}).items():
        h = str(h).lower()
        if h == konfig.instanz():
            continue
        alt = db.get(FedBestand, h)
        tt = _zeit(t)
        if tt is None or (alt is not None and tt <= alt.erstellt.astimezone(timezone.utc)):
            continue
        r2 = signatur.anfrage(p, "GET", f"/fed/v1/bestand/{h}", timeout=60)
        if r2.status_code == 200 and signatur.antwort_pruefen(p, r2):
            try:
                n += bool(annehmen(db, h, r2.json()))
            except Exception:  # noqa: BLE001
                db.rollback()
                log.warning("Bestandsliste von %s ueber %s nicht angenommen", h, p.instanz, exc_info=True)
    return n
