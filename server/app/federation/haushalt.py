"""Aufraeumen ohne eigenen Anlass (AUFTRAG-3 L5/L7/L8, 14.11.2026) — im Abgleich-Takt, billig.

  * Ausweich-Uploads (Befund 16): was eine fremde Uhr hier zwischengelagert hat und nach AUSWEICH_TAGE nicht an ihre
    Heimat abgeliefert ist, wird geloescht (Dateien + Zeile). Frage an Jan, Vorgabe 30 Tage (AUFTRAG-3).
  * `fed_gast_bei` (Befund 14b): der Vermerk „unser Nutzer war bei Partner X als Gast" erlaubt X, Kopien seiner dort
    geschriebenen Nachrichten zu schicken. Wird bei jeder Gast-Anmeldung erneuert; nach GAST_BEI_TAGE ohne Anmeldung weg.
    (Kontoloeschung loescht ihn schon per Fremdschluessel ON DELETE CASCADE.)
  * Verbrauchte Anmelde-Bestaetigungen (`fed_anmelde_nonce`, Sweep „nicht geprueft"): gelten 2 Minuten; nach einer
    Stunde braucht sie niemand mehr zur Wiederholungs-Sperre.
"""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .modelle import FedAnmeldeNonce, FedGastBei, FedZwischenlager

log = logging.getLogger(__name__)
AUSWEICH_TAGE = 30
GAST_BEI_TAGE = 400
NONCE_STUNDEN = 1


# Wenn sich die Regeln der Ausgabe aendern (AUFTRAG-5: unter 16, Widerspruch, Netz-Privatsphaere, Puls), muss jeder
# Fahrer einmal neu gerechnet werden — die Ausgabe arbeitet sonst nur die geaenderten ab (Sync-Architektur Schritt 2).
AUSGABE_FASSUNG = "auftrag6-herkunft"   # 19.11.2026: herkunft, erkennung, anbieter


def alle_einmal_markieren(db: Session) -> int:
    import json as _json
    from .auftritt import InstEinstellung, _jetzt, _lesen
    from .ausgabe import alle_markieren
    if _lesen(db, "fed_ausgabe_fassung", None) == AUSGABE_FASSUNG:
        return 0
    n = alle_markieren(db)   # nur teilende Fahrer + fruehere Ausgabe (wie Vollabgleich), nicht alle Konten
    e = db.get(InstEinstellung, "fed_ausgabe_fassung") or InstEinstellung(schluessel="fed_ausgabe_fassung", wert_json="null")
    e.wert_json, e.geaendert_at = _json.dumps(AUSGABE_FASSUNG), _jetzt()
    db.add(e)
    db.commit()
    log.info("Federation: Ausgabe-Regeln %s — %s Fahrer zur Neuberechnung vorgemerkt", AUSGABE_FASSUNG, n)
    return n


def aufraeumen(db: Session, jetzt: datetime | None = None) -> dict[str, int]:
    from .ausweich import _ordner
    j = jetzt or datetime.now(timezone.utc)
    n_nonce = db.query(FedAnmeldeNonce).filter(FedAnmeldeNonce.at < j - timedelta(hours=NONCE_STUNDEN)).delete()
    n_gast = db.query(FedGastBei).filter(FedGastBei.at < j - timedelta(days=GAST_BEI_TAGE)).delete()
    n_aus = 0
    for z in db.query(FedZwischenlager).filter(FedZwischenlager.fertig_at.is_(None),
                                               FedZwischenlager.angelegt_at < j - timedelta(days=AUSWEICH_TAGE)).all():
        try:
            shutil.rmtree(_ordner(z.partner_id, z.session_uuid), ignore_errors=True)
        except Exception:  # noqa: BLE001  ungueltige Kennung: Zeile trotzdem weg
            pass
        db.delete(z)
        n_aus += 1
    db.commit()
    from .register import bestand_nachtragen
    n_bestand = bestand_nachtragen(db)              # AUFTRAG-4 R4, idempotent
    alle_einmal_markieren(db)
    from .relay2 import zurueckgelegte_aufraeumen
    n_zurueck = zurueckgelegte_aufraeumen(db, j)     # 05.12.2026: unbekannte Relay-Arten nicht ewig aufheben
    if n_aus or n_gast or n_bestand:
        log.info("Federation: aufgeraeumt — %s Ausweich-Uploads nach %s Tagen, %s Gast-Vermerke; Register-Bestand %s",
                 n_aus, AUSWEICH_TAGE, n_gast, n_bestand)
    return {"nonce": n_nonce, "gast_bei": n_gast, "ausweich": n_aus, "bestand": n_bestand, "relay_zurueck": n_zurueck}
