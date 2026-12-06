#!/usr/bin/env python3
"""Zustimmungstexte vom Web in die Server-Abschrift uebernehmen (06.12.2026).

    python3 scripts/federation/fed-texte-sync.py [--pruefen]

Quelle sind die Federation-Woerterbuecher des Webs (web/src/federation/i18n/<sprache>.ts). Der Server braucht die
Zustimmungstexte selbst (REST GET /texte, Event-Bausteine mit Text), laeuft aber ohne Web-Quelltext — deshalb liegt
eine wortgleiche Abschrift in server/app/federation/texte/<sprache>.json. Dieses Skript schreibt fuer jede Sprache, die
es im Web gibt, die Schluessel mit den Praefixen in GETEILT; Schluessel `rest.*` (nur Server) bleiben, wie sie sind.
`--pruefen`: nichts schreiben, nur melden, ob die Abschrift aktuell ist (Exit 1 sonst). Der Test
server/tests/test_federation_texte_i18n.py prueft dasselbe.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
WEB = WURZEL / "web/src/federation/i18n"
SERVER = WURZEL / "server/app/federation/texte"
# Gleich in server/app/federation/texte.py (GETEILT) — Praefixe der Schluessel, die der Server ausliefert
GETEILT = ("consent.netzweit.", "consent.wahl", "consent.detailsNetzweit", "consent.netz.", "consent.teamNetz",
           "consent.uebersetzungHinweis", "event.b.")


def web_woerter(datei: Path) -> dict[str, str]:
    """Woerterbuch-Datei lesen: reines JSON zwischen „= {" und der Zeile „};"."""
    s = datei.read_text(encoding="utf-8")
    m = re.search(r"^const \w+(?:: [^=\n]+)? = (\{\n.*?\n\});$", s, re.S | re.M)
    if not m:
        raise SystemExit(f"{datei}: Format nicht erkannt (const x = {{ … }};)")
    return json.loads(m.group(1))


def geteilt(k: str) -> bool:
    return k.startswith(GETEILT)


def main() -> int:
    pruefen = "--pruefen" in sys.argv
    veraltet = []
    for datei in sorted(WEB.glob("*.ts")):
        spr = datei.stem
        web = {k: v for k, v in web_woerter(datei).items() if geteilt(k)}
        ziel = SERVER / f"{spr}.json"
        alt = json.loads(ziel.read_text(encoding="utf-8")) if ziel.exists() else {}
        neu = {**web, **{k: v for k, v in alt.items() if k.startswith("rest.")}}
        if not web and not alt:
            continue
        if neu != alt:
            veraltet.append(spr)
            if not pruefen:
                ziel.write_text(json.dumps(dict(sorted(neu.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if veraltet:
        print(("veraltet: " if pruefen else "geschrieben: ") + ", ".join(veraltet))
    else:
        print("aktuell")
    return 1 if pruefen and veraltet else 0


if __name__ == "__main__":
    sys.exit(main())
