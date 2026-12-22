"""Fertige Aufnahmen packen: viele Bloecke -> ein `roh.zip` (docs/ROHDATEN-PAKETE.md, 22.12.2026).

Reihenfolge je Aufnahme: schreiben, auf die Platte zwingen, Byte fuer Byte pruefen, Leser vergleichen, umbenennen, erst dann die
Einzeldateien loeschen — jede nur, wenn sie seit dem Einlesen unveraendert ist. Bei jedem Zweifel bleibt alles, wie es war."""
from __future__ import annotations

import os
import struct
import time
import zipfile
from pathlib import Path

import numpy as np

from . import rohpfad, storage
from .rohpfad import ARTEN, PAKET


class PackFehler(Exception):
    pass


def bloecke(wurzel: str) -> dict[str, os.stat_result]:
    """{„art/name": stat} der einzeln liegenden Bloecke. Unerwartetes (Unterordner, Links, halbe Dateien) -> PackFehler."""
    out: dict[str, os.stat_result] = {}
    for art in ARTEN:
        try:
            with os.scandir(f"{wurzel}/{art}") as it:
                for e in it:
                    if not e.is_file(follow_symlinks=False):
                        raise PackFehler(f"{art}/{e.name} ist keine gewoehnliche Datei")
                    if e.name.endswith((".neu", ".tmp", ".imp-tmp")):
                        raise PackFehler(f"{art}/{e.name}: angefangene Datei")
                    out[f"{art}/{e.name}"] = e.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
    return out


def _marke(s: os.stat_result) -> tuple:
    return s.st_ino, s.st_size, s.st_mtime_ns


def _lesen(pfad: str) -> bytes:
    with open(pfad, "rb") as f:
        return f.read()


def _sicht(uuid: str) -> dict:
    """Alles, was die Leser aus den Rohdaten machen — einmal aus den Dateien, einmal aus dem Paket muss es gleich sein."""
    out = {"gps": repr(storage.load_gps(uuid, roh=True)), "accel_t0": storage.load_accel_t0(uuid), "accel_t1": storage.load_accel_t1(uuid),
           "gyro_t0": storage.load_gyro_t0(uuid), "mag_t0": storage.load_mag_t0(uuid), "gps_ende": storage.gps_last_ms(uuid),
           "hr_ende": storage.hr_last_ms(uuid)}
    for art in ("accel", "gyro", "mag"):
        out[art + "_laengen"] = storage.chunk_laengen(uuid, art)
        a = {"accel": storage.load_accel, "gyro": storage.load_gyro, "mag": storage.load_mag}[art](uuid)
        out[art] = (a.shape, a.tobytes())
    return out


def packen(uuid: str, loeschen: bool = True) -> dict:
    """Eine Aufnahme packen. -> {„bloecke", „bytes", „paket", „geloescht"}; {} = nichts zu tun. PackFehler = unveraendert gelassen."""
    d = storage.session_dir(uuid)
    w = os.fspath(d)
    if not os.path.isdir(w):
        return {}
    lose = bloecke(w)
    if not lose:
        return {}
    altes = rohpfad.paket(w)
    ziel, neu = f"{w}/{PAKET}", f"{w}/{PAKET}.neu"
    erwartet = set(lose) | ({f"{a}/{n}" for a, e in altes.arten.items() for n in e} if altes else set())
    try:
        with open(neu, "wb") as fh:
            with zipfile.ZipFile(fh, "w", allowZip64=True) as z:
                for rel in sorted(erwartet):
                    art, _, name = rel.partition("/")
                    if rel in lose:
                        inhalt, zeit = _lesen(f"{w}/{rel}"), int(lose[rel].st_mtime)
                    else:
                        inhalt, zeit = altes.lesen(art, name), rohpfad.zeit_aus_extra(altes.info(art, name))
                    zi = zipfile.ZipInfo(rel, time.gmtime(max(zeit, 315532800))[:6])
                    zi.extra = struct.pack("<HHBi", 0x5455, 5, 1, zeit)
                    zi.external_attr = 0o100644 << 16
                    zi.compress_type = zipfile.ZIP_DEFLATED if len(inhalt) > 64 else zipfile.ZIP_STORED
                    z.writestr(zi, inhalt)
            fh.flush()
            os.fsync(fh.fileno())
        # 2) unabhaengig neu oeffnen, jeden Block vergleichen
        with zipfile.ZipFile(neu) as z:
            if sorted(z.namelist()) != sorted(erwartet):
                raise PackFehler("Namen im Paket stimmen nicht")
            for rel in erwartet:
                if rel in lose:
                    soll = _lesen(f"{w}/{rel}")
                else:
                    art, _, name = rel.partition("/")
                    soll = altes.lesen(art, name)
                if z.read(rel) != soll:
                    raise PackFehler(f"{rel}: Inhalt weicht ab")
        # 3) Leser vergleichen — dafuer das Paket kurz unter seinem richtigen Namen (Einzeldateien haben Vorrang, nichts aendert sich)
        with rohpfad.nie_paket() if altes is None else _egal():
            vorher = _sicht(uuid)
        os.replace(neu, ziel)
        ordner = os.open(w, os.O_RDONLY)
        try:
            os.fsync(ordner)
        finally:
            os.close(ordner)
        with rohpfad.nur_paket():
            nachher = _sicht(uuid)
        falsch = [k for k in vorher if vorher[k] != nachher[k]]
        if falsch:
            if altes is None:
                os.unlink(ziel)
            raise PackFehler("Leser liefern anderes: " + ", ".join(falsch))
    finally:
        if os.path.exists(neu):
            os.unlink(neu)
    erg = {"bloecke": len(lose), "bytes": sum(s.st_size for s in lose.values()), "paket": os.path.getsize(ziel), "geloescht": 0}
    if loeschen:
        erg["geloescht"] = einzelne_loeschen(w, lose)
    return erg


class _egal:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def einzelne_loeschen(w: str, lose: dict[str, os.stat_result]) -> int:
    n = 0
    for rel, s in lose.items():
        p = f"{w}/{rel}"
        try:
            if _marke(os.lstat(p)) == _marke(s):
                os.unlink(p)
                n += 1
        except FileNotFoundError:
            continue
    for art in ARTEN:
        try:
            os.rmdir(f"{w}/{art}")          # nur, wenn leer
        except OSError:
            pass
    return n


def faellig(db, tage: int = 7, ids: list[int] | None = None) -> list[tuple[int, str]]:
    """(id, uuid) fertiger Aufnahmen, die seit `tage` Tagen zu Ende und deren Bloecke ebenso lange unveraendert sind."""
    from datetime import datetime, timedelta, timezone

    from . import models
    q = db.query(models.Session.id, models.Session.session_uuid)
    if ids:
        q = q.filter(models.Session.id.in_(ids))
    else:
        grenze = datetime.now(timezone.utc) - timedelta(days=tage)
        q = q.filter(models.Session.status == "analyzed", models.Session.ended_at < grenze, models.Session.created_at < grenze)
    return [(i, u) for i, u in q.order_by(models.Session.id) if storage.uuid_erlaubt(u)]


def ruhig(uuid: str, tage: int = 7) -> bool:
    """Seit `tage` Tagen kein Block dazugekommen oder geaendert? (Ordner-Zeit = zuletzt angelegt/geloescht/ersetzt)"""
    w = os.fspath(storage.session_dir(uuid))
    juengste, da = 0.0, False
    for art in ARTEN:
        try:
            juengste = max(juengste, os.stat(f"{w}/{art}").st_mtime)
            da = da or any(True for _ in os.scandir(f"{w}/{art}"))
        except FileNotFoundError:
            continue
    return da and time.time() - juengste > tage * 86400
