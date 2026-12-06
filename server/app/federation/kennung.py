"""Netz-Kennung einer Session (22.11.2026 — Security-Review 2, R2-F3; Protokoll 6).

Die `session_uuid` verraet zu viel: bei Garmin ist sie die Unix-Startsekunde, bei anderen Apps steckt ein Zeitstempel
oder ein Geraete-Praefix darin. Mit „Uhrzeit verbergen" haette das Netz die Startzeit trotzdem gehabt. Jan 22.11.2026:
„unser gesamtes netz ist nur privat intern zum testen, du kannst ersetzen was du willst, machen wir lieber gleich richtig".

Deshalb verlaesst die echte Kennung den Knoten nur noch dort, wo ohnehin die Rohdaten mitreisen (Stufe 4 Spiegel,
Stufe 3 Ende-zu-Ende verschluesselt, Uhren-Ausweichen/Weiterleitung — dort kommen Zeitstempel und Kennung vom Geraet
selbst) und unter Zwillingen desselben Betreibers. Ueberall sonst (Stufe 1, Stufe 2, Relay, Event-Daten, Links in
Event-Ergebnissen, Foiler-Seite, Block-Namen der Sicherungen/Spiegel) steht die Netz-Kennung:

    "k" + base32( AES-256( Knotengeheimnis, b"pfk1" + 4 Nullbytes + Session-ID als 8 Byte ) )   (26 Zeichen, a-z2-7)
        + 6 Zeichen base32(sha256(Instanzname))   (Protokoll 8: an die Heimat gebunden, R2-F28)

Ein Block, eine Permutation: je Heimat stabil, ohne Tabelle umkehrbar (Partner handelt an „k…", wir finden die Session),
verraet ohne Geheimnis nichts (auch nicht die Reihenfolge). Das Geheimnis liegt in DATA_DIR/fed-kennung.key (32 Byte,
beim ersten Gebrauch erzeugt) — getrennt vom Instanz-Schluessel, damit ein Schluesselwechsel nicht alle Kennungen aendert.
Eine Session, die auf diesem Knoten neu angelegt wird (Wiederherstellen, Umzug), bekommt eine neue ID und damit eine neue
Kennung — die alte geht per Loeschmarke, die neue kommt neu (wie bei jedem Umzug).
"""
from __future__ import annotations

import base64
import os
import struct
import threading

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_MARKE = b"pfk1\x00\x00\x00\x00"
_sperre = threading.Lock()
_KEY: dict[str, bytes] = {}


def _datei():
    from ..config import get_settings
    return get_settings().data_dir / "fed-kennung.key"


def _schluessel() -> bytes:
    f = _datei()
    k = _KEY.get(str(f))
    if k:
        return k
    with _sperre:
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as h:
                h.write(os.urandom(32))
            try:
                os.link(tmp, f)           # nie ein vorhandenes Geheimnis ueberschreiben (zwei Prozesse gleichzeitig)
            except FileExistsError:
                pass
            os.unlink(tmp)
        k = f.read_bytes()[:32]
        if len(k) != 32:
            raise RuntimeError(f"{f} ist kaputt (erwartet 32 Byte)")
        _KEY[str(f)] = k
        return k


def _heimat_teil(instanz: str) -> str:
    """6 Zeichen aus dem Instanznamen (Protokoll 8, R2-F28): die Kennung ist an ihre Heimat gebunden — ein anderer
    Knoten kann eine fremde Kennung nicht „zuerst" fuer sich anmelden (der Empfaenger prueft den Teil)."""
    import hashlib
    return base64.b32encode(hashlib.sha256(instanz.lower().encode()).digest()).decode()[:6].lower()


def netz(session_id: int) -> str:
    from . import konfig
    c = Cipher(algorithms.AES(_schluessel()), modes.ECB()).encryptor()
    roh = c.update(_MARKE + struct.pack(">Q", int(session_id))) + c.finalize()
    return "k" + base64.b32encode(roh).decode().rstrip("=").lower() + _heimat_teil(konfig.instanz())


def gehoert(k: str | None, instanz: str) -> bool:
    """Passt die Netz-Kennung `k` zur Heimat `instanz`?"""
    return isinstance(k, str) and len(k) == 33 and k.startswith("k") and k[27:] == _heimat_teil(instanz)



def lokal_id(k: str | None) -> int | None:
    """Session-ID zu einer EIGENEN Netz-Kennung, sonst None (fremde Kennung, alte uuid, Unsinn)."""
    from . import konfig
    if not gehoert(k, konfig.instanz()):
        return None
    k = k[:27]
    try:
        roh = base64.b32decode(k[1:].upper() + "======")
    except (ValueError, TypeError):
        return None
    if len(roh) != 16:
        return None
    d = Cipher(algorithms.AES(_schluessel()), modes.ECB()).decryptor()
    klar = d.update(roh) + d.finalize()
    if klar[:8] != _MARKE:
        return None
    return struct.unpack(">Q", klar[8:])[0]


def lokal_session(db, k: str | None):
    from .. import models
    sid = lokal_id(k)
    return db.get(models.Session, sid) if sid is not None else None


# ------------------------------------------------------------------------------------------------ Protokoll 9 (04.12.2026)
# Netz-Kennung eines FAHRERS (Jan 04.12.2026: „interne Konto-Nummer vor dem Livegang im ganzen Protokoll durch eine
# Netz-Kennung ersetzen"). Wie bei Sessions: "f" + base32(AES(Geheimnis, b"pff1" + 4 Nullbytes + Nutzer-ID)) + Heimat-Teil,
# 33 Zeichen. Gleiches Geheimnis, andere Marke — eine Session- und eine Fahrer-Kennung sind nie verwechselbar. Die echte ID
# bleibt nur dort, wo auch die Session-uuid bleibt (Stufe 3/4, Ausweichen/Weiterleitung, Zwillinge/Hot Swap).
_MARKE_F = b"pff1\x00\x00\x00\x00"


def fahrer(user_id: int | str) -> str:
    from . import konfig
    c = Cipher(algorithms.AES(_schluessel()), modes.ECB()).encryptor()
    roh = c.update(_MARKE_F + struct.pack(">Q", int(user_id))) + c.finalize()
    return "f" + base64.b32encode(roh).decode().rstrip("=").lower() + _heimat_teil(konfig.instanz())


def fahrer_gehoert(k: str | None, instanz: str) -> bool:
    return isinstance(k, str) and len(k) == 33 and k.startswith("f") and k[27:] == _heimat_teil(instanz)


def fahrer_lokal_id(k) -> int | None:
    """Nutzer-ID zu einer EIGENEN Fahrer-Kennung (int = schon eine lokale ID, nur intern). Sonst None (fremde Kennung,
    Unsinn — seit 06.12.2026 auch eine reine Ziffernfolge: der Uebergang fuer Partner vor Protokoll 9 ist entfallen)."""
    from . import konfig
    if isinstance(k, int):
        return k
    if not isinstance(k, str):
        return None
    if not fahrer_gehoert(k, konfig.instanz()):
        return None
    try:
        roh = base64.b32decode(k[1:27].upper() + "======")
    except (ValueError, TypeError):
        return None
    if len(roh) != 16:
        return None
    d = Cipher(algorithms.AES(_schluessel()), modes.ECB()).decryptor()
    klar = d.update(roh) + d.finalize()
    if klar[:8] != _MARKE_F:
        return None
    return struct.unpack(">Q", klar[8:])[0]
