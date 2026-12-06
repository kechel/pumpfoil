"""Heatmap netzweit in Stufe 1 (11.11.2026).

Jan: „spots und heatmaps, ohne sessions … das halte ich ja fuer level 1". Die Heatmap zeigt lokal allen Angemeldeten nur
ZAHLEN je Zelle (wie viele Sessions dort gefahren sind) — genau das reist jetzt: die Heimat legt beim taeglichen
Rechnen (app/heatmap.rechnen) die Ergebnis-Arrays NUR ihrer eigenen Sessions ab (data/heatmap/eigen.npz, alle Stufen
z3..z21, je Art/Sportart/Zeitraum), der Partner holt sie (/fed/v1/heatmap, hoechstens alle HOLEN_S) und zaehlt sie beim
Rechnen dazu. Keine Session, keine Spur, kein Fahrer. Weil die Sessions der Instanzen getrennt sind, ist die Summe je
Zelle exakt (auch auf groben Stufen, die Heimat hat dort schon je Session einmal gezaehlt).
Liefert ein Partner Stufe-1-Zellen, zaehlen seine Stufe-2-Spuren (bestenlisten.heatmap_dazu) nicht mehr extra mit.

Federationsweit (27.11.2026, Jan: „kein node sollte irgendwas auf seinem lvl fehlen"): die Heimat signiert ihre Datei
(Beleg art `heatmap`, Schluessel = Instanz, Inhalt sha256 + stand) und schickt den Beleg im Kopf `Fed-Heatmap-Beleg`
mit. Jeder Knoten bewahrt die Dateien seiner direkten Partner samt Beleg auf und reicht sie unveraendert weiter:
`/fed/v1/heatmaps` = Verzeichnis {herkunft: stand}, `/fed/v1/heatmap?herkunft=<instanz>` = Datei + Beleg. Empfaenger
pruefen den Beleg mit dem Schluessel der Heimat (selbst geholt, events.gastgeber_schluessel) und den Hash der Datei,
nehmen nur neuere Staende (hoechstens AUSLAUF_S alt) und zaehlen sie wie die eines direkten Partners. Die Datei eines
direkten Partners zaehlt auch ohne gueltigen Beleg, wird dann aber nicht weitergereicht.
"""
from __future__ import annotations

import io
import logging
import time

import numpy as np
from sqlalchemy.orm import Session

from . import konfig, signatur
from .modelle import FedPartner

log = logging.getLogger(__name__)
HOLEN_S = 6 * 3600
AUSLAUF_S = 4 * 86400              # weitergereichte Heatmap gilt hoechstens so lange nach ihrem Stand
RELAY_HOLEN_S = 3600               # Verzeichnis weitergereichter Heatmaps hoechstens stuendlich fragen


def _ordner():
    from ..heatmap import ORDNER
    return ORDNER


def eigen_datei():
    return _ordner() / "eigen.npz"


def partner_datei(pid: int):
    return _ordner() / f"fed-{int(pid)}.npz"


def eigene_speichern(neu_cache: dict, jetzt, aggregieren) -> None:
    if not konfig.aktiv():
        return
    from .netzprivat import knoten
    if not knoten()["ort"]:
        eigene_leeren(jetzt)                 # Knoten-Sperre „Ort": keine Heatmap ins Netz (01.12.2026, Review B3)
        return
    from ..heatmap import _atomar
    eigen = {k: v for k, v in neu_cache.items() if not str(k).startswith("fed:")}
    erlaubt, sport_ok = _netz_sids()
    # 01.12.2026 (Review B3 / audit-stufe1 L3, audit-vorschau 10): nur Sessions, deren Ort ins Netz darf, und nur
    # Sportarten, die der Knoten ins Netz gibt (Cache-Eintrag: e[4] = Sportart). Knoten mit Ort aus -> leere Datei
    # (gueltig signiert), damit Partner und Weiterreicher ihre alte Kopie ersetzen statt sie weiter zu zaehlen.
    eigen = {k: v for k, v in eigen.items() if k in erlaubt and sport_ok(v[4] if len(v) > 4 else None)}
    ausgabe, bilanz = aggregieren(eigen, jetzt)
    from ..heatmap import ZEITRAEUME
    ausgabe["stand"] = np.array([jetzt.timestamp()])
    ausgabe["sessions"] = np.array([bilanz.get(n, 0) for n in ZEITRAEUME])
    _atomar(eigen_datei(), lambda f: np.savez_compressed(f, **ausgabe))
    _beleg_schreiben(eigen_datei(), jetzt)


def _beleg_datei(f):
    return f.with_suffix(".beleg.json")


def _beleg_schreiben(f, jetzt) -> None:
    import hashlib
    import json
    from .stufe1 import beleg_art
    ich = konfig.instanz()
    b = beleg_art("heatmap", ich, {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                                   "stand": jetzt.isoformat(timespec="seconds")})
    tmp = _beleg_datei(f).with_suffix(".tmp")
    tmp.write_text(json.dumps(b))
    tmp.replace(_beleg_datei(f))


def _beleg_lesen(f) -> dict | None:
    import json
    try:
        return json.loads(_beleg_datei(f).read_text())
    except (OSError, ValueError):
        return None


def netz_datei(instanz: str):
    import hashlib
    return _ordner() / f"netz-{hashlib.sha256(instanz.lower().encode()).hexdigest()[:20]}.npz"


def beleg_pruefen(db: Session, herkunft: str, b: dict | None, roh: bytes) -> dict | None:
    """Inhalt eines gueltigen Heatmap-Belegs der Heimat `herkunft` fuer genau diese Bytes, sonst None."""
    import hashlib
    from datetime import datetime, timezone
    from .events import gastgeber_schluessel
    from .stufe1 import beleg_pruefen as _bp
    from . import serverliste
    if not isinstance(b, dict) or serverliste.gesperrt(herkunft):
        return None
    inhalt = _bp(b, gastgeber_schluessel(db, herkunft))
    if not inhalt or inhalt.get("heimat") != herkunft or inhalt.get("art") != "heatmap" or inhalt.get("schluessel") != herkunft:
        return None
    if inhalt.get("sha256") != hashlib.sha256(roh).hexdigest():
        return None
    try:
        t = datetime.fromisoformat(str(inhalt.get("stand")))
    except ValueError:
        return None
    if (datetime.now(timezone.utc) - t).total_seconds() > AUSLAUF_S:
        return None
    return inhalt


def bestand_fuer(db: Session) -> dict[str, tuple]:
    """herkunft -> (stand, Datei) aller Heatmaps mit Beleg, die wir weitergeben koennen (eigene, direkte, weitergereichte)."""
    import json
    out: dict[str, tuple] = {}
    kandidaten = [(konfig.instanz(), eigen_datei())]
    kandidaten += [(p.instanz, partner_datei(p.id)) for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False)]
    kandidaten += [(p.instanz, netz_datei(p.instanz)) for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=True)]
    for inst, f in kandidaten:
        b = _beleg_lesen(f) if f.is_file() else None
        if not b:
            continue
        try:
            stand = json.loads(b["inhalt"]).get("stand")
        except (KeyError, ValueError, TypeError):
            continue
        if inst not in out or str(stand) > str(out[inst][0]):
            out[inst] = (stand, f)
    return out


def _netz_sids():
    """(Session-IDs, Sportart-Filter): welche eigenen Sessions mit ihren Zellen ins Netz duerfen.

    R2-F7 (Review 2): wie im Grundaustausch — nicht unter 16, nicht ohne „Ja" (seit 21.11.), keine Gast-/Schattenkonten.
    01.12.2026 (Review B3): dazu Netz-„Ort" wirksam an (Fahrer UND Knoten, netzprivat.ort_ids) — vorher lag die Zelle
    eines Fahrers mit Ort aus an einem einsamen Spot genau auf seinem echten Ort — und der Sportarten-Filter des
    Betreibers (`raus`). Weil Fahrer mit Ort aus gar nicht mitzaehlen, laesst sich eine neue Zelle auch keiner Session
    ohne Ort zuordnen (s. stufe1.spots_stand, RUECKSCHLUSS)."""
    from .. import models
    from ..db import SessionLocal
    from .netzprivat import ort_ids
    from .sportarten import raus_filter
    db = SessionLocal()
    try:
        uids = ort_ids(db)
        sport_ok = raus_filter(db)
        if not uids:
            return set(), sport_ok
        sids = {sid for (sid,) in db.query(models.Session.id).filter(models.Session.user_id.in_(uids))}
        # 04.12.2026: gps=false (Upload oder Ersatzzeichnung) heisst „nichts von der Spur ins Netz" — die Zellen
        # kommen aus der Spur, also auch keine Heatmap. Testfahrer (hidden) fehlen schon in ort_ids (jugend.ohne_ja_ids).
        from .ersatzbild import FedSessionErsatzbild
        from .nennung import FedSessionNennung
        sids -= {sid for (sid,) in db.query(FedSessionNennung.session_id).filter(FedSessionNennung.gps.is_(False))}
        sids -= {sid for (sid,) in db.query(FedSessionErsatzbild.session_id).filter(FedSessionErsatzbild.gps.is_(False))}
        return sids, sport_ok
    finally:
        db.close()


LEER_MARKE = "netz_ort_aus"


def eigene_leeren(jetzt=None) -> None:
    """Knoten-Sperre „Ort" (01.12.2026, Review B3): eigene Datei durch eine leere, gueltig signierte ersetzen (nur, wenn
    sie es nicht schon ist). Partner holen sie wie jede neue Datei und zaehlen dann nichts mehr von uns."""
    from datetime import datetime, timezone
    f = eigen_datei()
    if f.is_file():
        try:
            with np.load(f) as d:
                if LEER_MARKE in d.files:
                    return
        except Exception:  # noqa: BLE001 — unlesbar: neu schreiben
            pass
    from ..heatmap import ZEITRAEUME, _aggregieren, _atomar
    jetzt = jetzt or datetime.now(timezone.utc)
    ausgabe, _ = _aggregieren({}, jetzt)
    ausgabe["stand"] = np.array([jetzt.timestamp()])
    ausgabe["sessions"] = np.array([0 for _ in ZEITRAEUME])
    ausgabe[LEER_MARKE] = np.array([1])
    _atomar(f, lambda fh: np.savez_compressed(fh, **ausgabe))
    _beleg_schreiben(f, jetzt)


def _merge(ausgabe: dict, schluessel: str, k2: np.ndarray, n2: np.ndarray) -> None:
    nk = schluessel[:-2] + "_n"
    k1, n1 = ausgabe.get(schluessel), ausgabe.get(nk)
    if k1 is None or not len(k1):
        ausgabe[schluessel], ausgabe[nk] = k2.astype(np.int64), n2.astype(np.int32)
        return
    k = np.concatenate([k1, k2])
    n = np.concatenate([n1.astype(np.int64), n2.astype(np.int64)])
    uk, inv = np.unique(k, return_inverse=True)
    ausgabe[schluessel], ausgabe[nk] = uk, np.bincount(inv, weights=n).astype(np.int32)


def partner_dazu(ausgabe: dict, bilanz: dict, db: Session | None = None) -> int:
    """Zellen aller aktiven Partner mit S1-Heatmap in `ausgabe` dazuzaehlen. Gibt die Zahl der Partner zurueck."""
    if not konfig.aktiv():
        return 0
    from ..db import SessionLocal
    from ..heatmap import ZEITRAEUME
    eigene_db = db is None
    db = db or SessionLocal()
    try:
        dateien = [partner_datei(p.id) for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False)]
        dateien += [netz_datei(p.instanz) for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=True)
                    if _relay_gueltig(netz_datei(p.instanz))]          # federationsweit (27.11.2026)
    finally:
        if eigene_db:
            db.close()
    n = 0
    for f in dateien:
        pid = f.stem
        if not f.is_file():
            continue
        try:
            with np.load(f) as d:
                daten = {k: d[k] for k in d.files}
        except Exception as exc:  # noqa: BLE001
            log.info("Federation: Heatmap von Partner %s unlesbar: %s", pid, exc)
            continue
        for k, v in daten.items():
            if k.endswith("_k") and k[:-2] + "_n" in daten:
                _merge(ausgabe, k, v, daten[k[:-2] + "_n"])
            elif k.startswith("n_"):
                ausgabe[k] = np.array([int(ausgabe.get(k, np.array([0]))[0]) + int(v[0])])
        if "sessions" in daten:
            for i, name in enumerate(ZEITRAEUME):
                if i < len(daten["sessions"]):
                    bilanz[name] = bilanz.get(name, 0) + int(daten["sessions"][i])
        n += 1
    return n


def _relay_gueltig(f) -> bool:
    """Weitergereichte Datei noch nicht ausgelaufen (Stand im Beleg)."""
    import json
    from datetime import datetime, timezone
    b = _beleg_lesen(f) if f.is_file() else None
    try:
        t = datetime.fromisoformat(str(json.loads(b["inhalt"]).get("stand")))
    except (KeyError, ValueError, TypeError):
        return False
    return (datetime.now(timezone.utc) - t).total_seconds() <= AUSLAUF_S


def mit_s1(db: Session) -> set[int]:
    """Partner, deren Stufe-1-Zellen vorliegen (deren S2-Spuren nicht doppelt zaehlen) — auch Relay-Herkuenfte."""
    return ({p.id for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False) if partner_datei(p.id).is_file()}
            | {p.id for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=True) if _relay_gueltig(netz_datei(p.instanz))})


def holen(db: Session) -> int:
    """Zellen der Partner holen (hoechstens alle HOLEN_S); bei neuen Daten die Heatmap hier neu rechnen."""
    neu = 0
    for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False):
        f = partner_datei(p.id)
        if f.is_file() and time.time() - f.stat().st_mtime < HOLEN_S:
            continue
        try:
            r = signatur.anfrage(p, "GET", "/fed/v1/heatmap", timeout=60)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code != 200 or not r.content:
            if f.is_file():
                f.touch()          # nicht jede Minute neu fragen
            continue
        try:
            np.load(io.BytesIO(r.content)).close()      # nur gueltige npz ablegen
        except Exception:  # noqa: BLE001
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(r.content)
        tmp.replace(f)
        _beleg_ablegen(db, p.instanz, f, r.headers.get("Fed-Heatmap-Beleg"), r.content)
        neu += 1
    try:
        # holen() laeuft bei jedem Sync-Takt (~20 s); das Verzeichnis der Partner hoechstens stuendlich fragen
        # (27.11.2026: vorher bei jedem Takt — unnoetige Last, Memory federation-last-grenzen). Marke als Datei, der
        # Sync laeuft als eigener Prozess je Takt.
        marke = _ordner() / "netz-verzeichnis.geholt"
        if not marke.exists() or time.time() - marke.stat().st_mtime >= RELAY_HOLEN_S:
            marke.parent.mkdir(parents=True, exist_ok=True)
            marke.touch()
            neu += _relay_holen(db)
    except Exception as exc:  # noqa: BLE001
        log.info("Federation: weitergereichte Heatmaps: %s", exc)
    if neu:
        from .. import heatmap
        heatmap.rechnen(db, log=lambda *_: None)
    return neu


def _beleg_ablegen(db: Session, herkunft: str, f, kopf: str | None, roh: bytes) -> None:
    """Beleg des direkten Partners neben seiner Datei ablegen (zum Weiterreichen), nur wenn er gilt."""
    import json
    try:
        b = json.loads(kopf) if kopf else None
    except ValueError:
        b = None
    if b is not None and beleg_pruefen(db, herkunft, b, roh):
        _beleg_datei(f).write_text(json.dumps(b))
    else:
        _beleg_datei(f).unlink(missing_ok=True)


def _relay_holen(db: Session) -> int:
    """Heatmaps nicht direkt verbundener Knoten bei den direkten Partnern holen (Verzeichnis, dann neuere Staende)."""
    import json
    from .relay2 import _relay_herkunft
    ich = konfig.instanz()
    direkt = {p.instanz for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False)}
    neu = 0
    for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False):
        try:
            r = signatur.anfrage(p, "GET", "/fed/v1/heatmaps", timeout=20)
            if r.status_code != 200:
                continue
            verz = (r.json() or {}).get("heatmaps") or {}
        except Exception:  # noqa: BLE001 — aeltere Fassung oder nicht erreichbar
            continue
        for herkunft, stand in list(verz.items())[:200]:
            herkunft = str(herkunft).lower()
            if herkunft in (ich, p.instanz) or herkunft in direkt:
                continue
            f = netz_datei(herkunft)
            alt = _beleg_lesen(f) if f.is_file() else None
            try:
                alt_stand = json.loads(alt["inhalt"]).get("stand") if alt else None
            except (KeyError, ValueError, TypeError):
                alt_stand = None
            if alt_stand and str(stand) <= str(alt_stand):
                continue
            try:
                rr = signatur.anfrage(p, "GET", f"/fed/v1/heatmap?herkunft={herkunft}", timeout=60)
            except Exception:  # noqa: BLE001
                continue
            if rr.status_code != 200 or not rr.content:
                continue
            try:
                b = json.loads(rr.headers.get("Fed-Heatmap-Beleg") or "null")
                np.load(io.BytesIO(rr.content)).close()
            except Exception:  # noqa: BLE001
                continue
            if not beleg_pruefen(db, herkunft, b, rr.content):
                log.info("Federation: Heatmap von %s ueber %s ohne gueltigen Beleg verworfen", herkunft, p.instanz)
                continue
            if _relay_herkunft(db, herkunft) is None:
                continue                   # Schluessel nicht zu bekommen bzw. gesperrt
            db.commit()
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.write_bytes(rr.content)
            tmp.replace(f)
            _beleg_datei(f).write_text(json.dumps(b))
            neu += 1
    return neu
