"""Hoehe aus dem Gelaendemodell (app/gelaende.py) und Schnee-Fassung 004 (07.12.2026).

Die Tests bauen eine kleine Kachel im Format von Copernicus (gekacheltes Float32-GeoTIFF, Deflate, Gleitkomma-Praediktor,
RasterPixelIsPoint) selbst — kein Netz, keine echte Kachel (conftest: GELAENDE_LADEN=0, GELAENDE_DIR im Testordner).
"""
import hashlib
import json
import struct
import zlib
from types import SimpleNamespace

import numpy as np
import pytest

from app import gelaende as G

N = 8          # Pixel je Seite
B = 4          # Blockgroesse -> 2x2 Bloecke
S = 1.0 / (N - 1)   # Pixel = Punkt: 8 Punkte von 48,0 bis 47,0


def _ebene(r, c):
    return 1000.0 + 100.0 * r + 10.0 * c       # linear -> bilinear exakt


def _tiff(werte: np.ndarray) -> bytes:
    """Minimales gekacheltes GeoTIFF wie Copernicus (Little Endian, Float32, Deflate, Praediktor 3)."""
    bloecke = []
    for br in range(0, N, B):
        for bc in range(0, N, B):
            blk = werte[br:br + B, bc:bc + B].astype(">f4")
            by = blk.view(np.uint8).reshape(B, B, 4).transpose(0, 2, 1).reshape(B, B * 4)
            d = by.copy()
            d[:, 1:] = (by[:, 1:].astype(np.int16) - by[:, :-1].astype(np.int16)) % 256
            bloecke.append(zlib.compress(d.astype(np.uint8).tobytes()))
    eintraege = []      # (tag, typ, werte)
    eintraege += [(256, 3, [N]), (257, 3, [N]), (258, 3, [32]), (259, 3, [8]), (262, 3, [1]), (277, 3, [1]),
                  (284, 3, [1]), (317, 3, [3]), (322, 3, [B]), (323, 3, [B]), (324, 4, None), (325, 4, None),
                  (339, 3, [3]), (33550, 12, [S, S, 0.0]), (33922, 12, [0.0, 0.0, 0.0, 13.0, 48.0, 0.0]),
                  (34735, 3, [1, 1, 0, 2, 1024, 0, 1, 2, 1025, 0, 1, 2])]
    fmt = {3: "H", 4: "I", 12: "d"}
    groesse = {3: 2, 4: 4, 12: 8}
    ifd_off = 8
    extra_off = ifd_off + 2 + 12 * len(eintraege) + 4
    # Platz fuer externe Werte, danach die Bloecke
    extern = {}
    pos = extra_off
    for tag, typ, w in eintraege:
        n = len(bloecke) if w is None else len(w)
        if groesse[typ] * n > 4:
            extern[tag] = pos
            pos += groesse[typ] * n
    offs, p = [], pos
    for b in bloecke:
        offs.append(p)
        p += len(b)
    werte_je = {324: offs, 325: [len(b) for b in bloecke]}
    out = bytearray(b"II*\x00" + struct.pack("<I", ifd_off))
    out += struct.pack("<H", len(eintraege))
    tail = bytearray()
    for tag, typ, w in eintraege:
        w = werte_je.get(tag, w)
        n = len(w)
        if tag in extern:
            out += struct.pack("<HHII", tag, typ, n, extern[tag])
            tail += struct.pack(f"<{n}{fmt[typ]}", *w)
        else:
            roh = struct.pack(f"<{n}{fmt[typ]}", *w).ljust(4, b"\x00")
            out += struct.pack("<HHI", tag, typ, n) + roh
    out += struct.pack("<I", 0)
    assert len(out) == extra_off
    out += tail
    for b in bloecke:
        out += b
    return bytes(out)


@pytest.fixture
def kachel(tmp_path, monkeypatch):
    rr, cc = np.mgrid[0:N, 0:N]
    daten = _tiff(_ebene(rr, cc))
    monkeypatch.setenv("GELAENDE_DIR", str(tmp_path))
    monkeypatch.setenv("GELAENDE_LADEN", "0")
    G.kachel_pfad("N47E013").write_bytes(daten)
    monkeypatch.setattr(G, "KACHELN", {"N47E013": hashlib.sha256(daten).hexdigest()})
    G._GEPRUEFT.clear()
    G._LETZTE.clear()
    return daten


def test_kachel_id():
    assert G.kachel_id(47.27, 13.44) == "N47E013"
    assert G.kachel_id(-0.5, -70.2) == "S01W071"
    assert G.kachel_id(46.0, 7.999) == "N46E007"
    assert G.anbieter_name("N47E013") == "Copernicus_DSM_COG_10_N47_00_E013_00_DEM"


def test_bilinear_und_bloecke(kachel):
    # Punkte in allen vier Bloecken, auf und zwischen Pixeln
    r = np.array([0.01, 2.5, 5.25, 6.9, 6.999])   # Zeile 0 = 48,0° gehoert schon zur Kachel N48
    c = np.array([0.0, 6.5, 1.75, 4.0, 6.999])    # Spalte 7 = 14,0° gehoert zur Kachel E014
    lat, lon = 48.0 - r * S, 13.0 + c * S
    h, info = G.hoehen(lat, lon)
    assert info["quelle"] == "gelaende" and info["kacheln"] == ["N47E013"]
    assert np.allclose(h, np.round(_ebene(r, c), 1), atol=0.051)


def test_nicht_freigegeben_keine_hoehe(kachel):
    h, info = G.hoehen([46.5, 47.5], [13.5, 13.5])      # zweite Kachel N46E013 fehlt -> GANZ ohne Hoehe
    assert h is None and info["grund"] == G.NICHT_FREIGEGEBEN and info["kacheln"] == ["N46E013", "N47E013"]


def test_falsche_pruefsumme(kachel, monkeypatch):
    monkeypatch.setattr(G, "KACHELN", {"N47E013": "0" * 64})
    G._GEPRUEFT.clear()
    h, info = G.hoehen([47.5], [13.5])
    assert h is None and info["grund"] == G.PRUEFSUMME


def test_fehlt_lokal_ohne_netz(tmp_path, monkeypatch):
    monkeypatch.setenv("GELAENDE_DIR", str(tmp_path))
    monkeypatch.setenv("GELAENDE_LADEN", "0")
    monkeypatch.setattr(G, "KACHELN", {"N47E013": "0" * 64})
    G._GEPRUEFT.clear()
    h, info = G.hoehen([47.5], [13.5])
    assert h is None and info["grund"] == G.NICHT_GELADEN


def test_abruf_schickt_nur_die_kachelkennung(tmp_path, monkeypatch, kachel):
    """Datensparsam: beim Laden geht nur der Kachelname an den Anbieter, keine Koordinaten."""
    daten = kachel
    G.kachel_pfad("N47E013").unlink()
    G._GEPRUEFT.clear()
    gesehen = []

    class _Antwort:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_bytes(self, n):
            yield daten

    import httpx

    def stream(methode, url, **kw):
        gesehen.append((methode, url, kw.get("params"), kw.get("headers"), kw.get("content"), kw.get("json")))
        return _Antwort()

    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setenv("GELAENDE_LADEN", "1")
    h, info = G.hoehen([47.27449], [13.44762])
    assert h is not None and info["quelle"] == "gelaende"
    (methode, url, params, headers, content, js), = gesehen
    assert methode == "GET" and params is None and headers is None and content is None and js is None
    assert url == G.QUELLE_URL.format(n=G.anbieter_name("N47E013"))
    assert "47.2" not in url and "13.4" not in url
    assert G.kachel_pfad("N47E013").read_bytes() == daten
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".neu")]


def test_fuer_session_datei_vor_gelaende(kachel, monkeypatch):
    from app import storage
    gps = [[t * 1000, 47.5 - t * 1e-4, 13.5, 5.0] for t in range(30)]
    monkeypatch.setattr(storage, "load_gps", lambda u, roh=False: gps)
    monkeypatch.setattr(storage, "load_hoehe", lambda u: [[0, 2000.0], [29_000, 1900.0]])
    h, info = G.fuer_session(SimpleNamespace(session_uuid="a"))
    assert info == {"quelle": "datei"} and h[0] == [0, 2000.0]
    monkeypatch.setattr(storage, "load_hoehe", lambda u: None)
    h, info = G.fuer_session(SimpleNamespace(session_uuid="b"))
    assert info["quelle"] == "gelaende" and len(h) == 30 and h[0][0] == 0 and h[-1][0] == 29_000
    assert h[-1][1] > h[0][1]      # Testebene steigt mit der Zeile, nach Sueden waechst die Zeile


def test_schwung_004_hoehe_aus_gelaende(kachel, monkeypatch):
    from app import storage
    from app.analysis.bausteine import schwung_004 as S4
    from app.analysis.rechenwege import datei_fuer
    assert datei_fuer("snowboard_alpin", "schwung", None) in ("schwung_004", "schwung_005", "schwung_006")   # 005 seit 10.12., 006 seit 12.12.2026
    assert datei_fuer("ski_alpin", "detect_v2", None) in ("detect_v2_004", "detect_v2_005")   # 005 seit 24.12.2026
    # nach NORDEN fahren = kleinere Zeile = tiefer in der Testebene (100 m je Zeile) -> bergab
    gps = [[t * 1000, 47.1 + t * 0.002, 13.5, 8.0] for t in range(60)]
    monkeypatch.setattr(storage, "load_gps", lambda u, roh=False: gps)
    monkeypatch.setattr(storage, "load_hoehe", lambda u: None)
    monkeypatch.setattr(S4, "lastreihe", lambda s: None)
    seg = {"t_start_ms": 0, "t_end_ms": 59_000, "t_start_session_ms": 0, "t_end_session_ms": 59_000,
           "distance_m": 13000.0, "duration_s": 59}
    sess = SimpleNamespace(sport_class="snowboard_alpin", session_uuid="x", trim_start_ms=0, id=1)
    res = SimpleNamespace(segments_json=json.dumps([seg]), sensitivity_json=None, metrics_json="{}")
    assert S4.setzen(sess, res)
    m = json.loads(res.metrics_json)
    assert m["hoehe"]["quelle"] == "gelaende" and m["hoehe"]["modell"] == G.MODELL
    assert 75 <= m["hoehe"]["ab"] <= 83 and "hoehe_fehlt" not in m      # 0,118° = 0,83 Zeilen à 100 m
    assert json.loads(res.segments_json)[0]["sw_hm_ab"] == m["hoehe"]["ab"]
    # ausserhalb freigegebener Kacheln: keine Hoehenmeter, Grund vermerkt
    gps[:] = [[t * 1000, 46.5 + t * 0.0001, 11.5, 8.0] for t in range(60)]
    G._LETZTE.clear()
    res = SimpleNamespace(segments_json=json.dumps([seg]), sensitivity_json=None, metrics_json=json.dumps(m))
    assert S4.setzen(sess, res)
    m = json.loads(res.metrics_json)
    assert "hoehe" not in m and m["hoehe_fehlt"]["grund"] == G.NICHT_FREIGEGEBEN
    assert "sw_hm_ab" not in json.loads(res.segments_json)[0]


def test_schwung_004_datei_bleibt_datei(kachel, monkeypatch):
    from app import storage
    from app.analysis.bausteine import schwung_004 as S4
    gps = [[t * 1000, 47.5, 13.5, 8.0] for t in range(60)]
    monkeypatch.setattr(storage, "load_gps", lambda u, roh=False: gps)
    monkeypatch.setattr(storage, "load_hoehe", lambda u: [[t * 1000, 2000.0 - 2 * t] for t in range(60)])
    monkeypatch.setattr(S4, "lastreihe", lambda s: None)
    seg = {"t_start_session_ms": 0, "t_end_session_ms": 59_000, "distance_m": 600.0, "duration_s": 59}
    sess = SimpleNamespace(sport_class="ski_alpin", session_uuid="y", trim_start_ms=0, id=2)
    res = SimpleNamespace(segments_json=json.dumps([seg]), sensitivity_json=None, metrics_json="{}")
    assert S4.setzen(sess, res)
    m = json.loads(res.metrics_json)
    assert m["hoehe"]["quelle"] == "datei" and m["hoehe"]["ab"] == 116 and "modell" not in m["hoehe"]


def test_andere_sportart_unberuehrt():
    from app.analysis.bausteine import schwung_004 as S4
    res = SimpleNamespace(segments_json="[]", sensitivity_json=None, metrics_json="{}")
    assert S4.setzen(SimpleNamespace(sport_class="pumpfoil"), res) is False and res.metrics_json == "{}"


def test_detect_v2_004_hat_alles_aus_003():
    from app.analysis.bausteine import detect_v2_003 as D3
    from app.analysis.bausteine import detect_v2_004 as D4
    for name in ("detector_v2_enabled", "lifte_bestimmen", "lift_maske", "detect_v2", "HL_STEIG_MPS"):
        assert getattr(D4, name) is getattr(D3, name)
    assert D4.analyze_session_v2 is not D3.analyze_session_v2 and D4.ALGO_VERSION.endswith("-004")
