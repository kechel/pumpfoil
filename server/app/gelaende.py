"""Hoehe aus einem Gelaendemodell fuer Aufnahmen ohne eigene Hoehe (Ski/Snowboard alpin) — 07.12.2026, Jans OK.

Handy-Recorder und die eigenen Uhr-Apps speichern keine Hoehe (GPS-Punkte [t, lat, lon, speed, ...]); nur FIT-Dateien
bringen sie mit (hoehe.json, storage.load_hoehe). Fuer alle anderen kommt die Hoehe hier aus dem Gelaendemodell.

QUELLE: Copernicus DEM GLO-30 (30 m, weltweit), als Cloud-Optimized GeoTIFF aus dem oeffentlichen AWS-Open-Data-Bucket
`copernicus-dem-30m` (https://registry.opendata.aws/copernicus-dem/). Lizenz: frei nutzbar mit Quellenangabe —
„© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and
ESA; all rights reserved". Es ist ein Oberflaechenmodell (DSM): Wald und Gebaeude zaehlen mit, auf Pisten (frei) ohne
Bedeutung, auf Waldwegen und unter Liften durch den Wald moeglich.

DATENSPARSAM: Beim Abruf geht NUR die Kachelkennung (1°x1°, z. B. N47E013) als Dateiname an den Anbieter — keine
Koordinaten, keine Session, kein Konto, keine eigenen Kopfzeilen. Die Kachel liegt danach lokal (GELAENDE_DIR, Vorgabe
server/data/geo/dem/) und wird nie wieder geholt. Ohne Netz: GELAENDE_LADEN=0, dann nur lokale Kacheln.

DETERMINISMUS (alle Knoten rechnen dasselbe): benutzt wird eine Kachel nur, wenn sie in app/gelaende_kacheln.py steht
UND die Datei genau diese SHA-256 hat. Fehlt eine noetige Kachel (nicht freigegeben, nicht ladbar, falsche Pruefsumme),
gibt es fuer die GANZE Aufnahme keine Hoehe — nie eine teilweise oder andere — und der Grund wird vermerkt
(metrics.hoehe_fehlt). Lesen ohne GDAL: eigener kleiner TIFF-Leser (Deflate + Gleitkomma-Praediktor, so liefert
Copernicus die Kacheln); damit haengt das Ergebnis an keiner Bibliotheksfassung. Hoehe = bilineare Interpolation der
vier Nachbarpunkte (Pixel = Punkt, GeoTIFF RasterPixelIsPoint), auf 0,1 m gerundet; am Kachelrand die letzte Zeile.

RECHENZEIT: je Aufnahme nur die Bloecke (1024x1024) der Kachel, in denen ihre Punkte liegen, je Block einmal entpackt.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import struct
import zlib
from pathlib import Path

import numpy as np

from .gelaende_kacheln import KACHELN

log = logging.getLogger(__name__)

MODELL = "copernicus-glo30"
QUELLE_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif"
LADE_TIMEOUT_S = 120.0
_VERZEICHNIS_VORGABE = Path(__file__).resolve().parents[1] / "data" / "geo" / "dem"

# Gruende fuer „keine Hoehe" (metrics.hoehe_fehlt.grund)
NICHT_FREIGEGEBEN = "nicht_freigegeben"   # Kachel steht nicht in gelaende_kacheln.py (ueberall gleich)
NICHT_GELADEN = "nicht_geladen"           # freigegeben, aber lokal nicht da und nicht ladbar (nur dieser Knoten)
PRUEFSUMME = "pruefsumme"                 # Datei da, aber andere Bytes als freigegeben
FORMAT = "format"                         # Datei laesst sich nicht lesen
LUECKE = "luecke"                         # Kachel ohne Wert an einem Punkt (NoData)


def verzeichnis() -> Path:
    return Path(os.environ.get("GELAENDE_DIR") or _VERZEICHNIS_VORGABE)


def laden_erlaubt() -> bool:
    return (os.environ.get("GELAENDE_LADEN") or "1").strip() not in ("0", "false", "nein", "no")


def kachel_id(lat: float, lon: float) -> str:
    """1°-Kachel nach der Suedwest-Ecke: (47.27, 13.44) -> N47E013, (-0.5, -70.2) -> S01W071."""
    a, o = math.floor(lat), math.floor(lon)
    return f"{'N' if a >= 0 else 'S'}{abs(a):02d}{'E' if o >= 0 else 'W'}{abs(o):03d}"


def anbieter_name(kid: str) -> str:
    """Dateiname beim Anbieter: N47E013 -> Copernicus_DSM_COG_10_N47_00_E013_00_DEM."""
    return f"Copernicus_DSM_COG_10_{kid[:3]}_00_{kid[3:]}_00_DEM"


def kachel_pfad(kid: str) -> Path:
    return verzeichnis() / f"{anbieter_name(kid)}.tif"


# ------------------------------------------------------------------ TIFF lesen
_TYP_BYTES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 16: 8}
_TYP_FMT = {1: "B", 3: "H", 4: "I", 8: "h", 9: "i", 11: "f", 12: "d", 16: "Q"}


class Kachel:
    """Erste Bildebene (volle Aufloesung) einer GeoTIFF-Kachel: Kopf beim Oeffnen, Bloecke bei Bedarf."""

    def __init__(self, pfad: Path):
        self.pfad = pfad
        with open(pfad, "rb") as f:
            kopf = f.read(16)
            if kopf[:4] != b"II*\x00":
                raise ValueError("kein klassisches Little-Endian-TIFF")
            (ifd,) = struct.unpack("<I", kopf[4:8])
            f.seek(ifd)
            (n,) = struct.unpack("<H", f.read(2))
            tags = {}
            for _ in range(n):
                tag, typ, cnt, val = struct.unpack("<HHII", f.read(12))
                tags[tag] = (typ, cnt, val)
            werte = {}
            for tag, (typ, cnt, val) in tags.items():
                groesse = _TYP_BYTES.get(typ, 1) * cnt
                if typ == 2:
                    if groesse <= 4:
                        roh = struct.pack("<I", val)[:cnt]
                    else:
                        f.seek(val)
                        roh = f.read(cnt)
                    werte[tag] = roh.rstrip(b"\x00").decode("latin-1")
                    continue
                fmt = _TYP_FMT.get(typ)
                if fmt is None:
                    continue
                if groesse <= 4:
                    roh = struct.pack("<I", val)[:groesse]
                else:
                    f.seek(val)
                    roh = f.read(groesse)
                werte[tag] = struct.unpack(f"<{cnt}{fmt}", roh)
        def eins(tag, vorgabe=None):
            v = werte.get(tag)
            return v[0] if v else vorgabe
        self.breite, self.hoehe_px = int(eins(256)), int(eins(257))
        if eins(258) != 32 or eins(339, 1) != 3 or eins(277, 1) != 1:
            raise ValueError("nur Float32 mit einem Kanal")
        self.kompression = int(eins(259, 1))
        if self.kompression not in (1, 8, 32946):
            raise ValueError(f"Kompression {self.kompression} nicht unterstuetzt")
        self.praediktor = int(eins(317, 1))
        if self.praediktor not in (1, 3):
            raise ValueError(f"Praediktor {self.praediktor} nicht unterstuetzt")
        if 322 not in werte:
            raise ValueError("nur gekachelte TIFFs (COG)")
        self.bw, self.bh = int(eins(322)), int(eins(323))
        self.offsets, self.laengen = werte[324], werte[325]
        self.spalten_bloecke = -(-self.breite // self.bw)
        sx, sy = werte[33550][0], werte[33550][1]
        tp = werte[33922]
        self.lon0, self.lat0, self.sx, self.sy = tp[3] - tp[0] * sx, tp[4] + tp[1] * sy, sx, sy
        # RasterPixelIsArea (Vorgabe in GeoTIFF): Wert gilt fuer die Pixelmitte -> halbes Pixel verschieben
        geo = werte.get(34735) or ()
        raster = 1
        for k in range(4, len(geo) - 3, 4):
            if geo[k] == 1025:
                raster = geo[k + 3]
        self.versatz = 0.5 if raster == 1 else 0.0
        nd = werte.get(42113)
        self.nodata = float(nd) if nd not in (None, "") else None

    def _block(self, f, k: int) -> np.ndarray:
        f.seek(self.offsets[k])
        roh = f.read(self.laengen[k])
        if self.kompression != 1:
            roh = zlib.decompress(roh)
        if self.praediktor == 3:
            # Gleitkomma-Praediktor (TIFF Tech Note 3): Bytes je Zeile differenziert und nach Byte-Ebene sortiert
            # (hoechstwertiges Byte zuerst) -> aufsummieren (mod 256), zurueck zu Big-Endian-Float32.
            a = np.frombuffer(roh, np.uint8).reshape(self.bh, self.bw * 4)
            a = np.cumsum(a, axis=1, dtype=np.uint8)
            a = a.reshape(self.bh, 4, self.bw).transpose(0, 2, 1).copy()
            return a.view(">f4")[:, :, 0].astype(np.float64)
        return np.frombuffer(roh, "<f4").reshape(self.bh, self.bw).astype(np.float64)

    def werte(self, lat, lon) -> np.ndarray:
        """Bilineare Hoehe je Punkt (NaN bei NoData)."""
        lat = np.asarray(lat, dtype=np.float64)
        lon = np.asarray(lon, dtype=np.float64)
        r = (self.lat0 - lat) / self.sy - self.versatz
        c = (lon - self.lon0) / self.sx - self.versatz
        r = np.clip(r, 0.0, self.hoehe_px - 1.0)
        c = np.clip(c, 0.0, self.breite - 1.0)
        r0 = np.minimum(np.floor(r).astype(np.int64), self.hoehe_px - 2)
        c0 = np.minimum(np.floor(c).astype(np.int64), self.breite - 2)
        fr, fc = r - r0, c - c0
        bloecke: dict[int, np.ndarray] = {}
        out = np.empty(lat.size, dtype=np.float64)
        with open(self.pfad, "rb") as f:
            def px(rr, cc):
                k = (rr // self.bh) * self.spalten_bloecke + (cc // self.bw)
                vals = np.empty(rr.size, dtype=np.float64)
                for kk in np.unique(k):
                    kk = int(kk)
                    if kk not in bloecke:
                        bloecke[kk] = self._block(f, kk)
                    sel = k == kk
                    vals[sel] = bloecke[kk][rr[sel] % self.bh, cc[sel] % self.bw]
                return vals
            v00, v01 = px(r0, c0), px(r0, c0 + 1)
            v10, v11 = px(r0 + 1, c0), px(r0 + 1, c0 + 1)
        out[:] = (v00 * (1 - fr) * (1 - fc) + v01 * (1 - fr) * fc + v10 * fr * (1 - fc) + v11 * fr * fc)
        if self.nodata is not None:
            for v in (v00, v01, v10, v11):
                out[v == self.nodata] = np.nan
        return out


# ------------------------------------------------------------------ Kacheln holen und pruefen
_GEPRUEFT: dict[str, tuple] = {}     # Kachel -> (Pfad, Groesse, mtime_ns) der zuletzt gepruefften Datei


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for teil in iter(lambda: f.read(1 << 20), b""):
            h.update(teil)
    return h.hexdigest()


def _stimmt(kid: str, p: Path) -> bool:
    try:
        st = p.stat()
    except OSError:
        return False
    marke = (str(p), st.st_size, st.st_mtime_ns)
    if _GEPRUEFT.get(kid) == marke:
        return True
    if _sha256(p) == KACHELN[kid]:
        _GEPRUEFT[kid] = marke
        return True
    return False


def herunterladen(kid: str, ziel: Path) -> Path:
    """Kachel beim Anbieter holen (NUR die Kachelkennung geht raus, s. Modulkopf), in eine neue Datei neben `ziel`
    schreiben und erst danach an ihren Platz tauschen (nie an Ort und Stelle — server/data ist mit Backups hardgelinkt)."""
    import httpx
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(f".{ziel.name}.{os.getpid()}.neu")
    n = anbieter_name(kid)
    with httpx.stream("GET", QUELLE_URL.format(n=n), timeout=LADE_TIMEOUT_S, follow_redirects=True) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for teil in r.iter_bytes(1 << 20):
                f.write(teil)
    return tmp


def kachel(kid: str, laden: bool | None = None) -> tuple[Kachel | None, str | None]:
    """(Kachel, None) oder (None, Grund). Laedt eine freigegebene, lokal fehlende Kachel, wenn erlaubt."""
    if kid not in KACHELN:
        return None, NICHT_FREIGEGEBEN
    p = kachel_pfad(kid)
    if not _stimmt(kid, p):
        if not (laden_erlaubt() if laden is None else laden):
            return None, (PRUEFSUMME if p.exists() else NICHT_GELADEN)
        try:
            tmp = herunterladen(kid, p)
        except Exception as e:  # noqa: BLE001 — ohne Netz: keine Hoehe, vermerkt
            log.warning("gelaende: Kachel %s nicht ladbar: %s", kid, e)
            return None, NICHT_GELADEN
        if _sha256(tmp) != KACHELN[kid]:
            log.warning("gelaende: Kachel %s vom Anbieter hat eine andere Pruefsumme als freigegeben", kid)
            tmp.unlink(missing_ok=True)
            return None, PRUEFSUMME
        os.replace(tmp, p)
        if not _stimmt(kid, p):
            return None, PRUEFSUMME
    try:
        return Kachel(p), None
    except (ValueError, KeyError, IndexError, OSError, struct.error) as e:
        log.warning("gelaende: Kachel %s nicht lesbar: %s", kid, e)
        return None, FORMAT


def hoehen(lat, lon) -> tuple[np.ndarray | None, dict]:
    """Hoehe je Punkt aus dem Gelaendemodell, auf 0,1 m gerundet — oder (None, Vermerk), wenn auch nur eine noetige
    Kachel fehlt (s. Modulkopf: nie eine teilweise Hoehe)."""
    lat = np.asarray(lat, dtype=np.float64)
    lon = np.asarray(lon, dtype=np.float64)
    ids = np.array([kachel_id(a, o) for a, o in zip(lat, lon)])
    kacheln = sorted(set(ids.tolist()))
    out = np.empty(lat.size, dtype=np.float64)
    for kid in kacheln:
        k, grund = kachel(kid)
        if k is None:
            return None, {"grund": grund, "kacheln": kacheln, "modell": MODELL}
        sel = ids == kid
        out[sel] = k.werte(lat[sel], lon[sel])
    if not np.all(np.isfinite(out)):
        return None, {"grund": LUECKE, "kacheln": kacheln, "modell": MODELL}
    return np.round(out, 1), {"quelle": "gelaende", "modell": MODELL, "kacheln": kacheln}


def hoehe_aus_gps(gps) -> tuple[list | None, dict]:
    """Hoehenreihe [[t_ms, m], ...] wie hoehe.json, je GPS-Punkt mit gueltiger Position."""
    pts = [(p[0], p[1], p[2]) for p in (gps or [])
           if len(p) >= 3 and p[1] is not None and p[2] is not None
           and math.isfinite(p[1]) and math.isfinite(p[2]) and not (p[1] == 0 and p[2] == 0)
           and -90 < p[1] < 90 and -180 <= p[2] < 180]
    if len(pts) < 2:
        return None, {"grund": "keine_spur", "kacheln": [], "modell": MODELL}
    a = np.asarray(pts, dtype=np.float64)
    h, info = hoehen(a[:, 1], a[:, 2])
    if h is None:
        return None, info
    return [[int(t), float(z)] for t, z in zip(a[:, 0], h)], info


_LETZTE: dict = {}


def fuer_session(session, gps=None) -> tuple[list | None, dict]:
    """Hoehe einer Session: aus der Datei (hoehe.json, quelle "datei"), sonst aus dem Gelaendemodell (quelle
    "gelaende"), sonst (None, {"grund": ...}). Das letzte Ergebnis je Session bleibt im Prozess (Lauferkennung und
    Hoehenmeter fragen dieselbe Aufnahme kurz nacheinander)."""
    from . import storage
    uuid = session.session_uuid
    try:
        datei = storage.load_hoehe(uuid)
    except Exception:  # noqa: BLE001
        datei = None
    if datei and len(datei) >= 2:
        return datei, {"quelle": "datei"}
    if gps is None:
        gps = storage.load_gps(uuid)
    marke = (uuid, len(gps or []), (gps[0][0], gps[-1][0]) if gps else None, tuple(sorted(KACHELN.items())))
    if _LETZTE.get("marke") == marke:
        return _LETZTE["wert"]
    wert = hoehe_aus_gps(gps)
    _LETZTE.clear()
    _LETZTE.update(marke=marke, wert=wert)
    return wert
