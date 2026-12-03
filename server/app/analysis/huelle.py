"""Import-Huelle der Auswertung: welche Dateien bestimmen ein Analyse-Ergebnis (03.12.2026).

Alles, was `analysis/` (ohne `rechenwege/` und `bausteine/`) transitiv aus `app.*` importiert, per AST — ohne etwas zu
importieren. Grundlage fuer die Freigabeliste (analysis/FREIGEGEBEN.json, tests/test_analyse_freigabe.py) und fuer
Fingerabdruecke je Rechenweg. Infrastruktur (DB, Modelle, Speicher, Konfiguration) rechnet nicht und bleibt draussen.
Aus `app.api.*` zaehlen nur die importierten Funktionen (Quelltext), sonst wuerde jede API-Aenderung mitzaehlen.
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

APP = Path(__file__).resolve().parents[1]           # server/app
ANALYSE = APP / "analysis"
INFRA = ("app.models", "app.db", "app.storage", "app.config", "app.main")
# Mitgehasht, aber deren Importe nicht verfolgt: revier.py braucht aus heatmap.py nur Kachel-/Pack-Helfer und den
# Zellen-Cache; heatmap.py selbst zieht Spots, Community, Netz-Heatmap nach (rechnen nichts fuer die Analyse).
NICHT_WEITER = ("app.heatmap",)
EIGENE_ORDNER = ("rechenwege", "bausteine")


def modul_datei(name: str) -> Path | None:
    rel = Path(*name.split("."))
    for k in (APP.parent / (str(rel) + ".py"), APP.parent / rel / "__init__.py"):
        if k.exists():
            return k
    return None


def modulname(p: Path) -> str:
    teile = list(p.relative_to(APP.parent).with_suffix("").parts)
    return ".".join(teile[:-1] if teile[-1] == "__init__" else teile)


def _eigen(p: Path) -> bool:
    """Liegt p in analysis/rechenwege/ oder analysis/bausteine/?"""
    return ANALYSE in p.parents and p.relative_to(ANALYSE).parts[0] in EIGENE_ORDNER


def start_001() -> list[Path]:
    """Alle .py unter analysis/ ausser rechenwege/ und bausteine/ = Fassung 001."""
    return sorted(p for p in ANALYSE.rglob("*.py")
                  if "__pycache__" not in p.parts and not _eigen(p) and p.name != "huelle.py")   # Werkzeug, rechnet nichts


def huelle(start: list[Path]) -> tuple[list[Path], dict[str, list[str]]]:
    """(Dateien, {app.api-Modul: [Namen]}) — Start plus alles, was daraus transitiv aus app.* importiert wird."""
    dateien, offen, api = set(start), list(start), {}
    while offen:
        p = offen.pop()
        paket = modulname(p) if p.name == "__init__.py" else modulname(p).rpartition(".")[0]
        try:
            baum = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):          # pragma: no cover
            continue
        for k in ast.walk(baum):
            ziele: list[tuple[str, list[str]]] = []
            if isinstance(k, ast.Import):
                ziele = [(a.name, []) for a in k.names]
            elif isinstance(k, ast.ImportFrom):
                if k.level:
                    basis = paket.split(".")
                    basis = basis[:len(basis) - (k.level - 1)] if k.level > 1 else basis
                    mod = ".".join(basis + ([k.module] if k.module else []))
                else:
                    mod = k.module or ""
                namen = [a.name for a in k.names]
                ziele = [(mod, namen)] + [(mod + "." + n, []) for n in namen]   # `from . import x` = Untermodul
            for mod, namen in ziele:
                if not (mod == "app" or mod.startswith("app.")) or mod.startswith(INFRA):
                    continue
                if mod.startswith("app.analysis.rechenwege") or mod.startswith("app.analysis.bausteine"):
                    continue                    # Rechenwege/Bausteine zaehlen je Rechenweg, nicht in 001
                if mod.startswith("app.api"):
                    if namen:
                        api.setdefault(mod, set()).update(namen)
                    continue
                d = modul_datei(mod)
                if d is not None and d not in dateien:
                    dateien.add(d)
                    if mod not in NICHT_WEITER:
                        offen.append(d)
    return sorted(dateien, key=str), {m: sorted(n) for m, n in sorted(api.items())}


def datei_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def api_quelltexte(api: dict[str, list[str]]) -> dict[str, str]:
    """{"app.api.sessions.brett_merkmale": hash des Quelltexts} fuer die importierten Namen."""
    out: dict[str, str] = {}
    for mod, namen in api.items():
        d = modul_datei(mod)
        if d is None:
            continue
        src = d.read_text(encoding="utf-8")
        for k in ast.parse(src).body:
            n = getattr(k, "name", None)
            if n is None and isinstance(k, ast.Assign) and isinstance(k.targets[0], ast.Name):
                n = k.targets[0].id
            if n in namen:
                out[f"{mod}.{n}"] = hashlib.sha256((ast.get_source_segment(src, k) or "").encode()).hexdigest()[:16]
    return out


def stand_001() -> dict[str, str]:
    """{relativer Pfad oder api-Name: Hash} der ganzen Fassung 001 inkl. Modelle (.pkl)."""
    dateien, api = huelle(start_001())
    dateien = sorted(set(dateien) | set(ANALYSE.rglob("*.pkl")), key=str)
    out = {str(p.relative_to(APP)): datei_hash(p) for p in dateien if not _eigen(p)}
    out.update(api_quelltexte(api))
    out.update(tabellen())
    return dict(sorted(out.items()))


def tabellen() -> dict[str, str]:
    """Datentabellen: einheiten.json ganz; sportarten.json je Eintrag (`data/sportarten.json:<id>`) plus der Rest (`:*`).
    So aendert eine NEUE Sportart keinen bestehenden Eintrag (jede Sportart hat ihren eigenen Rechenweg)."""
    import json
    out: dict[str, str] = {}
    e = APP / "data" / "einheiten.json"
    if e.exists():
        out["data/einheiten.json"] = datei_hash(e)
    d = json.loads((APP / "data" / "sportarten.json").read_text(encoding="utf-8"))
    schluessel = "eintraege" if "eintraege" in d else "sportarten"
    for eintrag in d.get(schluessel, []):
        js = json.dumps(eintrag, sort_keys=True, ensure_ascii=False)
        out[f"data/sportarten.json:{eintrag['id']}"] = hashlib.sha256(js.encode()).hexdigest()[:16]
    rest = json.dumps({k: v for k, v in d.items() if k != schluessel}, sort_keys=True, ensure_ascii=False)
    out["data/sportarten.json:*"] = hashlib.sha256(rest.encode()).hexdigest()[:16]
    return out


def freigabe_datei() -> Path:
    """Freigabeliste: `FREIGEGEBEN.lokal.json`, wenn es sie gibt (ein Klon mit eigenen Anpassungen unter analysis/
    fuehrt seine eigene Liste), sonst `FREIGEGEBEN.json`."""
    lokal = ANALYSE / "FREIGEGEBEN.lokal.json"
    return lokal if lokal.exists() else ANALYSE / "FREIGEGEBEN.json"


def stand_bausteine() -> dict[str, str]:
    """{analysis/bausteine/<datei>: Hash} — einmal eingetragen nie mehr geaendert."""
    return {str(p.relative_to(APP)): datei_hash(p) for p in sorted((ANALYSE / "bausteine").glob("*.py"))
            if p.name != "__init__.py"}
