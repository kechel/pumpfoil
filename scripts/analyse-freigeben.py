#!/usr/bin/env python3
"""Freigabeliste der Auswertung schreiben (server/app/analysis/FREIGEGEBEN.json, 03.12.2026).

    cd server && DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env)" .venv/bin/python ../scripts/analyse-freigeben.py
    ... ../scripts/analyse-freigeben.py --rueckwirkend-alle "Grund"

Ohne Schalter: nimmt nur NEUES auf (neue Bausteine unter analysis/bausteine/, neue Sportarten). Bricht ab, wenn sich
etwas Freigegebenes geaendert hat. Mit `--rueckwirkend-alle "Grund"`: eine Aenderung an Fassung 001 (Code unter
analysis/ samt Import-Huelle, Tabellen) gilt bewusst RUECKWIRKEND fuer ALLE Sportarten; der Grund landet in der Liste.
Nicht-rueckwirkende oder nur einzelne Sportarten betreffende Aenderungen gehoeren stattdessen als neue Datei nach
analysis/bausteine/ und in den Rechenweg der Sportart (analysis/rechenwege/__init__.py). Freigegebene Bausteine aendert
dieses Skript nie.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from app.analysis import huelle as H  # noqa: E402

DATEI = H.freigabe_datei()   # FREIGEGEBEN.lokal.json, falls vorhanden


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rueckwirkend-alle", metavar="GRUND", help="Grund (deutsch), landet in der Fassungs-Erklaerung")
    ap.add_argument("--grund-en", metavar="REASON", help="derselbe Grund auf Englisch (sonst wird der deutsche gezeigt)")
    ap.add_argument("--intern", action="store_true",
                    help="nur ein abweichender Stand dieses Klons, keine Aenderung fuer Betreiber (nicht in der Erklaerung)")
    a = ap.parse_args()
    alt = json.loads(DATEI.read_text()) if DATEI.exists() else {"fassung_001": {}, "bausteine": {}, "protokoll": []}
    neu_001, neu_b = H.stand_001(), H.stand_bausteine()
    geaendert_b = [k for k, v in alt["bausteine"].items() if neu_b.get(k) != v]
    if geaendert_b:
        print("ABBRUCH: freigegebene Bausteine geaendert oder entfernt (nie erlaubt, neue Datei anlegen):", geaendert_b)
        return 2
    geaendert = [k for k, v in alt["fassung_001"].items() if neu_001.get(k) != v]
    if geaendert and not a.rueckwirkend_alle:
        print("ABBRUCH: Fassung 001 geaendert — als Baustein je Sportart anlegen oder bewusst --rueckwirkend-alle \"Grund\":")
        for k in geaendert:
            print("  ", k)
        return 2
    eintrag = {"am": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "neu": sorted((set(neu_001) - set(alt["fassung_001"])) | (set(neu_b) - set(alt["bausteine"]))),
               "rueckwirkend_alle": geaendert, "grund": a.rueckwirkend_alle,
               **({"grund_en": a.grund_en} if a.grund_en else {}), **({"intern": True} if a.intern else {})}
    if not eintrag["neu"] and not geaendert:
        print("unveraendert")
        return 0
    alt["protokoll"].append(eintrag)
    DATEI.write_text(json.dumps({"fassung_001": neu_001, "bausteine": neu_b, "protokoll": alt["protokoll"]},
                                indent=1, ensure_ascii=False, sort_keys=False) + "\n")
    print(f"geschrieben: {len(eintrag['neu'])} neu, {len(geaendert)} rueckwirkend fuer alle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
