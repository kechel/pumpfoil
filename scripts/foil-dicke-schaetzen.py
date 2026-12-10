#!/usr/bin/env python3
"""Profildicke fuer Foils ohne Herstellerangabe schaetzen, damit sie im Foil-Rechner erscheinen.

Grundformel wie beim AXIS Spitfire (10.12.2026): t/c 0,12 auf die Wurzel-Chord
(mittlere Chord = Flaeche/Spannweite, Wurzel = mittlere / 0,70 wie MEAN_TO_ROOT_CHORD).
Die Grundformel liegt je nach Streckung systematisch daneben (Low-Aspect zu dick, High-Aspect zu duenn),
deshalb wird sie mit dem Median-Verhaeltnis echte Dicke / Formel im selben Streckungsband korrigiert. Die Faktoren
werden bei jedem Lauf aus den Foils MIT echter Dicke neu bestimmt (keine eingefrorenen Zahlen).

Geschrieben werden nur Zeilen ohne Dicke und Zeilen, die schon als geschaetzt markiert sind und aus diesem Verfahren
stammen (--auch MARKE:MODELL, z. B. AXIS:Spitfire). Echte Herstellerdicken bleiben unberuehrt.
Flag thickness_estimated = true. Ohne --echt nur Trockenlauf.

    cd server && DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env)" .venv/bin/python ../scripts/foil-dicke-schaetzen.py [--auch AXIS:Spitfire] [--echt]
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal  # noqa: E402

JSON = Path(__file__).resolve().parents[1] / "server/app/data/foils.json"
BAND = 2.0          # Streckungsband-Breite
MIN_BAND, MAX_BAND = 4.0, 14.0   # Raender: darunter/darueber gilt das Randband


def grund(area_cm2: float, span_cm: float) -> float:
    return 0.12 * (area_cm2 / span_cm) / 0.70 * 10.0


def band(span_cm: float, area_cm2: float) -> float:
    ar = span_cm ** 2 / area_cm2
    return min(max(int(ar // BAND) * BAND, MIN_BAND), MAX_BAND)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auch", action="append", default=[], help="MARKE:MODELL, bereits geschaetzt, neu rechnen")
    ap.add_argument("--echt", action="store_true")
    a = ap.parse_args()
    s = SessionLocal()
    echte = s.execute(text("""SELECT span_cm, area_cm2, thickness_mm FROM foils WHERE thickness_mm > 0
        AND NOT thickness_estimated AND area_cm2 > 0 AND span_cm > 0""")).all()
    je = {}
    for r in echte:
        je.setdefault(band(r.span_cm, r.area_cm2), []).append(r.thickness_mm / grund(r.area_cm2, r.span_cm))
    faktor = {k: statistics.median(v) for k, v in je.items()}
    for k in sorted(faktor):
        print(f"AR {k:.0f}-{k + BAND:.0f}: Faktor {faktor[k]:.2f} (n={len(je[k])})")
    auch = [x.split(":", 1) for x in a.auch]
    ziele = s.execute(text("""SELECT id, brand, model, size, span_cm, area_cm2, thickness_mm FROM foils
        WHERE area_cm2 > 0 AND span_cm > 0 AND (coalesce(thickness_mm, 0) <= 0)""")).all()
    for m, mo in auch:
        ziele += s.execute(text("""SELECT id, brand, model, size, span_cm, area_cm2, thickness_mm FROM foils
            WHERE brand = :b AND model = :m AND thickness_estimated AND area_cm2 > 0 AND span_cm > 0"""),
            {"b": m, "m": mo}).all()
    neu = {}
    for r in ziele:
        k = band(r.span_cm, r.area_cm2)
        f = faktor.get(k)
        if f is None:
            print("kein Faktor fuer Band", k, r.brand, r.model, r.size)
            continue
        neu[r.id] = (r, round(grund(r.area_cm2, r.span_cm) * f, 1))
    werte = sorted(v for _, v in neu.values())
    print(f"{len(neu)} Foils, Dicke {werte[0]}–{werte[-1]} mm, Median {statistics.median(werte)}")
    for r, v in list(neu.values())[:5]:
        print(f"  {r.brand} {r.model} {r.size}: {r.thickness_mm} -> {v}")
    if not a.echt:
        print("Trockenlauf — mit --echt schreiben")
        return
    for fid, (_, v) in neu.items():
        s.execute(text("UPDATE foils SET thickness_mm = :v, thickness_estimated = true WHERE id = :i"),
                  {"v": v, "i": fid})
    s.commit()
    nach = {(r.brand, r.model, str(r.size)): v for r, v in neu.values()}
    daten = json.loads(JSON.read_text())
    n = 0
    for f in daten:
        v = nach.get((f["brand"], f["model"], str(f["size"])))
        if v is not None:
            f["thickness_mm"], f["thickness_estimated"] = v, True
            n += 1
    JSON.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n")
    print(f"DB: {len(neu)} Zeilen, foils.json: {n} Eintraege")


if __name__ == "__main__":
    main()
