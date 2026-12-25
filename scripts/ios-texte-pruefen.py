#!/usr/bin/env python3
"""Findet iOS-Texte, die als roher Schluessel erscheinen wuerden (25.12.2026: „garmin.limit" stand in LocTeams.swift, Loc.t fragte die
Tabelle dafuer aber nicht — in 1.1.74 ausgeliefert). Sammelt alle woertlichen Schluessel aus Loc.t("…") und haelt sie gegen die
Tabellen, die Loc.t fuer genau diesen Schluessel fragt. Zusammengesetzte Schluessel ("perf.kat." + k) kann es nicht pruefen.
Aufruf: python3 scripts/ios-texte-pruefen.py   (Exit 1 bei Fund)"""
import pathlib, re, sys
IOS = pathlib.Path(__file__).resolve().parent.parent / "watch-apple/Sources-iOS"
KEY = r'"([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_+\-]+)+)"'
tab = {f.name: set(re.findall(r'(?m)^\s*' + KEY + r'\s*:', f.read_text())) | set(re.findall(r'[\[,]\s*' + KEY + r'\s*:', f.read_text())) | set(re.findall(r'case ' + KEY, f.read_text()))
       for f in IOS.glob("Loc*.swift")}
loc = (IOS / "Loc.swift").read_text()
t = loc[loc.index("static func t(_ key: String, _ lang: String)"):]
t = t[:t.index("\n    }\n")]
# Tabellen mit Bedingung davor gelten nur fuer die dort genannten Praefixe/Schluessel
regel = {}
for m in re.finditer(r'if ((?:key(?:\.hasPrefix\("[^"]+"\)| == "[^"]+")(?:\s*\|\|\s*)?)+)\s*,\s*let v = (\w+)\.t\(key, lang\)', t):
    regel[m.group(2)] = (tuple(re.findall(r'hasPrefix\("([^"]+)"\)', m.group(1))), set(re.findall(r'== "([^"]+)"', m.group(1))))
datei = {}
for f in IOS.glob("Loc*.swift"):
    for n in re.findall(r'(?:enum|struct) (Loc\w*)', f.read_text()): datei[n] = f.name
def findbar(k):
    for name, fn in datei.items():
        if k in tab[fn] and (name not in regel or k.startswith(regel[name][0]) or k in regel[name][1]): return True
    return any(k in v for fn, v in tab.items() if fn not in {datei.get(n) for n in regel})
fund = {}
for f in IOS.glob("*.swift"):
    if f.name.startswith("Loc"): continue
    for i, z in enumerate(f.read_text().split("\n"), 1):
        for k in re.findall(r'Loc\.t\(' + KEY, z):
            if not findbar(k): fund.setdefault(k, f"{f.name}:{i}")
print("Regeln:", {k: len(v[0]) + len(v[1]) for k, v in regel.items()})
for k, wo in sorted(fund.items()): print(f"FEHLT  {k:40s} {wo}")
print(f"{len(fund)} Schluessel ohne Text"); sys.exit(1 if fund else 0)
