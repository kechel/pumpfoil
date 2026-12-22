"""Netzweit eindeutige Anzeigenamen.

Jan, 11.11.2026: „spots und eindeutige namen, aber es kann trotzdem zu kollisionen kommen … wenn es schon namen gibt,
die bleiben dann erstmal und man koennte dem nutzer dann im profil eine kleine warnung anzeigen (also beiden in dem
fall) … und halt so ein kreisel 'checking availability' beim aendern und im onboarding assistenten".

Quelle: die Anzeigenamen (Hash) der Konten der Partner MIT Ja (Stufe 1, art `name`, Tabelle fed_fremd_name; seit 21.11.2026
nur Fahrer mit Ja, nie unter 16 — stufe1.namen_stand, Review B8 01.12.2026). Neue Namen und
Umbenennungen werden gegen lokal + Partner geprueft (Haken in api/auth.py). Schon bestehende Doppelte bleiben; beide
Seiten bekommen im Profil einen Hinweis (konflikt). Ein Partner, der gerade nicht erreichbar ist, wird nicht live
gefragt — geprueft wird gegen den zuletzt abgeglichenen Stand.
"""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from . import konfig
from .modelle import FedFremdName, FedFremdNutzer, FedPartner


SALZ = "pumpfoil-namen-v1"     # fest im Protokoll (AUFTRAG-5 E1); ein Hash, kein Geheimnis — er verbirgt nur den Klartext


def name_hash(name: str) -> str:
    """Hash eines Anzeigenamens fuer die netzweite Eindeutigkeit (Jan 14.11.2026, Entscheidung 1: „Namensliste aller
    Konten nur gehasht"): NFC, Raender weg, casefold, mit SALZ, SHA-256 hex. Kurze Namen bleiben erratbar — es geht darum,
    die Liste nicht im Klartext zu verteilen."""
    import hashlib
    import unicodedata
    n = unicodedata.normalize("NFC", (name or "").strip()).casefold()
    return hashlib.sha256(f"{SALZ}:{n}".encode()).hexdigest()


def bei_partnern(db: Session, name: str) -> bool:
    if not konfig.events_netz_an() or not (name or "").strip():      # Netz ruht: nur die Namen hier zaehlen
        return False
    # Neu: Hash (`name_klein` = Hash); Altbestand bzw. aeltere Partner: Klartext klein
    return db.query(FedFremdName.id).join(FedPartner, FedPartner.id == FedFremdName.partner_id).filter(
        FedPartner.aktiv.is_(True), FedFremdName.name_klein.in_((name.strip().lower(), name_hash(name)))).first() is not None


def frei(db: Session, name: str, ich: models.User | None) -> bool:
    """Lokal (ohne mich selbst und ohne Gast-Konten — die tragen die Namen der Partner) und bei allen Partnern frei?"""
    n = (name or "").strip()
    if not n:
        return False
    gaeste = db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))
    q = db.query(models.User.id).filter(func.lower(models.User.display_name) == n.lower(), models.User.id.notin_(gaeste))
    if ich is not None:
        q = q.filter(models.User.id != ich.id)
    return q.first() is None and not bei_partnern(db, n)


def konflikt(db: Session, user: models.User) -> bool:
    """Gibt es meinen Namen schon bei einem Partner? (Altbestand oder gleichzeitig vergeben — beide sehen den Hinweis.)"""
    from .anmeldung import ist_gast
    if ist_gast(db, user):
        return False                    # Gast-Konto traegt den Namen seiner Heimat — das ist er selbst
    return bei_partnern(db, user.display_name or "")
