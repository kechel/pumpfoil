"""Stufe 2 netzweit (Jan 20.11.2026): „ich will das nutzer auch 'lvl2 federation weit' freigeben koennen, aber eben
nur ueber lvl2 verbindungen wenn es welche gibt, die auswahl je node wuerde ich sogar erstmal weglassen, die macht erst
sinn bei lvl3".

  * Zustimmung je Fahrer: settings_json["fed_details_netzweit"] (bool). Setzt „netzweit" (Stufe 1, relay2) voraus und
    schaltet es mit ein — Details ohne die Session (Stufe 1) gibt es beim Empfaenger nicht. Widerruf von „netzweit"
    nimmt auch diese Zustimmung zurueck. Register-Art `details_netzweit`.
  * Heimat: Details gehen an ALLE direkten Partner, denen wir Stufe 2 geben (wie eine Freigabe je Partner), dazu ein
    von der Heimat signierter Beleg der Details OHNE Puls (`beleg_art("details", uuid, …)`), auch im eigenen Relay-Log.
    Faellt die Zustimmung weg oder die Session aus Stufe 1: signierte Loeschmarke `loeschung_details`, gleicher Weg.
  * Weiterreichen NUR ueber Stufe-2-Verbindungen: ein Knoten gibt Detail-Eintraege seines Relay-Logs nur an Partner, denen
    er selbst Stufe 2 gibt, und nimmt sie nur von solchen an (relay2.ausgabe/einspielen). Stufe-1-Knoten bekommen sie nie
    und koennen sie deshalb auch nicht weitergeben. Weiterreicher koennen nichts aendern (Beleg der Heimat).
  * Puls reist mit, wenn Fahrer UND Heimat-Knoten ihn federationsweit erlauben (netzprivat.py, seit 01.12.2026;
    vorher nie netzweit); ein Knoten mit Puls aus nimmt ihn nicht an.
"""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

SCHLUESSEL = "fed_details_netzweit"
META = {"heimat", "art", "schluessel", "signiert", "netzweit"}

log = logging.getLogger(__name__)


def zustimmung(u) -> bool:
    try:
        return json.loads(u.settings_json or "{}").get(SCHLUESSEL) is True
    except (ValueError, AttributeError):
        return False


def zustimmung_setzen(db: Session, u, an: bool, weg: str = "web", details: dict | None = None) -> dict:
    """Aufrufer committet nicht selbst — hier wird committet (wie relay2.zustimmung_setzen)."""
    from . import relay2
    from .register import eintragen
    if an and relay2.zustimmung(u) is not True:
        relay2.zustimmung_setzen(db, u, True, weg=weg, details=details)   # Voraussetzung: Stufe 1 netzweit (Register + commit)
        db.refresh(u)
    s = json.loads(u.settings_json or "{}")
    s[SCHLUESSEL] = bool(an)
    u.settings_json = json.dumps(s)
    eintragen(db, u.id, "details_netzweit", "erteilt" if an else "widerrufen", details=details, weg=weg)
    from . import fedweit                              # Stufe 2 netzweit = automatisch bei Events (01.12.2026)
    if not an:
        fedweit.auto_beenden(db, u, weg=weg)
    db.commit()
    if an:
        try:
            fedweit.auto_teilnahmen(db, nur={u.id})
        except Exception:  # noqa: BLE001 — der Abgleich-Takt holt es nach
            db.rollback()
            log.exception("Federation: automatische Event-Teilnahme fuer %s", u.id)
    return {"details_netzweit": bool(an), "fed_global": relay2.zustimmung(u)}


def nutzer_ids(db: Session) -> set[int]:
    """Fahrer mit Zustimmung (und „netzweit"), ohne Jugend/Widerspruch."""
    from .. import models
    from .jugend import raus_ids
    from .relay2 import zustimmung as z1
    raus = raus_ids(db)
    out = set()
    for u in db.query(models.User).filter(models.User.settings_json.like(f"%{SCHLUESSEL}%")):
        if u.id not in raus and zustimmung(u) and z1(u) is True:
            out.add(u.id)
    return out


def s2_partner_ids(db: Session) -> list[int]:
    """Direkte Partner, denen wir Stufe 2 geben (aktiv, nicht nur weitergereicht)."""
    from .modelle import FedPartner, stufe_mindestens
    return [p.id for p in db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True),
                                                      stufe_mindestens(2))]


def partner_s2(p) -> bool:
    """Gilt zwischen uns und p Stufe 2? 01.12.2026 (Review A15 / S5R-L2): die WIRKSAME Stufe (kleinerer Wert aus unserer
    stufe_max und seiner stufe_gegen), wie s2_partner_ids. Vorher nur unsere stufe_max — Details, Event-Daten,
    Team-Beitritte und das S2-Signal gingen so auch an Partner, die nur Stufe 1 annehmen (ehrliche verwarfen sie), und
    wir nahmen sie von dort an. Solange stufe_gegen unbekannt ist (vor der ersten signierten /netz-Antwort eines neuen
    Partners), gilt unsere stufe_max."""
    from .modelle import wirksame_stufe
    return p is not None and bool(p.aktiv) and not getattr(p, "nur_relay", False) and wirksame_stufe(p) >= 2


def beleg_ok(b: dict | None, heimat: str, schluessel_heimat: str | None, art: str, k: str) -> dict | None:
    from .stufe1 import beleg_pruefen
    inhalt = beleg_pruefen(b, schluessel_heimat)
    if not inhalt or inhalt.get("heimat") != heimat or inhalt.get("art") != art or inhalt.get("schluessel") != k:
        return None
    return inhalt


# ------------------------------------------------------------------ Puls bei einem Knoten mit Puls aus (A19, 01.12.2026)
# Abwaegung (Review A19 / S234-L2, S5R-L4): Die Heimat signiert EINEN Detail-Beleg — mit Puls, wenn Fahrer und Heimat ihn
# federationsweit erlauben. Ein Knoten mit Puls aus kann ihn nicht kuerzen (Signatur). Bisher legte er den Beleg samt
# Puls trotzdem in sein Relay-Log und hielt ihn roh bis 2 Tage in fed_details_wartend. Jetzt:
#   * er reicht Belege MIT Puls nicht weiter (Relay-Log, direkte Weitergabe _netz_weiter) — sein Admin hat entschieden,
#     dass Puls nicht ueber diesen Knoten laeuft, auch nicht unterwegs;
#   * wartende Details aus solchen Belegen hebt er nur geprueft und ohne Puls auf („vorgeprueft"), nicht roh;
#   * Belege OHNE Puls laufen wie bisher.
# Preis: Knoten hinter ihm, die nur ueber ihn erreichbar sind, bekommen die Details dieser Session ueber diesen Weg gar
# nicht (auch nicht ohne Puls). Abhilfe ohne diesen Preis waere ein zweiter Heimat-Beleg ohne Puls — Protokollaenderung,
# offen (Review A19).
def hat_puls(inhalt: dict | None) -> bool:
    if not isinstance(inhalt, dict):
        return False
    if inhalt.get("kurven"):
        return True
    return any(isinstance(l, dict) and l.get("hr") for l in inhalt.get("lauf_tempo") or [])


def puls_weiter_ok(db, inhalt: dict | None) -> bool:
    """Darf dieser Knoten einen (geprueften) Detail-Beleg weiterreichen? Nein, wenn er Puls traegt und der Knoten Puls aus hat."""
    from .netzprivat import knoten
    return bool(knoten(db)["puls"]) or not hat_puls(inhalt)


def details_aus_beleg(inhalt: dict) -> dict:
    """Puls bleibt drin, wenn die Heimat ihn mitgeschickt hat (Fahrer + Heimat-Knoten erlauben ihn federationsweit,
    01.12.2026) UND unser Knoten Puls annimmt."""
    from .netzprivat import knoten
    from .stufe2 import ERLAUBT_DETAILS, ohne_puls
    d = {x: v for x, v in inhalt.items() if x in ERLAUBT_DETAILS}
    return d if knoten()["puls"] else ohne_puls(d)
