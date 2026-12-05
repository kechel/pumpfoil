#!/usr/bin/env python3
"""Hoehe aus der gespeicherten FIT-Datei (original.fit) als hoehe.json nachtragen (05.12.2026, Hoehenmeter Ski/Snowboard).

    cd server && DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env)" .venv/bin/python ../scripts/hoehe-nachtragen.py --session 123

Neue FIT-Importe legen hoehe.json selbst ab (sessions.import_parsed_session). Dieses Skript schreibt nur eine NEUE Datei
neben die Rohdaten (nie eine vorhandene ueberschreiben, ausser mit --neu) und rechnet nichts neu — danach die Session neu
auswerten (scripts/reanalyse-alle.py --session ...). Nur gezielt je Session, keine Massenlaeufe.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from app import fitimport, models, storage  # noqa: E402
from app.db import SessionLocal  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", type=int, action="append", required=True)
    ap.add_argument("--neu", action="store_true", help="vorhandene hoehe.json ersetzen")
    a = ap.parse_args()
    db = SessionLocal()
    for sid in a.session:
        s = db.get(models.Session, sid)
        if s is None:
            print(f"{sid}: unbekannt")
            continue
        d = storage.session_dir(s.session_uuid)
        f = d / "original.fit"
        if not f.exists():
            print(f"{sid}: keine FIT-Datei")
            continue
        if (d / "hoehe.json").exists() and not a.neu:
            print(f"{sid}: hoehe.json gibt es schon")
            continue
        h = fitimport.parse_fit_bytes(f.read_bytes()).get("hoehe") or []
        if not h:
            print(f"{sid}: Datei ohne Hoehe")
            continue
        storage.save_hoehe(s.session_uuid, h)
        print(f"{sid}: {len(h)} Werte, {min(x[1] for x in h):.0f}-{max(x[1] for x in h):.0f} m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
