"""Rohdaten-Pakete (docs/ROHDATEN-PAKETE.md): gepackt muss alles genau so lesbar sein wie vorher, und nichts darf verloren gehen."""
import json
import os
import shutil
import subprocess
import time
import uuid as U

import numpy as np
import pytest

from app import accel_abdeckung, rohpaket, rohpfad, storage


def _aufnahme(n=30) -> str:
    u = "pk-" + U.uuid4().hex[:12]
    rng = np.random.default_rng(1)
    storage.write_meta(u, {"zeit_v": 2})
    for i in range(n):
        roh = rng.integers(-2000, 2000, (100, 3), dtype="<i2").tobytes()
        storage.save_accel_raw(u, i, roh, t0_ms=i * 4000, t1_ms=i * 4000 + 3990 if i % 3 == 0 else None)
        storage.save_gps_chunk(u, i, [[i * 4000 + k * 1000, 47.1 + i / 1e4, 8.1, 3.2, 120, 4] for k in range(4)])
        if i < 5:
            d = storage.session_dir(u)
            (d / "gyro" / f"{i}.bin").write_bytes(roh[:300])
            (d / "gyro" / f"{i}.t0").write_text(str(i * 4000))
            storage.save_hr_chunk(u, i, [[i * 1000, 100 + i]])
    alt = time.time() - 30 * 86400
    for w, _d, fs in os.walk(storage.session_dir(u)):
        for f in fs:
            os.utime(os.path.join(w, f), (alt, alt))
    return u


def _alles(u):
    d = storage.session_dir(u)
    return {str(p.relative_to(d)): (p.read_bytes(), int(p.stat().st_mtime), p.stat().st_size) for p in d.rglob("*") if p.is_file()}


@pytest.fixture
def u():
    x = _aufnahme()
    yield x
    shutil.rmtree(storage.session_dir(x), ignore_errors=True)


def test_gepackt_ist_alles_gleich(u):
    from app.analysis.timebase import _accel_chunk_counts
    d = storage.session_dir(u)
    vorher, sicht, zahl, abd = _alles(u), rohpaket._sicht(u), _accel_chunk_counts(u), accel_abdeckung._bloecke(u)
    erg = rohpaket.packen(u)
    assert erg["bloecke"] == erg["geloescht"] == len(vorher) - 1
    assert sorted(os.listdir(d)) == ["meta.json", "roh.zip"]              # wirklich nur noch zwei Dateien
    assert _alles(u) == vorher and rohpaket._sicht(u) == sicht and _accel_chunk_counts(u) == zahl
    assert accel_abdeckung._bloecke(u) == abd
    assert d.exists() and (d / "gps").is_dir() and (d / "gps").exists() and not (d / "mag").exists()
    assert (d / "accel" / "3.bin").is_file() and not (d / "accel" / "999.bin").exists()
    assert {p.name for p in d.iterdir()} == {"meta.json", "gps", "accel", "gyro", "hr"}
    assert len(list((d / "accel").glob("*.t1"))) == 10 and len(list(d.glob("accel/*.bin"))) == 30
    with (d / "gps" / "0.json").open() as f:
        assert len(json.load(f)) == 4
    with pytest.raises(FileNotFoundError):
        (d / "accel" / "999.bin").read_bytes()
    assert rohpaket.packen(u) == {}


def test_unzip_stellt_den_alten_ordner_her(u, tmp_path):
    vorher = _alles(u)
    rohpaket.packen(u)
    if shutil.which("unzip"):
        subprocess.run(["unzip", "-q", os.fspath(storage.session_dir(u) / "roh.zip"), "-d", str(tmp_path)], check=True)
        for rel, (inhalt, zeit, _g) in vorher.items():
            if rel != "meta.json":
                assert (tmp_path / rel).read_bytes() == inhalt and int((tmp_path / rel).stat().st_mtime) == zeit
    assert rohpfad.entpacken(storage.session_dir(u)) == len(vorher) - 1
    assert _alles(u) == vorher and not os.path.exists(os.fspath(storage.session_dir(u)) + "/roh.zip")


def test_nachgereichte_und_korrigierte_bloecke(u):
    from app import zeitversatz
    rohpaket.packen(u)
    storage.save_gps_chunk(u, 0, [[7, 1.0, 2.0, 3.0, 4, 5]])               # korrigiert: die einzelne Datei gilt
    storage.save_accel_raw(u, 30, b"\x01\x00" * 6, t0_ms=120000)           # nachgereicht
    assert storage.load_gps(u, roh=True)[0][0] == 7 and storage.load_accel(u).shape[0] == 3002 and len(storage.load_accel_t0(u)) == 31
    sicht = rohpaket._sicht(u)
    assert rohpaket.packen(u)["bloecke"] == 3
    assert rohpaket._sicht(u) == sicht
    t0 = storage.load_accel_t0(u)
    zeitversatz.dateien_schieben(u, 500)                                    # schreibt Zeitstempel neu
    assert storage.load_accel_t0(u) == {k: v + 500 for k, v in t0.items()}
    (storage.session_dir(u) / "accel" / "0.bin").unlink()                   # Loeschen wirkt, obwohl er im Paket steckte
    assert not (storage.session_dir(u) / "accel" / "0.bin").exists() and storage.load_accel(u).shape[0] == 2902


def test_bei_fehlern_bleibt_alles(u, monkeypatch):
    vorher = _alles(u)
    d = os.fspath(storage.session_dir(u))
    echt = rohpaket._lesen
    aufruf = {"n": 0}

    def wackelt(p):                                                        # beim zweiten Lesen (Vergleich) anderer Inhalt
        aufruf["n"] += 1
        return echt(p) + (b"x" if aufruf["n"] == 100 else b"")
    monkeypatch.setattr(rohpaket, "_lesen", wackelt)
    with pytest.raises(rohpaket.PackFehler):
        rohpaket.packen(u)
    monkeypatch.setattr(rohpaket, "_lesen", echt)
    assert _alles(u) == vorher and not [x for x in os.listdir(d) if x.startswith("roh")]
    # waehrend des Packens geaenderter Block wird nicht geloescht
    lose = rohpaket.bloecke(d)
    storage.save_gps_chunk(u, 2, [[1, 2, 3, 4, 5, 6]])
    rohpaket.einzelne_loeschen(d, lose)
    assert os.path.exists(d + "/gps/2.json")
    # angefangene Dateien: Finger weg
    open(d + "/gps/9.json.neu", "w").close()
    with pytest.raises(rohpaket.PackFehler):
        rohpaket.packen(u)


def test_kaputtes_paket_ist_kein_leeres(u):
    rohpaket.packen(u)
    p = os.fspath(storage.session_dir(u)) + "/roh.zip"
    roh = bytearray(open(p, "rb").read())
    roh[200] ^= 0xFF
    open(p + ".x", "wb").write(roh)
    os.replace(p + ".x", p)
    with pytest.raises(Exception):
        storage.load_accel(u)


def test_ruhig_und_loeschen(u):
    assert not rohpaket.ruhig(u)                                           # Ordner eben erst beschrieben
    alt = time.time() - 8 * 86400
    for a in rohpfad.ARTEN:
        if os.path.isdir(f"{os.fspath(storage.session_dir(u))}/{a}"):
            os.utime(f"{os.fspath(storage.session_dir(u))}/{a}", (alt, alt))
    assert rohpaket.ruhig(u)
    rohpaket.packen(u)
    assert not rohpaket.ruhig(u)                                           # nichts Einzelnes mehr da
    shutil.rmtree(storage.session_dir(u))
    assert not storage.session_dir(u).exists() and storage.load_accel(u).shape == (0, 3)


def test_ersatzserver_loescht_gepackte_bloecke(tmp_path):
    from app.federation import hotswap as h
    u = _aufnahme()
    q = os.fspath(storage.session_dir(u))
    E = tmp_path
    (E / "data").mkdir()
    shutil.copytree(q, E / "data" / u)
    rel = [f"data/{u}/{r}" for r in rohpaket.bloecke(q)]
    rohpaket.packen(u)
    shutil.copy2(q + "/roh.zip", E / "data" / u / "roh.zip")
    (E / "data" / u / "gps" / "1.json").write_text("anders")               # weicht vom Paket ab: zaehlt als gewoehnliche Loeschung
    weg = E / "voll-weg.txt"
    weg.write_text("\n".join(rel) + "\n")
    st = {"voll_start": 1.0, "voll_gesehen": 10}
    assert h._loeschungen(E, st, {}, weg, 0) is False and st["weg_ab"]      # Zeit um: naechster Takt macht weiter
    erg = {}
    while not h._loeschungen(E, st, erg, weg, time.time() + 30):
        pass
    assert (E / "data" / u / "gps" / "1.json").exists()                    # juenger als der Durchgang -> bleibt
    assert not (E / "data" / u / "accel").exists() and not weg.exists() and "loesch_halt" not in st
    shutil.rmtree(q, ignore_errors=True)


# ------------------------------------------------------------------ Zusammenfuehren, Aufloesen, Teilen (Jan, 22.12.2026: „auch bei
# getrimmten und zusammengefuehrten … auch wenn 4 zusammengefuehrt wurden oder zusammengefuehrte wieder zusammengefuehrt wurden")
@pytest.fixture
def ohne_analyse(monkeypatch):
    import app.api.sessions as api_sessions
    from app import merge, split
    monkeypatch.setattr(merge, "run_analysis", lambda db, s: None)
    monkeypatch.setattr(split, "run_analysis", lambda db, s: None)
    monkeypatch.setattr(api_sessions, "_spot_nachziehen", lambda db, s: None)


def _in_db(db, uid, start, minuten=5, trim=None):
    from datetime import timedelta

    from app import models
    u = "pk-" + U.uuid4().hex[:12]
    n = minuten * 60
    for k in range(n // 10):
        storage.save_gps_chunk(u, k, [[(k * 10 + i) * 1000, 46.9661 + (k * 10 + i) * 1e-5, 7.385, 4.0] for i in range(10)])
        a = np.full((250, 3), k + start.minute, dtype="<i2")
        storage.save_accel_raw(u, k, a.tobytes(), t0_ms=k * 10_000)
        (storage.session_dir(u) / "gyro" / f"{k}.bin").write_bytes(a.tobytes())
        (storage.session_dir(u) / "gyro" / f"{k}.t0").write_text(str(k * 10_000))
    s = models.Session(session_uuid=u, user_id=uid, sport="pumpfoil", started_at=start, ended_at=start + timedelta(minutes=minuten),
                       gps_hz=1, accel_hz=25, accel_scale=2048, status="analyzed", place_lat=46.9661, place_lon=7.385, is_pumpfoil=True,
                       trim_start_ms=trim[0] if trim else None, trim_end_ms=trim[1] if trim else None)
    db.add(s)
    db.commit()
    return s


def _roh(s):
    return {k: v[0] for k, v in _alles(s.session_uuid).items()}


def _ablauf(db, uid, gepackt):
    """4 Aufnahmen (2 getrimmt) vereinen, mit einer weiteren und noch einmal mit zwei vereinten vereinen, alles aufloesen, teilen."""
    from datetime import datetime, timedelta, timezone

    from app import merge, split
    t = datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc)
    pack = (lambda s: rohpaket.packen(s.session_uuid)) if gepackt else (lambda s: None)
    teile = [_in_db(db, uid, t + timedelta(minutes=8 * i), trim=(30_000, 200_000) if i % 2 else None) for i in range(7)]
    for s in teile:
        pack(s)
    aus = []
    m1 = merge.merge_sessions(db, teile[:4]); pack(m1); aus.append(_roh(m1))
    m2 = merge.merge_sessions(db, [m1, teile[4]]); pack(m2); aus.append(_roh(m2))
    m3 = merge.merge_sessions(db, teile[5:]); pack(m3)
    m4 = merge.merge_sessions(db, [m2, m3]); pack(m4); aus.append(_roh(m4))
    if gepackt:
        for s in (*teile, m1, m2, m3, m4):
            assert not rohpaket.bloecke(os.fspath(storage.session_dir(s.session_uuid)))
    ordner = [storage.session_dir(m.session_uuid) for m in (m4, m2, m1, m3)]
    for m in (m4, m2, m1, m3):
        merge.unmerge_session(db, m)
    assert not any(d.exists() for d in ordner)                              # samt Paket weg
    assert all(not s.deleted and s.merged_into is None for s in teile)
    aus.append([_roh(s) for s in teile])
    a, b, c = split.split_session(db, teile[1], [70_000, 150_000])
    for x in (a, b, c):
        pack(x)
    aus.append([(_roh(x), x.trim_start_ms, x.trim_end_ms) for x in (a, b, c)])
    split.unsplit_session(db, b)
    assert not teile[1].deleted
    aus.append(_roh(teile[1]))
    return aus


def test_vereinen_verschachtelt_getrimmt_aufloesen_teilen(client, ohne_analyse, monkeypatch):
    from app import merge
    from app.db import SessionLocal
    monkeypatch.setattr(merge, "can_merge", lambda s: (True, ""))
    r = client.post("/api/auth/register", json={"email": "paket@example.com", "password": "supersecret"})
    assert r.status_code in (200, 201)
    from app import models
    db = SessionLocal()
    try:
        uid = db.query(models.User).filter_by(email="paket@example.com").one().id
        lose, gepackt = _ablauf(db, uid, False), _ablauf(db, uid, True)
        assert len(lose[0]) > 20 and lose == gepackt
    finally:
        db.close()


def test_aufloesen_trotz_rekord_und_nie_an_einer_normalen_aufnahme(client, ohne_analyse, monkeypatch):
    """22.12.2026: Rekorde, Bloecke und Kommentare liessen das Aufloesen scheitern; an einer Aufnahme mit Garmin-Doppel haette es die
    echte Aufnahme geloescht."""
    from datetime import datetime, timedelta, timezone

    from app import kommentare, merge, models
    from app.db import SessionLocal
    monkeypatch.setattr(merge, "can_merge", lambda s: (True, ""))
    r = client.post("/api/auth/register", json={"email": "loesen@example.com", "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    db = SessionLocal()
    try:
        uid = db.query(models.User).filter_by(email="loesen@example.com").one().id
        t = datetime(2026, 10, 2, 8, 0, tzinfo=timezone.utc)
        a, b, c, doppel = (_in_db(db, uid, t + timedelta(minutes=8 * i)) for i in range(4))
        m = merge.merge_sessions(db, [a, b])
        db.add(models.IngestChunk(session_id=m.id, kind="gps", index=0, sample_count=1))
        db.add(models.ChatMessage(scope=kommentare.scope(m.id), user_id=uid, text="schoen"))
        db.flush()
        db.commit()
        rohpaket.packen(m.session_uuid)
        ordner, mid = storage.session_dir(m.session_uuid), m.id
        assert client.get(f"/api/sessions/{mid}", headers=kopf).json()["merged_count"] == 2
        assert client.post(f"/api/sessions/{mid}/unmerge", headers=kopf).status_code == 200
        db.expire_all()
        assert db.get(models.Session, mid) is None and not ordner.exists() and not a.deleted and not b.deleted
        assert db.query(models.ChatMessage).filter_by(scope=kommentare.scope(a.id)).count() == 1
        # Doppel an einer normalen Aufnahme: kein Knopf, kein Aufloesen, nichts geloescht
        doppel.merged_into, doppel.deleted = c.id, True
        db.commit()
        assert client.get(f"/api/sessions/{c.id}", headers=kopf).json()["merged_count"] == 0
        assert client.post(f"/api/sessions/{c.id}/unmerge", headers=kopf).status_code == 400
        db.expire_all()
        assert db.get(models.Session, c.id) is not None and storage.load_accel(c.session_uuid).shape[0] > 0
    finally:
        db.close()
