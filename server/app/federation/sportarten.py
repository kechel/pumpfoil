"""Sportarten im Austausch je Knoten (Jan 20.11.2026: „einschraenkung auf nur sessions einer bestimmten sportart
(und entsprechenden entfernen falls eine session nachtraeglich z.b. von pumpfoil auf wingfoil geaendert wird)").

Betreiber-Einstellung `fed_sportarten` = {"raus": [...] | null, "rein": [...] | null} (null = alle):
  * raus — welche Sessions DIESER Knoten ins Netz gibt (Stufe 1, damit auch Stufe 2 und Relay). Wird eine Session
    nachtraeglich umklassifiziert (z. B. pumpfoil -> wingfoil), markiert der Trigger auf `sessions` ihren Fahrer; im naechsten
    Takt faellt sie aus dem Soll-Stand und geht als Loeschmarke (`loeschung_session`) an alle, die sie hatten — mit Rueckruf
    an REST-Anbieter. Zurueck auf eine erlaubte Sportart: kommt wieder.
  * rein — welche Sessions dieser Knoten von anderen ANNIMMT. Andere werden nicht gespeichert (wie geloescht behandelt) und
    deshalb auch nicht weitergereicht (ein reiner Pumpfoil-Knoten in der Mitte reicht keine Wingfoil-Sessions durch).
Aendert der Betreiber die Liste: `raus` -> Vollabgleich (Marke 0); `rein` enger -> vorhandene fremde Sessions anderer
Sportarten werden entfernt; `rein` weiter -> Abgleich mit allen Partnern ab Anfang (die Sessions kommen neu).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)
SCHLUESSEL = "fed_sportarten"
# = web/src/lib/sportClass.ts SPORTS (Stand 20.11.2026)
BEKANNT = ("pumpfoil", "wingfoil", "kitefoil", "parawing", "kitesurf", "windsurf", "snowkite", "kite_atb", "kitebuggy",
           "surf_downwind", "surf_wave", "sup_paddle", "sup", "wakethief", "towed", "efoil", "foildrive", "foil_scoot", "other")


def lesen(db: Session) -> dict:
    from .auftritt import _lesen
    d = _lesen(db, SCHLUESSEL, {}) or {}
    out = {}
    for k in ("raus", "rein"):
        v = d.get(k)
        out[k] = sorted({str(x) for x in v if str(x) in BEKANNT}) if isinstance(v, list) else None
    return out


def _menge(db: Session, richtung: str) -> set[str] | None:
    v = lesen(db)[richtung]
    return None if v is None else set(v)


def raus_filter(db: Session):
    """Funktion sport -> bool fuer den Soll-Stand (einmal je Takt gelesen)."""
    m = _menge(db, "raus")
    return (lambda s: True) if m is None else (lambda s: (s or "pumpfoil") in m)


def rein_ok(db: Session, sport: str | None) -> bool:
    m = _menge(db, "rein")
    return m is None or (sport or "pumpfoil") in m


def setzen(db: Session, raus: list | None, rein: list | None, admin_id: int | None = None) -> dict:
    from .auftritt import InstEinstellung, _jetzt
    from .modelle import FedFremdSession, FedPartner
    from .reihenfolge import FedBelegStand

    def pruef(v):
        if v is None:
            return None
        if not isinstance(v, list) or not v:
            raise ValueError("mindestens eine Sportart oder null (= alle)")
        fremd = [x for x in v if x not in BEKANNT]
        if fremd:
            raise ValueError(f"unbekannte Sportart(en): {', '.join(map(str, fremd))}")
        return sorted(set(v))

    neu = {"raus": pruef(raus), "rein": pruef(rein)}
    alt = lesen(db)
    e = db.get(InstEinstellung, SCHLUESSEL) or InstEinstellung(schluessel=SCHLUESSEL, wert_json="{}")
    e.wert_json, e.geaendert_at = json.dumps(neu), _jetzt()
    if hasattr(e, "geaendert_von"):
        e.geaendert_von = admin_id
    db.add(e)
    folgen = []
    if neu["raus"] != alt["raus"]:
        from . import geaendert
        geaendert.nutzer_markieren(db, [0])          # Marke 0 = Vollabgleich (portioniert)
        folgen.append("Vollabgleich der eigenen Sessions")
    a_rein = set(alt["rein"]) if alt["rein"] is not None else None
    n_rein = set(neu["rein"]) if neu["rein"] is not None else None
    if n_rein is not None and (a_rein is None or not n_rein >= a_rein):
        weg = db.query(FedFremdSession).filter(FedFremdSession.sport.notin_(n_rein)).all()
        from .ereignisse import melden
        for f in weg:
            p = db.get(FedPartner, f.partner_id)
            melden(db, "rueckruf.session", {"heimat": p.instanz if p else None, "session_uuid": f.session_uuid})
            db.delete(f)
        folgen.append(f"{len(weg)} fremde Sessions anderer Sportarten entfernt")
    if a_rein is not None and (n_rein is None or not a_rein >= n_rein):
        # weiter geworden: die bisher verworfenen Sessions muessen neu kommen -> Abgleich ab Anfang. Der Reihenfolge-Stand
        # verworfener Sessions muss weg, sonst gilt derselbe Beleg beim Wiederholen als „schon bekannt".
        bekannt = {u for (u,) in db.query(FedFremdSession.session_uuid)}
        n = 0
        for st in db.query(FedBelegStand).filter(FedBelegStand.familie == "session"):
            if st.schluessel not in bekannt:
                db.delete(st)
                n += 1
        for p in db.query(FedPartner):
            p.cursor, p.relay_cursor = 0, 0
        folgen.append(f"Abgleich mit allen Partnern ab Anfang ({n} Reihenfolge-Eintraege zurueckgesetzt)")
    db.commit()
    log.info("Federation: Sportarten %s (vorher %s) — %s", neu, alt, "; ".join(folgen) or "keine Folgen")
    return {**neu, "folgen": folgen}
