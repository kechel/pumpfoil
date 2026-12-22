"""Instanz-Konfiguration fuer die Federation (aus der .env).

  FED_INSTANZ        Name der Instanz = ihr Hostname, z. B. node1.pumpfoil.org. Leer -> Federation aus.
  FED_SCHLUESSEL     Pfad zum privaten Ed25519-Schluessel (PEM). Fehlt die Datei, legt
                     `scripts/federation/fed.py schluessel` sie an (nie automatisch beim Start:
                     ein neuer Schluessel heisst, alle Partner muessen ihn neu eintragen).
  FED_ANSTOSS        1 (Standard) = nach neuen Aenderungen die Partner sofort anstossen.
  FED_IMPRESSUM_EINGEBAUT  1 = eingebautes pumpfoil.org-Impressum statt Instanz-Auftritt (nur pumpfoil.org + Ersatz).
  FED_ABFRAGE        0 (Standard) = KEIN erzwungener Zustimmungsdialog beim Login; Fahrer stimmen selbst unter
                     Einstellungen › Federation zu (bzw. beim Event-Beitritt). 1 = Dialog beim Login fuer alle, die noch
                     nicht entschieden haben (Livegang-Plan, Jan 02.12.2026: „bei umstellung noch ohne den erzwungenen
                     consent-dialog bei login"). Das Performance-Board haengt NICHT daran: es ist immer nur mit Ja sichtbar
                     (FedPerformanceTor; Jan 02.12. und 06.12.2026: „performance-board wird ohne ja gesperrt").
  FED_PERFORMANCE_TOR  1 (Standard) = Performance-Board nur mit Ja zu den netzweiten Ranglisten (FedPerformanceTor),
                     0 = Board fuer alle ohne Zustimmung (Jan 19.12.2026: „serverseitig steuern … ob das performance board
                     jetzt einen consent verlangt oder nicht"). Wirkt in Web und Apps ab Android 1.1.55 / iOS 1.1.72;
                     aeltere Apps kennen das Feld nicht und zeigen weiter das Tor. Settings › Federation bleibt so oder so.
  FED_EVENTS_NETZ    1 (Standard) = globale Events koennen federationsweit sein (Vorgabe fuer neue), mit Mitmachen je Event.
                     0 = Events wie vor der Federation (Jan 22.12.2026: „nur die normalen node globalen events … auch
                     keine zustimmungen"): jedes globale Event gilt nur hier und fuer alle, Garmin-Connect-Fahrten zaehlen,
                     jeder Admin verwaltet sie, keine Events von Partnern, keine Netz-Fragen an Teams. Seit 22.12.2026
                     zugleich „das Netz ruht": keine neuen Zustimmungen (Widerruf geht immer), Partner bestimmen weder
                     Anzeigenamen noch „vorlaeufig" im Performance-Board, keine Netz-Vermerke im Web.
  FED_TESTNETZ       1 = dieser Knoten gehoert zu einem TESTNETZ (06.12.2026): die drei oeffentlichen Wurzelschluessel der
                     signierten Serverliste kommen aus FED_WURZELN (durch Komma getrennt) statt aus dem Code (WURZELN),
                     auch nach dem Livegang; dazu die Testnetz-Lockerungen (Fassungen ohne 7-Tage-Vorlauf). Im echten Netz
                     NIE setzen — dort gelten nur die Wurzeln aus dem Code (serverliste.py).

Die Basis-URL kommt aus BASE_URL (config.py), wie fuer alle absoluten Adressen.
"""
from __future__ import annotations

import base64
import os
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..config import get_settings


def instanz() -> str:
    return (os.environ.get("FED_INSTANZ") or "").strip().lower()


def aktiv() -> bool:
    return bool(instanz())


def basis_url() -> str:
    return get_settings().base_url


def kopflos() -> bool:
    """Kopfloser Knoten (Jan 19.11.2026: „Registrierung aus und damit auch die oeffentliche Webseite und alles, also
    eigentlich nur das Backend … nur die API erreichbar"): keine Webseite, keine Registrierung/Anmeldung, nur
    Federation-Protokoll, REST-Schnittstelle, Health und Medien. Betreiber-Einstellung in .env: FED_HEADLESS=1."""
    return os.environ.get("FED_HEADLESS", "0") == "1"


def testnetz() -> bool:
    """Knoten eines Testnetzes (FED_TESTNETZ=1)? Wurzeln aus FED_WURZELN statt WURZELN, Lockerungen — s. Kopf."""
    return os.environ.get("FED_TESTNETZ", "0").strip() == "1"


def performance_tor_an() -> bool:
    """Performance-Board nur mit Zustimmung (FED_PERFORMANCE_TOR, Standard 1)? Siehe Kopf."""
    return os.environ.get("FED_PERFORMANCE_TOR", "1").strip() != "0"


def events_netz_an() -> bool:
    """Federationsweite Events moeglich (FED_EVENTS_NETZ, Standard 1)? Siehe Kopf."""
    return aktiv() and os.environ.get("FED_EVENTS_NETZ", "1").strip() != "0"


def abfrage_an() -> bool:
    """Zustimmung beim Login erzwingen (FED_ABFRAGE=1)? Vorgabe aus — siehe Kopf."""
    return os.environ.get("FED_ABFRAGE", "0").strip() == "1"


def impressum_eingebaut() -> bool:
    """Eingebautes Impressum/Datenschutz (pages/Impressum.tsx, 22 Sprachen) statt dem des Instanz-Auftritts?
    Ohne Federation immer (der Merge ins oeffentliche Repo darf pumpfoil.org nicht das Impressum nehmen — /api/inst/auftritt
    antwortet auch dort). Mit Federation nur fuer pumpfoil.org selbst und seinen Hot-Swap-Ersatz: FED_IMPRESSUM_EINGEBAUT=1.
    Fremde Knoten nie (sonst stuende SmartKomm in ihrem Impressum)."""
    return not aktiv() or os.environ.get("FED_IMPRESSUM_EINGEBAUT", "0").strip() == "1"


def anstoss_an() -> bool:
    return os.environ.get("FED_ANSTOSS", "1") != "0"


def schluessel_pfad() -> Path:
    return Path(os.environ.get("FED_SCHLUESSEL", "./fed-schluessel.pem")).resolve()


def schluessel_erzeugen(pfad: Path | None = None) -> Path:
    """Neues Schluesselpaar anlegen. Bricht ab, wenn schon eins da ist (nie stumm ueberschreiben)."""
    p = pfad or schluessel_pfad()
    if p.exists():
        raise FileExistsError(f"{p} existiert schon — nicht ueberschrieben")
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption())
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    privat.cache_clear()
    return p


@lru_cache
def privat() -> Ed25519PrivateKey:
    p = schluessel_pfad()
    if not p.exists():
        raise RuntimeError(f"Federation-Schluessel fehlt: {p} (scripts/federation/fed.py schluessel)")
    k = serialization.load_pem_private_key(p.read_bytes(), password=None)
    if not isinstance(k, Ed25519PrivateKey):
        raise RuntimeError(f"{p} ist kein Ed25519-Schluessel")
    return k


def oeffentlich_b64() -> str:
    """Oeffentlicher Schluessel als Base64 (32 Byte roh) — so steht er beim Partner."""
    roh = privat().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(roh).decode()


def lade_oeffentlich(b64: str) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(b64))
