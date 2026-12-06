"""Versiegeln an einen einzigen Empfaenger (Jan 20.11.2026).

Event-Daten (event_daten.py) reisen ueber Stufe-2-Verbindungen zum Gastgeber eines federationsweiten Events; die Knoten
dazwischen reichen sie nur weiter und koennen sie nicht lesen (sonst laege z. B. der genaue Spot eines Fahrers, der ihn
im Netz verbirgt, bei jedem Weiterreicher). Verfahren `x25519-hkdf-sha256-aesgcm-1`: Wegwerf-Schluessel je Paket,
X25519 mit dem oeffentlichen Schluessel des Empfaengers, HKDF-SHA256 -> 256-Bit-Schluessel, AES-GCM (Nonce 12 Byte).
Der oeffentliche Schluessel des Gastgebers steht in seinem SIGNIERTEN Event-Paket (fedweit.inhalt) — die Heimat holt ihn
nie von einem Weiterreicher.

Der private Schluessel liegt neben dem Signier-Schluessel (`<FED_SCHLUESSEL>.x25519`) und entsteht beim ersten Gebrauch.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import konfig

ALG = "x25519-hkdf-sha256-aesgcm-1"
_INFO = b"pumpfoil-federation versiegeln v1"


def _pfad() -> Path:
    """Neben dem Signier-Schluessel, wenn er dort liegt bzw. angelegt werden kann; sonst im Datenordner. 27.11.2026: auf
    den Knoten ist /srv/pumpfoil fuer den Dienst schreibgeschuetzt (ProtectSystem=strict) — das erste federationsweite
    Event scheiterte mit „Read-only file system", die Einstellungsseite lieferte 500."""
    neben = Path(str(konfig.schluessel_pfad()) + ".x25519")
    if neben.exists() or os.access(neben.parent, os.W_OK):
        return neben
    from ..config import get_settings
    return get_settings().data_dir / "fed-schluessel.x25519"


def _privat() -> X25519PrivateKey:
    p = _pfad()
    if not p.exists():
        k = X25519PrivateKey.generate()
        roh = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(roh)
    return X25519PrivateKey.from_private_bytes(p.read_bytes())


def oeffentlich_b64() -> str:
    roh = _privat().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(roh).decode()


def _schluessel(geteilt: bytes, eph_pub: bytes, empf_pub: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=eph_pub + empf_pub, info=_INFO).derive(geteilt)


def versiegeln(empf_b64: str, klartext: bytes) -> dict:
    empf = base64.b64decode(empf_b64)
    eph = X25519PrivateKey.generate()
    eph_pub = eph.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    k = _schluessel(eph.exchange(X25519PublicKey.from_public_bytes(empf)), eph_pub, empf)
    nonce = os.urandom(12)
    ct = AESGCM(k).encrypt(nonce, klartext, None)
    return {"alg": ALG, "eph": base64.b64encode(eph_pub).decode(), "nonce": base64.b64encode(nonce).decode(),
            "ct": base64.b64encode(ct).decode()}


def oeffnen(siegel: dict) -> bytes | None:
    """Klartext oder None (nicht fuer uns, kaputt, falsches Verfahren)."""
    try:
        if not isinstance(siegel, dict) or siegel.get("alg") != ALG:
            return None
        priv = _privat()
        eigen = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        eph_pub = base64.b64decode(siegel["eph"])
        k = _schluessel(priv.exchange(X25519PublicKey.from_public_bytes(eph_pub)), eph_pub, eigen)
        return AESGCM(k).decrypt(base64.b64decode(siegel["nonce"]), base64.b64decode(siegel["ct"]), None)
    except Exception:  # noqa: BLE001
        return None
