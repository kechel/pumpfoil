"""Trockentraining (Seilspringen, 26.12.2026): kein Foilen und kein Revier — steht in der eigenen Aufnahmeliste, bekommt aber keinen
Spot, und der Ort ist von Anfang an verborgen (man trainiert meist zu Hause; der Besitzer kann ihn je Session zeigen,
models._ort_bei_training). Kennzeichen `training` in data/sportarten.json.

Eigenes Modul, weil app/sportarten.py zur freigegebenen Auswertung (Fassung 001) gehoert und dafuer nichts lernen muss.
"""
from .sportarten import EINTRAEGE

TRAINING: frozenset[str] = frozenset(e["id"] for e in EINTRAEGE if e.get("training"))
