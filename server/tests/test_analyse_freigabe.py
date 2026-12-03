"""Freigabeliste der Auswertung (analysis/FREIGEGEBEN.json): Fassung 001 und Bausteine nur bewusst geaendert.

Schlaegt dieser Test an, wurde Analyse-Code geaendert. Entweder als Baustein je Sportart anlegen (analysis/bausteine/ +
analysis/rechenwege/<sportart>.py) oder bewusst rueckwirkend fuer alle Sportarten freigeben:
    cd server && DATABASE_URL=... .venv/bin/python ../scripts/analyse-freigeben.py --rueckwirkend-alle "Grund"
"""
import json

from app.analysis import huelle as H


def _liste():
    return json.loads(H.freigabe_datei().read_text())


def test_fassung_001_unveraendert_oder_bewusst_freigegeben():
    frei, ist = _liste()["fassung_001"], H.stand_001()
    geaendert = sorted(k for k, v in frei.items() if ist.get(k) != v)
    neu = sorted(k for k in ist if k not in frei)
    assert not geaendert, f"Fassung 001 geaendert ohne Freigabe: {geaendert}"
    assert not neu, f"Neu in der Auswertung, noch nicht freigegeben (../scripts/analyse-freigeben.py): {neu}"


def test_bausteine_nie_geaendert_und_alle_freigegeben():
    frei, ist = _liste()["bausteine"], H.stand_bausteine()
    assert not [k for k, v in frei.items() if ist.get(k) != v], "freigegebener Baustein geaendert/entfernt"
    assert not [k for k in ist if k not in frei], "neuer Baustein noch nicht freigegeben (../scripts/analyse-freigeben.py)"
