"""Session-Fotos der Partner ab Stufe 2 (SYNC-MATRIX Punkt 4, 11.11.2026).

Die Heimat schickt in den Stufe-2-Details nur die ADRESSEN der nicht gesperrten Fotos. Der Partner holt jedes Bild beim
ersten Anzeigen selbst (avatare.lokal: nur von aktiven Partnern, nur /media/, verkleinert auf KANTE, neu kodiert ->
keine EXIF-Daten) und legt es unter media/fed-fotos/ ab — wie bei Profilbildern sieht der Browser nie die Heimat.

LOESCHEN: verschwindet ein Foto aus den Details (geloescht, gesperrt), die Freigabe oder die Session, ist die Kopie
nicht mehr referenziert; `aufraeumen` (jeder Abgleich-Lauf) loescht alle Dateien in fed-fotos/, auf die keine
Stufe-2-Details mehr zeigen und die aelter als einen Tag sind (Fotos der Live-Foiler-Seite stehen in keinen Details:
sie werden nach einem Tag geloescht und beim naechsten Anzeigen neu geholt, solange es sie bei der Heimat gibt). Neu schreiben + tauschen, nie an Ort und Stelle (media ist mit Backups hardgelinkt —
Loeschen einer Datei trennt nur den Link).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from ..config import get_settings
from . import avatare
from .modelle import FedFremdSession

log = logging.getLogger(__name__)
ORDNER = "fed-fotos"
KANTE = 1600
MAX_BYTES = 15 * 1024 * 1024


def lokal(db: Session, url: str, warten: bool = False) -> str | None:
    """Beim Anzeigen (Vorgabe): fehlt die lokale Kopie, im Hintergrund holen (R2-F10)."""
    return avatare.lokal(db, url, ordner=ORDNER, kante=KANTE, max_bytes=MAX_BYTES, warten=warten)


def _referenziert(db: Session) -> set[str]:
    namen: set[str] = set()
    for (dj,) in db.query(FedFremdSession.details_json).filter(FedFremdSession.details_json.isnot(None)):
        try:
            dd = json.loads(dj)
            for u in (dd.get("fotos") or []) + ([dd["ersatzbild"]] if isinstance(dd.get("ersatzbild"), str) else []):
                if isinstance(u, str):
                    namen.add(avatare.datei_name(u))
        except (ValueError, AttributeError):
            continue
    # Ersatzzeichnung in Stufe 1 (03.12.2026)
    for (dj,) in db.query(FedFremdSession.daten_json).filter(FedFremdSession.daten_json.like('%"ersatzbild"%')
                                                              | FedFremdSession.daten_json.like('%"bilder"%')):
        try:
            k = json.loads(dj)
            us = [k.get("ersatzbild")] + list((k.get("bilder") or {}).values() if isinstance(k.get("bilder"), dict) else [])
            for u in us:
                if isinstance(u, str):
                    namen.add(avatare.datei_name(u))
        except (ValueError, AttributeError):
            continue
    return namen


def aufraeumen(db: Session) -> int:
    ordner = get_settings().media_dir / ORDNER
    if not ordner.is_dir():
        return 0
    import time
    behalten = _referenziert(db)
    grenze = time.time() - avatare.BEHALTEN_S        # Fotos der Live-Foiler-Seite stehen in keinen Details
    n = 0
    for f in ordner.iterdir():
        if f.is_file() and f.name not in behalten and f.stat().st_mtime < grenze:
            f.unlink(missing_ok=True)
            n += 1
    if n:
        log.info("Federation: %d Partner-Fotos ohne Bezug geloescht", n)
    return n
