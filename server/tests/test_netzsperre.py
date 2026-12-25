"""Die Netzsperre (conftest._kein_netz) gilt auch in Fixtures mit groesserem Geltungsbereich. Sie war je Test; `sitzung` in
test_pumpgleit_weg_b (scope=module) fragte in der CI deshalb wirklich Overpass, bekam den See, und der Wasser-Arbeiter rechnete die
Session mitten im Test neu -> rot am 23.12. und 25.12.2026, auf der VM ohne Antwort von Overpass immer gruen."""
import socket

import pytest

from app import places

_ECHT = places._overpass            # beim Einsammeln, vor jedem Fixture


@pytest.fixture(scope="module")
def im_modul_fixture():
    try:
        socket.create_connection(("192.0.2.1", 80), timeout=0.2)
        fehler = ""
    except OSError as e:
        fehler = str(e)
    return places._overpass, fehler


def test_sperre_gilt_im_modul_fixture(im_modul_fixture, monkeypatch):
    overpass, fehler = im_modul_fixture
    assert overpass is not _ECHT and "gesperrt" in fehler
    monkeypatch.undo()              # hebt die Sperre nicht mit auf
    assert places._overpass is not _ECHT
