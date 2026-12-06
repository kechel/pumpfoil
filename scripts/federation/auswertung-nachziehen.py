#!/usr/bin/env python3
"""Nach einem Update der gemeinsamen Auswertung: alle eigenen Sessions neu rechnen, die noch NICHT mit dem aktuellen
Stand gerechnet sind (27.11.2026, app/federation/netzprofil.py).

    cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../scripts/federation/auswertung-nachziehen.py [--limit N] [--pause 0.2]

Wiederholbar und fortsetzbar: welche Session womit gerechnet ist, steht in `fed_auswertung_je_session`; ein Abbruch
verliert nichts, der naechste Lauf macht beim Rest weiter. Am Ende zeigt es den Stand („x von y aktuell"), derselbe
steht in Admin › Federation › Uebersicht. Erst wenn alle eigenen Sessions aktuell sind, tragen die Netz-Eintraege den
neuen Fingerabdruck vollstaendig.

SCHREIBT in die DB (run_analysis committet selbst) — auf dem eigenen Knoten genau dafuer gedacht. Sessions ohne
GPS-Rohdaten werden NIE neu gerechnet (sie lieferten ein leeres Ergebnis und ueberschrieben einen gueltigen alten
Stand, s. scripts/reanalyse-alle.py). Laeuft mit niedriger Prioritaet, wenn man es mit `nice` startet.

Seit 02.12.2026 rechnet jeder Knoten das im Abgleich-Takt SELBST nach (app/federation/nachrechnen.py, kleine Portionen,
nach dem Livegang erst ab gilt_ab der Fassung, nie in laufenden Events) — dieses Skript bleibt fuer den Fall, dass es
schneller gehen soll (rechnet alles am Stueck, ohne diese Pruefungen), und nutzt denselben Code. Neueste zuerst.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2] / "server"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pause", type=float, default=0.1)
    ap.add_argument("--log", default="")
    a = ap.parse_args()
    os.chdir(SERVER)
    if Path(".env").exists():
        for z in Path(".env").read_text().splitlines():
            if "=" in z and not z.lstrip().startswith("#"):
                k, v = z.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))
    sys.path.insert(0, str(SERVER))
    from app.config import get_settings
    from app.db import SessionLocal, init_db
    from app.federation import nachrechnen, netzprofil
    init_db()
    if not netzprofil.im_netz():
        print("FED_INSTANZ ist nicht gesetzt — das ist kein Knoten im Netz.")
        return 1
    fp = netzprofil.code_fingerabdruck()
    log_pfad = Path(a.log or (get_settings().data_dir / f"auswertung-nachziehen-{datetime.now():%Y-%m-%d}.jsonl"))
    with SessionLocal() as db:                   # gemeinsamer Code mit dem Abgleich-Takt (app/federation/nachrechnen.py)
        offen = nachrechnen.offene(db, fp)
        ids, ohne = nachrechnen.aufteilen(db, offen)
    if a.limit:
        ids = ids[: a.limit]
    print(f"Stand {fp}: {len(offen)} Sessions noch nicht damit gerechnet, {len(ids)} jetzt"
          f"{f', {len(ohne)} ohne GPS-Rohdaten (bleiben)' if ohne else ''}", flush=True)
    t0, fehler = time.time(), 0
    with open(log_pfad, "a") as log:
        for i, sid in enumerate(ids, 1):
            r = nachrechnen.eine(sid, fp)
            if r == "ok":
                log.write(json.dumps({"id": sid, "fp": fp}) + "\n")
            elif r != "weg":
                fehler += 1
                log.write(json.dumps({"id": sid, "fehler": r}) + "\n")
            log.flush()
            if i % 25 == 0 or i == len(ids):
                v = i / max(time.time() - t0, 1e-9)
                print(f"  {i}/{len(ids)}  Fehler {fehler}  {v:.1f}/s  rest ~{(len(ids) - i) / max(v, 1e-9) / 60:.0f} min",
                      flush=True)
            time.sleep(a.pause)
    with SessionLocal() as db:
        e = netzprofil.eigener_stand(db)
    print(f"FERTIG: {e['aktuell']} von {e['gesamt']} eigenen Sessions mit {fp} gerechnet, {fehler} Fehler. "
          f"Protokoll: {log_pfad}", flush=True)
    return 0 if fehler == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
