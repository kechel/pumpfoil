"""Altersgrenze (AUFTRAG-5 E5 — Jan 14.11.2026: „unter 16 verlaesst GAR NICHTS den Knoten").

Woher das Alter kommt: wie beim Social-Age-Gate (`users.social_allowed`, `users.age_bracket` aus der iOS-Altersabfrage:
under13 | 13-15 | 16-17 | 18+ | undisclosed). Unter 16 = `under13` oder `13-15` oder `social_allowed` False.
Ohne Angabe gilt es nicht (wie heute) — eine Pflichtangabe waere eine eigene Entscheidung.

Ausnahme (Annahme, Frage an Jan im Auftrag): Stufe 5, der Zwilling DESSELBEN Betreibers — er ist das Backup dieses
Knotens; ohne ihn haette ein Jugendlicher nach einem Ausfall kein Konto mehr.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import models

JUNG = ("under13", "13-15")
HINWEIS = "unter 16: nichts verlaesst diesen Server"


def ist_jung(u) -> bool:
    return u is not None and (getattr(u, "social_allowed", True) is False or (getattr(u, "age_bracket", None) or "") in JUNG)


def jung_ids(db: Session) -> set[int]:
    U = models.User
    return {uid for (uid,) in db.query(U.id).filter(or_(U.social_allowed.is_(False), U.age_bracket.in_(JUNG)))}


def sperre(u) -> None:
    """Fuer Endpunkte, die etwas nach draussen freigeben (netzweit, Stufe >= 2, Events, Live, Gast-Anmeldung, DMs)."""
    if ist_jung(u):
        raise HTTPException(403, HINWEIS)


# ------------------------------------------------------------------ Interaktionen ueber Servergrenzen (01.12.2026)
# Jan 01.12.2026 (Review A13, erweitert): „ohne Einwilligung kann man fremde Sessions von anderen Nodes aus der Fed einfach
# nicht bewerten/kommentieren oder fremde Nutzer anchatten". Jede serverübergreifende Interaktion eines lokalen Fahrers
# (Likes, Kommentare, Bewertungen/Meldungen, Spot-Notiz-Likes, Direktnachrichten, Freundschaften, Live-Spot) braucht sein
# „Ja" (fed_global True = Stufe >= 1) und nie unter 16. Ebenso nimmt er von dort nur etwas an, wenn er eingewilligt hat.
INTERAKTION_HINWEIS = ("Ohne Einwilligung keine Interaktion mit Fahrern anderer Server — "
                       "Einstellungen › Federation › Zustimmung")


TEST_HINWEIS = "Testkonto: keine Interaktion mit Fahrern anderer Server"


def interaktion_erlaubt(u) -> bool:
    # Security-Review 06.12.2026 (Jan 05.12.2026: „Test-User und User, die nicht zugestimmt haben, sollen einfach gar nicht
    # verteilt werden"): Testkonten (users.hidden) wie ohne Ja — vorher gingen von einem Testkonto mit Ja Kennung, Name,
    # Land und Bild per Gast-Anmeldung (anmeldung.bestaetigen) und Spot-Notiz-Like/-Meldung (sozial.notiz_weiterleiten)
    # an den Partner, obwohl ohne_ja_ids Testkonten sonst ueberall ausnimmt.
    return u is not None and not ist_jung(u) and hat_ja(u) and not getattr(u, "hidden", False)


def interaktion_sperre(u) -> None:
    """403 mit klarer Meldung, wenn dieser lokale Fahrer nicht ueber Servergrenzen interagieren darf."""
    sperre(u)
    if not hat_ja(u):
        raise HTTPException(403, INTERAKTION_HINWEIS)
    if getattr(u, "hidden", False):
        raise HTTPException(403, TEST_HINWEIS)          # Security-Review 06.12.2026, s. interaktion_erlaubt


# ------------------------------------------------------------------ Ein Haken fuer alles (21.11.2026)
# Bis 21.11.2026 gab es den „Widerspruch gegen den Grundaustausch" (AUFTRAG-5 E1, Mittelweg vom 14.11.). Er ist im
# fehlenden Ja aufgegangen und ausgebaut (Jan: „noch ist nichts davon live" — keine Altfaelle mitzunehmen).
def hat_ja(u) -> bool:
    """„Ja, ich nehme an den weltweiten Ranglisten teil" (settings.fed_global is True), s. ohne_ja_ids."""
    from .relay2 import zustimmung
    return zustimmung(u) is True


def ohne_ja_ids(db: Session) -> set[int]:
    """Konten OHNE „Ja, ich nehme an den weltweiten Ranglisten teil" (settings.fed_global is True fehlt).

    Jan 21.11.2026: „der erste haken sollte beides implizieren, also beides an oder beides aus, 'nur direkte partner'
    wollen wir garnicht anbieten" — „ja default ist aus, das ist dann auch genau die ansicht die wir beim login in dem
    consent-dialog anzeigen". Loest den Mittelweg vom 14.11. (Grundaustausch an direkte Partner ohne Wahl, Widerspruch)
    ab: ohne Ja geht nichts mehr an andere Server — kein Grundaustausch, keine Details, keine Events, kein Live."""
    from .relay2 import zustimmung
    U = models.User
    ja = {u.id for u in db.query(U.id, U.settings_json).filter(U.settings_json.ilike("%fed_global%")) if zustimmung(u) is True}
    # 04.12.2026 (Rueckmeldung Plattform-Partner): Test-Konten (users.hidden, REST `test: true`) zaehlen wie ohne Ja —
    # vorher gingen Namens-Hash (namen_stand) und Konto-Kennung (konten_stand) trotz test:true ins Netz, nur Sessions nicht.
    ja -= {uid for (uid,) in db.query(U.id).filter(U.hidden.is_(True))}
    return {uid for (uid,) in db.query(U.id)} - ja


def raus_ids(db: Session, *, ohne_ja: bool = True) -> set[int]:
    """Wer im Grundaustausch und den Stufen 2–4 fehlt: unter 16 und (seit 21.11.2026) alle ohne Ja.
    `ohne_ja=False` nur fuer ausdruecklich je Partner gewaehlte Dinge ohne Ranglisten-Bezug (Spiegel Stufe 4)."""
    return jung_ids(db) | (ohne_ja_ids(db) if ohne_ja else set())
