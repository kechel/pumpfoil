"""Stufe 5 „Eigener Backup-/Hot-Swap-Server".

Jan, 10.11.2026: gleicher Betreiber, kein fremder Verantwortlicher -> kein AVV und keine Einzelwahl. Technisch ist das
Stufe 4 (stufe4.py: Spiegel mit Rohdaten, Fotos, Zugangsdaten), nur fuer ALLE eigenen Nutzer statt fuer die, die sie
gewaehlt haben. Hier steht deshalb nur die Auswahl der Ziele; Uebertragen, Ablegen und Loeschen macht stufe4.

Seit 01.12.2026 nur noch Nutzer, Sessions, Fotos und Konto-Block (Uhren, Verknuepfungen, DMs), immer gegenseitig — kein
Auftritt, keine Knoten-Einstellungen, keine Partnerliste: jeder Knoten bleibt unterscheidbar und hat eigene Mesh-Partner.

Schalter: fed_partner.eigener_betreiber (Admin › Partner bzw. `fed.py partner-eigen <instanz> an`). Haken weg -> der
naechste Spiegel-Lauf schickt fuer jeden Block eine Loeschung (stufe4.spiegeln vergleicht Soll mit fed_spiegel_aus).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .. import models
from .modelle import FedFremdNutzer, FedPartner


def ziele(db: Session) -> list[tuple[object, FedPartner]]:
    """(Ziel, Partner) fuer alle eigenen Nutzer (ohne Gaeste anderer Instanzen, ohne gesperrte) bei jedem aktiven
    Partner mit gleichem Betreiber."""
    # Seit 01.12.2026 ist Stufe 5 ein Hot Swap (hotswap.py: WAL + Dateien, alles); der Block-Spiegel ueber stufe4 entfaellt.
    return []
    from .stufe4 import _Ziel  # noqa: E402 — alter Weg, bleibt zum Nachlesen
    eigene = db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.eigener_betreiber.is_(True)).all()
    if not eigene:
        return []
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    nutzer = [uid for (uid,) in db.query(models.User.id).filter(models.User.blocked.isnot(True)) if uid not in gaeste]
    return [(_Ziel(uid, p.id), p) for p in eigene for uid in nutzer]


# Auftritt (Name, Design, Seiten, Dateien) wird seit 01.12.2026 NICHT mehr gespiegelt (Jan: „das layout und die
# node-konfiguration raus aus dem spiegel, dann kann ich 'mirror gegenseitig' aktivieren, ohne das meine nodes nicht mehr
# unterscheidbar werden und die koennen auch jeweils andere mesh-partner haben"). PUT /fed/v1/auftritt sagt ab (api.py).
