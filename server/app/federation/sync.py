"""Ein Abgleich-Lauf, Stufe fuer Stufe in fester Reihenfolge.

Jan, 11.11.2026: „getrennt je level damit wir das sauber auch im code auseinanderhalten koennen die dann aufeinander
aufbauen, also sync level 1 zuerst, dann 2, etc. auch in der zeitlichen reihenfolge … am liebsten idempotent".

  Schritt         Modul             Richtung       idempotent durch
  1  stufe1       stufe1.ausgeben   eigenes Log    Hash je Nutzer/Session (fed_ausgabe)
  2  stufe2       stufe2.ausgeben   eigenes Log    Hash je (Partner, Session); immer NACH Stufe 1 (seq-Reihenfolge)
  3  holen        abgleich          Partner -> uns Cursor je Partner; Einspielen = Upsert, je Art an stufe1/stufe2
  4  (stufe3)     entfallen 06.12.2026 (Backup ausgebaut, Review H1 — Stufe 3 keine Fahrer-Wahl mehr)
  5  stufe4+5     stufe4.spiegeln   uns -> Partner Hash je Block (fed_spiegel_aus); Ziele aus Stufe 4 + stufe5.ziele
  danach (unabhaengig von Stufen): DMs weiterleiten, Uhren-Ausweichen abliefern, Partner anstossen.
  zuletzt  nachrechnen  nachrechnen.schritt  eigene DB       fed_auswertung_je_session (02.12.2026): eigene Sessions,
                                                             die noch nicht mit dem aktuellen Auswertungsstand gerechnet
                                                             sind, portionsweise mit nice neu rechnen (nach dem Livegang
                                                             erst ab gilt_ab der Fassung, nie in laufenden Events,
                                                             FED_AUTO_NACHRECHNEN=0 schaltet ab). ZULETZT, weil es den
                                                             Takt-Prozess mit nice herabstuft.
  Events und Zaehler holt Schritt 3 je Partner mit (globale Events, Team-Events, live/foiler).

Jeder Schritt laeuft fuer sich: ein Fehler (z. B. ein Partner nicht erreichbar) haelt die folgenden nicht auf, und der
naechste Lauf (Timer alle 20 s) holt nach. Ein Schritt mit unveraendertem Stand tut nichts.
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from . import konfig

log = logging.getLogger(__name__)


def _serverliste(db: Session) -> int:
    """Alle 10 min bei den Partnern nach einer neueren Liste fragen; Sperren bei jedem Lauf anwenden. Der Zeitpunkt
    steht in einer Datei: der Sync laeuft als eigener Prozess je Takt (20 s), ein Modul-Zaehler vergaesse ihn (Lauf 3)."""
    import time as _t
    from ..config import get_settings
    from . import serverliste
    marke = get_settings().data_dir / "fed-serverliste.geholt"
    n = 0
    try:
        alt = marke.stat().st_mtime
    except OSError:
        alt = 0.0
    if _t.time() - alt >= 600:
        marke.touch()
        n = serverliste.holen(db)
    serverliste.anwenden(db)
    return n


def _hotswap_original(db: Session) -> dict:
    from . import hotswap
    return {} if hotswap.TIMER.exists() else hotswap.original_lauf(db)       # eigener Takt foil-hotswap (22.12.2026)


def _hotswap_ersatz(db: Session) -> dict:
    from . import hotswap
    return {} if hotswap.TIMER.exists() else hotswap.ersatz_lauf(db)


def lauf(db: Session, nachrechnen: bool = True) -> dict:
    """Ein Takt. `nachrechnen=False` fuer den Aufruf aus dem Web-Prozess (Admin „Abgleich jetzt"): dort nie neu rechnen
    und nie den Worker mit nice herabstufen — das tut nur der eigene Takt-Prozess (fed.py abgleich, Timer 20 s)."""
    if not konfig.aktiv():
        return {}
    from . import abgleich, ausgabe, ausweich, avatare, chat, heatmap_netz, medien, freunde_netz, stufe4
    ergebnis: dict = {}
    schritte = (
        ("auto_events", lambda: _auto_events(db)),            # Stufe 2 netzweit: automatisch bei Events (01.12.2026)
        ("stufe1+2", lambda: ausgabe.aktualisieren(db)),      # 1 + 2 (eine Sperre, Stufe 1 vor Stufe 2)
        ("holen", lambda: abgleich.alle_abgleichen(db)),      # 3
        ("stufe4+5", lambda: stufe4.spiegeln(db)),            # 5
        ("dms", lambda: chat.weiterleiten(db)),
        ("freunde", lambda: freunde_netz.weiterleiten(db)),   # Freundschaften + Live-Spot (mit Zustimmung)
        ("rest_nachrichten", lambda: _rest_nachrichten(db)),  # DMs/Kommentare an REST-Fahrer -> Anbieter (02.12.2026)
        ("avatare", lambda: avatare.nachziehen(db)),         # Altbestand: Profilbilder lokal (Stufe 1)
        ("garmin_eigene", lambda: _garmin_eigene(db)),      # eigene Aufnahme in Garmin-Connect-Sessions nachrechnen (09.12.2026)
        ("formbilder", lambda: _formbilder(db)),             # Bild der Fahrtform je Session, Ebenen (Stufe 1, 03.12.2026)
        ("fotos_weg", lambda: medien.aufraeumen(db)),        # Partner-Fotos (Stufe 2) ohne Bezug loeschen
        ("bilder_weg", lambda: avatare.aufraeumen(db)),      # Profil-/Event-Bilder ohne Bezug (> 1 Tag) loeschen
        ("heatmap", lambda: heatmap_netz.holen(db)),         # Heatmap-Zellen der Partner (Stufe 1, alle 6 h)
        ("ausweich", lambda: ausweich.abliefern(db)),
        ("weiterleitung", lambda: _weiterleitung(db)),       # Verteiler: Aufnahmen von Gaesten an ihre Heimat
        ("serverliste", lambda: _serverliste(db)),         # Baustein 7: neuere signierte Liste bei Partnern (alle 30 min)
        ("hotswap_original", lambda: _hotswap_original(db)),  # Stufe 5: WAL-Archiv/Grundkopie fuer den Ersatz
        ("hotswap_ersatz", lambda: _hotswap_ersatz(db)),      # Stufe 5: als Ersatz Grundkopie/WAL/Dateien holen
    )
    if nachrechnen:                                           # ZULETZT (nice): eigene Sessions mit neuem Stand nachrechnen
        schritte += (("nachrechnen", lambda: _nachrechnen(db)),)
    for name, schritt in schritte:
        try:
            ergebnis[name] = schritt()
        except Exception:  # noqa: BLE001
            db.rollback()
            log.exception("Federation: Schritt %s fehlgeschlagen", name)
            ergebnis[name] = "FEHLER"
    if ergebnis.get("stufe1+2") not in (0, None, "FEHLER"):
        abgleich.anstossen(db)
    from . import durchsatz                       # Mesh-Durchsatz dieses Takts (eigener Prozess) wegschreiben
    durchsatz.schreiben()
    from . import ereignisse                      # REST-Webhooks anstossen (Rueckrufe aus diesem Takt, 19.11.2026)
    ereignisse.zustellen()
    return ergebnis


def _garmin_eigene(db):
    from .. import garmin_teilbar
    return garmin_teilbar.faellige_nachziehen(db)


def _formbilder(db):
    from . import formbild
    n = formbild.nachziehen(db)
    formbild.aufraeumen(db)
    return n


def _nachrechnen(db):
    from . import nachrechnen
    return nachrechnen.schritt(db)


def _auto_events(db):
    from . import fedweit
    return fedweit.auto_teilnahmen(db)


def _rest_nachrichten(db):
    from . import rest_nachrichten
    return rest_nachrichten.melden(db)


def _weiterleitung(db):
    from . import weiterleitung
    return weiterleitung.abliefern(db)
