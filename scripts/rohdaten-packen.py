#!/usr/bin/env python3
"""Rohdaten fertiger Aufnahmen in je ein roh.zip packen (docs/ROHDATEN-PAKETE.md). Aus server/ mit dessen venv:

    .venv/bin/python ../scripts/rohdaten-packen.py                       zeigt nur, was faellig waere
    .venv/bin/python ../scripts/rohdaten-packen.py --echt [--max N] [--minuten M]
    .venv/bin/python ../scripts/rohdaten-packen.py --echt --ids 1,2,3    genau diese (ohne 7-Tage-Regel)
    .venv/bin/python ../scripts/rohdaten-packen.py --entpacken 1,2,3     zurueck in einzelne Dateien
    .venv/bin/python ../scripts/rohdaten-packen.py --pruefen [--max N]   alle Pakete ganz lesen (CRC32)

Zeitgeber: foil-rohpakete.timer (taeglich, vor dem Backup). Laeuft nie doppelt; ein Fehler bei einer Aufnahme laesst sie unveraendert,
die uebrigen laufen weiter; Exit 1, damit der Systemcheck es meldet.
"""
import argparse
import fcntl
import os
import re
import sys
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
for z in (SERVER / ".env").read_text().splitlines() if (SERVER / ".env").exists() else []:
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", z.strip())
    if m:
        os.environ.setdefault(m.group(1), m.group(2).strip().strip('"').strip("'"))
os.chdir(SERVER)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--echt", action="store_true")
    ap.add_argument("--ids")
    ap.add_argument("--entpacken")
    ap.add_argument("--pruefen", action="store_true")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--minuten", type=float, default=0)
    ap.add_argument("--tage", type=int, default=7)
    ap.add_argument("--leise", action="store_true")
    a = ap.parse_args()
    from app import nurlesen, rohpaket, rohpfad, storage
    from app.db import SessionLocal
    if nurlesen.AKTIV:
        print("lesende Kopie — hier wird nichts gepackt")
        return 0
    zahl = lambda t: [int(x) for x in t.split(",") if x.strip()]  # noqa: E731
    with open(storage.settings.data_dir / ".rohpakete.sperre", "w") as sperre:
        try:
            fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("laeuft schon")
            return 0
        db = SessionLocal()
        ids = zahl(a.entpacken or a.ids or "")
        liste = rohpaket.faellig(db, a.tage, ids or None)
        db.close()
        if a.entpacken:
            for i, u in liste:
                print(f"#{i}: {rohpfad.entpacken(storage.session_dir(u))} Dateien ausgepackt")
            return 0
        t0, n, fehler, summe = time.time(), 0, 0, {"bloecke": 0, "bytes": 0, "paket": 0, "geloescht": 0}
        for i, u in liste:
            if (a.max and n >= a.max) or (a.minuten and time.time() - t0 > a.minuten * 60):
                break
            w = storage.session_dir(u)
            try:
                if a.pruefen:
                    if (Path(os.fspath(w)) / rohpfad.PAKET).is_file():
                        kaputt = rohpfad.Paket(os.fspath(w) + "/" + rohpfad.PAKET).zf.testzip()
                        if kaputt:
                            raise rohpaket.PackFehler(f"{kaputt}: Pruefsumme falsch")
                        n += 1
                    continue
                if not ids and not rohpaket.ruhig(u, a.tage):
                    continue
                if not a.echt:
                    b = rohpaket.bloecke(os.fspath(w))
                    erg = {"bloecke": len(b), "bytes": sum(s.st_size for s in b.values()), "paket": 0, "geloescht": 0}
                else:
                    erg = rohpaket.packen(u)
                if erg:
                    n += 1
                    for k in summe:
                        summe[k] += erg[k]
                    if not a.leise and a.echt and n % 500 == 0:
                        print(f"{n} Aufnahmen, {summe['bloecke']} Bloecke, {summe['bytes'] / 1e9:.2f} -> {summe['paket'] / 1e9:.2f} GB, "
                              f"{(time.time() - t0) / 60:.0f} min", flush=True)
            except Exception as exc:  # noqa: BLE001 — eine Aufnahme darf die anderen nicht aufhalten
                fehler += 1
                print(f"FEHLER #{i}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                if fehler >= 20:
                    print("20 Fehler — abgebrochen", file=sys.stderr)
                    break
        print(f"{'geprueft' if a.pruefen else 'gepackt' if a.echt else 'faellig'}: {n} Aufnahmen, {summe['bloecke']} Bloecke "
              f"({summe['geloescht']} Dateien geloescht), {summe['bytes'] / 1e9:.2f} -> {summe['paket'] / 1e9:.2f} GB, "
              f"{fehler} Fehler, {(time.time() - t0) / 60:.1f} min")
        return 1 if fehler else 0


if __name__ == "__main__":
    raise SystemExit(main())
