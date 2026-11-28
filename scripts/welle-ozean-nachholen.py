#!/usr/bin/env python3
"""Surffoil (Welle): Wellen innerhalb der Laeufe fuer alle surf_wave-Sessions einmal rechnen und cachen
(data/welle_ozean/, app/welle_ozean.py), damit die Rekorde (sportrekorde.WELLE) auch Sessions kennen, die noch niemand
angesehen hat. Liest nur DB und Rohdaten, schreibt nur Cache-Dateien; wiederholbar (gueltige Eintraege bleiben).
EINE Datenbankverbindung, nacheinander (28.11.2026: parallele Analyse-Skripte hatten die Verbindungen erschoepft).

    cd server && DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env)" OMP_NUM_THREADS=1 nice .venv/bin/python ../scripts/welle-ozean-nachholen.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

import app.main  # noqa: E402,F401  (Modelle/Router registrieren)
from app import models  # noqa: E402
from app.api.sessions import welle_ozean_gecacht  # noqa: E402
from app.db import SessionLocal  # noqa: E402


def main():
    db = SessionLocal()
    try:
        ids = [i for (i,) in db.query(models.Session.id).filter(models.Session.sport_class == "surf_wave",
                                                                models.Session.deleted.isnot(True))
               .order_by(models.Session.id)]
        mit = ohne = fehler = 0
        for n, sid in enumerate(ids, 1):
            s = db.get(models.Session, sid)
            try:
                e = welle_ozean_gecacht(db, s)
                mit += int(bool(e))
                ohne += int(not e)
            except Exception as exc:  # noqa: BLE001
                fehler += 1
                print(f"  {sid}: {exc}", file=sys.stderr)
            db.expunge_all()
            if n % 50 == 0:
                print(f"{n}/{len(ids)} …", flush=True)
        print(f"fertig: {len(ids)} Sessions, mit Wellen {mit}, ohne erkennbare Richtung {ohne}, Fehler {fehler}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
