"""Empfaenger haelt nie mehr, als er selbst annimmt (Lauf 5, 13.11.2026).

Befund Lauf 5: node2 senkte seine Stufe fuer node1 auf 1 — die Spiegel verschwanden (403 -> Sender loescht), 446
Session-Details blieben aber liegen, bis der Sender die neue Grenze ueber /fed/v1/netz lernte (bis 10 min), und fuer
immer, wenn der Sender nicht mehr erreichbar ist oder eine alte Fassung faehrt. Jan 12.11.2026: „kein lvl darf mehr
daten uebertragen als dokumentiert und gewollt und noetig" — also raeumt der EMPFAENGER selbst auf, jeden Takt:

  stufe_max < 2  -> Session-Details (Stufe 2) des Partners entfernen, Stufe-1-Zeile bleibt
  stufe_max < 3  -> verschluesselte Backups (Stufe 3) des Partners loeschen, samt verpacktem Schluessel + Notfall-Hash
  stufe_max < 4  -> Spiegel (Stufe 4) des Partners loeschen (nicht bei Stufe 5 = eigener Betreiber)

01.12.2026 (Review A21): Massstab ist die Stufe, die WIR annehmen (modelle.nimmt_an) — ab 3 nur mit AVV, wie beim
Sender; ohne AVV gilt hoechstens 2. (Review A10): der Sicherungsschluessel faellt mit den Backups weg.

Das ist genau das dokumentierte „Stufe zurueck -> alles beim Partner geloescht", nur ohne auf den Sender zu warten.
Aufwand: je Partner drei Abfragen auf vorhandene Zeilen; im Normalfall gibt es nichts zu tun.
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from .modelle import (FedFremdSession, FedPartner, FedSicherungEin, FedSicherungSchluessel, FedSpiegelEin,
                      FedSpiegelKonto, avv_ok)

log = logging.getLogger(__name__)


def aufraeumen(db: Session) -> dict[str, int]:
    from . import stufe3, stufe4
    n = {"details": 0, "sicherung": 0, "spiegel": 0}
    for p in db.query(FedPartner).filter(FedPartner.nur_relay.isnot(True)):
        s = int(p.stufe_max or 1)
        if s >= 3 and not avv_ok(p):          # Review A21: ohne AVV nehmen wir hoechstens Stufe 2 an
            s = 2
        if s < 2:
            n["details"] += (db.query(FedFremdSession)
                             .filter(FedFremdSession.partner_id == p.id, FedFremdSession.details_json.isnot(None))
                             .update({FedFremdSession.details_json: None, FedFremdSession.stufe: 1}, synchronize_session=False))
        if s < 3:
            for e in db.query(FedSicherungEin).filter_by(partner_id=p.id):
                f = stufe3._ordner(p.id, e.remote_user) / f"{e.block}.bin"
                f.unlink(missing_ok=True)
                db.delete(e)
                n["sicherung"] += 1
            n["sicherung"] += db.query(FedSicherungSchluessel).filter_by(partner_id=p.id).delete(synchronize_session=False)
        if s < 4 and not p.eigener_betreiber:
            for e in db.query(FedSpiegelEin).filter_by(partner_id=p.id):
                f = stufe4._ordner(p.id, e.remote_user) / f"{e.block}.json"
                f.unlink(missing_ok=True)
                db.delete(e)
                n["spiegel"] += 1
            db.query(FedSpiegelKonto).filter_by(partner_id=p.id).delete(synchronize_session=False)
    db.commit()
    if any(n.values()):
        log.warning("Federation: ueber der eigenen Stufe gehaltene Daten entfernt: %s", n)
    return n
