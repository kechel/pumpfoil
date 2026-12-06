#!/usr/bin/env python3
"""Knotenliste in den Uhren-Fork einbauen (20.11.2026): server/app/federation/uhr_knoten.json ->
watch-fed/source/FedKnoten.mc. Dieselbe Liste, mit der die Knoten die Kennziffern vergeben — die Uhr nimmt eine Heimat
nur an, wenn sie darin steht, und nimmt die Adresse aus dieser Liste (nie aus der Antwort eines Knotens).

  python3 scripts/federation/uhr_knoten_bauen.py [--warten 1] [--datei pfad.json]

--warten = Kennziffer des Knotens, bei dem eine ungekoppelte Uhr zuerst wartet (danach die naechsten der Liste).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--warten", type=int, default=1)
    ap.add_argument("--datei", default=str(WURZEL / "server/app/federation/uhr_knoten.json"))
    a = ap.parse_args()
    knoten = sorted(json.loads(Path(a.datei).read_text())["knoten"], key=lambda k: k["nr"])
    for k in knoten:
        if not re.fullmatch(r"[a-z0-9.-]+", k["id"]) or not re.fullmatch(r"https://[a-z0-9.-]+(:\d+)?", k["url"].rstrip("/")):
            raise SystemExit(f"ungueltiger Eintrag: {k}")
    if a.warten not in [k["nr"] for k in knoten]:
        raise SystemExit(f"--warten {a.warten} steht nicht in der Liste")
    zeilen = ",\n".join(f'        [{k["nr"]}, "{k["id"]}", "{k["url"].rstrip("/")}"]' for k in knoten)
    out = f"""// ERZEUGT von scripts/federation/uhr_knoten_bauen.py aus server/app/federation/uhr_knoten.json — nicht von Hand
// aendern. FED: Knotenliste der Federation-Uhren [Kennziffer, Instanz, Adresse].
module FedKnoten {{
    const LISTE = [
{zeilen}
    ];
    const WARTEN = {a.warten};
}}
"""
    ziel = WURZEL / "watch-fed/source/FedKnoten.mc"
    ziel.write_text(out)
    print(f"{ziel.relative_to(WURZEL)}: {len(knoten)} Knoten, zuerst warten bei {a.warten}")


if __name__ == "__main__":
    main()
