"""Rechenweg je Sportart: welche Fassung eines Analyse-Bausteins fuer eine Session gilt (03.12.2026).

Jan, 03.12.2026: Auswertungen je Sportart getrennt aendern koennen („z.b. nur neue carve-erkennungen fuer snowboard"),
alle alten Fassungen bleiben als Kopien im Code („wir brauchen ja eh immer alle versionen fuer rueckwirkende
berechnungen"), je Sportart komplett getrennt, und jederzeit weitere Sportarten.

Aufbau:
  * Fassung 001 = der Code unter `analysis/` an Ort und Stelle (Module wie `schwung`, `detect_v2`, `v3.nachbearbeitung`).
  * Je ID aus `data/sportarten.json` eine Datei `rechenwege/<id>.py` mit `BAUSTEINE = {name: [(datei, ab), ...]}`.
    Leer = alles 001. Eine neue Fassung liegt als `analysis/bausteine/<name>_<NNN>.py` daneben und gilt nur fuer den
    Rechenweg, der sie eintraegt, und nur fuer Sessions mit Start >= `ab` (`ab` None = alle; rueckwirkend = Datum in
    der Vergangenheit). Bestehende Eintraege und Bausteindateien werden nie geaendert, nur ergaenzt.
  * `run_analysis` waehlt den Rechenweg beim Start (`aktiv(session)`) aus `sport_class or "pumpfoil"`; er haelt fuer den
    ganzen Lauf, auch wenn die Sportart-Automatik die Sportart unterwegs aendert. `modul(name)` liefert dann das Modul
    dieses Rechenwegs. Ohne aktiven Rechenweg (Aufrufe von aussen) immer Fassung 001.
  * Sportarten, die es in der Liste nicht (mehr) gibt (Altwerte im Bestand), rechnen ausdruecklich ueber `other`.
"""
from __future__ import annotations

import contextvars
import importlib
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

_PAKET = __name__.rpartition(".")[0]            # app.analysis
UNBEKANNT = "other"
_AKTIV: contextvars.ContextVar = contextvars.ContextVar("rechenweg", default=None)


@lru_cache(maxsize=1)
def sportarten() -> frozenset[str]:
    d = json.loads((Path(__file__).resolve().parents[2] / "data" / "sportarten.json").read_text(encoding="utf-8"))
    return frozenset(e["id"] for e in (d.get("eintraege") or d.get("sportarten") or []))


def fuer(sport_class: str | None) -> str:
    """Name des Rechenwegs fuer diese Sportart."""
    s = sport_class or "pumpfoil"
    return s if s in sportarten() else UNBEKANNT


@lru_cache(maxsize=None)
def bausteine(rechenweg: str) -> dict:
    return dict(importlib.import_module(f"{__name__}.{rechenweg}").BAUSTEINE)


def _zeit(s: str) -> datetime:
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def datei_fuer(rechenweg: str, name: str, started_at: datetime | None) -> str | None:
    """Bausteindatei (ohne .py) fuer Modul `name`, oder None = Fassung 001. Ohne Startzeit: nur Eintraege ohne `ab`."""
    gewaehlt = None
    for datei, ab in bausteine(rechenweg).get(name, ()):
        if ab is None:
            gewaehlt = datei
        elif started_at is not None:
            st = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
            if st >= _zeit(ab):
                gewaehlt = datei
    return gewaehlt


def modul(name: str):
    """Modul `name` (relativ zu app.analysis, z. B. "schwung", "v3.nachbearbeitung") fuer den aktiven Rechenweg."""
    a = _AKTIV.get()
    if a is not None:
        datei = datei_fuer(a[0], name, a[1])
        if datei:
            return importlib.import_module(f"{_PAKET}.bausteine.{datei}")
    return importlib.import_module(f"{_PAKET}.{name}")


@contextmanager
def aktiv(session):
    """Rechenweg der Session fuer die Dauer des Blocks setzen."""
    token = _AKTIV.set((fuer(getattr(session, "sport_class", None)), getattr(session, "started_at", None)))
    try:
        yield
    finally:
        _AKTIV.reset(token)
