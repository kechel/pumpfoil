#!/usr/bin/env python3
"""Kacheln des Gelaendemodells (server/app/gelaende.py) verwalten — 07.12.2026.

    cd server && .venv/bin/python ../scripts/gelaende-kacheln.py liste
    cd server && .venv/bin/python ../scripts/gelaende-kacheln.py laden            # alle freigegebenen holen + pruefen
    cd server && .venv/bin/python ../scripts/gelaende-kacheln.py freigeben N47E013 N46E011

`laden` gehoert zum Ausrollen auf einen Knoten (sonst holt die erste Schnee-Auswertung die Kachel selbst; ohne Netz
gibt es dort bis dahin keine Hoehe, vermerkt in metrics.hoehe_fehlt). `freigeben` holt neue Kacheln, prueft, dass der
Leser sie versteht, und traegt ihre SHA-256 in server/app/gelaende_kacheln.py ein — das ist eine Aenderung am
Fingerabdruck der Schnee-Rechenwege (committen; netzweit rechnen dann nur Schnee-Sessions nach).
Abgerufen wird je Kachel nur ihr Dateiname (1°-Kachelkennung), keine Koordinaten.
"""
import hashlib
import os
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
os.environ.setdefault("DATABASE_URL", "postgresql://unbenutzt/unbenutzt")   # gelaende braucht keine Datenbank

from app import gelaende as G  # noqa: E402
from app import gelaende_kacheln as GK  # noqa: E402

LISTE = SERVER / "app" / "gelaende_kacheln.py"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def liste() -> int:
    for kid, sha in sorted(GK.KACHELN.items()):
        p = G.kachel_pfad(kid)
        stand = ("ok" if _sha(p) == sha else "FALSCHE PRUEFSUMME") if p.exists() else "fehlt lokal"
        print(f"{kid}  {sha[:16]}…  {stand}  {p}")
    return 0


def laden() -> int:
    fehler = 0
    for kid in sorted(GK.KACHELN):
        k, grund = G.kachel(kid, laden=True)
        print(f"{kid}: {'ok' if k else grund}")
        fehler += k is None
    return 1 if fehler else 0


def freigeben(ids: list[str]) -> int:
    neu = dict(GK.KACHELN)
    for kid in ids:
        kid = kid.strip().upper()
        if len(kid) != 7 or kid[0] not in "NS" or kid[3] not in "EW" or not (kid[1:3] + kid[4:]).isdigit():
            print(f"{kid}: ungueltige Kennung (Form N47E013)")
            return 2
        ziel = G.kachel_pfad(kid)
        tmp = G.herunterladen(kid, ziel)
        try:
            G.Kachel(tmp).werte([int(kid[1:3]) * (1 if kid[0] == "N" else -1) + 0.5],
                                [int(kid[4:]) * (1 if kid[3] == "E" else -1) + 0.5])
        except Exception as e:  # noqa: BLE001
            tmp.unlink(missing_ok=True)
            print(f"{kid}: nicht lesbar ({e}) — nicht freigegeben")
            return 1
        sha = _sha(tmp)
        os.replace(tmp, ziel)
        if kid in neu and neu[kid] != sha:
            print(f"{kid}: ACHTUNG andere Pruefsumme als bisher freigegeben ({neu[kid][:16]}… -> {sha[:16]}…)")
        neu[kid] = sha
        print(f"{kid}: {sha}")
    text = LISTE.read_text(encoding="utf-8")
    kopf = text[:text.index("KACHELN: dict[str, str] = {")]
    zeilen = "".join(f'    "{k}": "{v}",\n' for k, v in sorted(neu.items()))
    LISTE.write_text(kopf + "KACHELN: dict[str, str] = {\n" + zeilen + "}\n", encoding="utf-8")
    print(f"eingetragen in {LISTE} ({len(neu)} Kacheln) — committen, danach analyse-Fingerabdruck Schnee neu")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("liste", "laden", "freigeben"):
        print(__doc__)
        sys.exit(2)
    sys.exit(liste() if a[0] == "liste" else laden() if a[0] == "laden" else freigeben(a[1:]))
