"""Einwilligungs-Register, Kern (AUFTRAG-4, 14.11.2026) — REGELN Grundsatz 7 „nachweisbar".

Jede Zustimmung und jeder Widerruf eines Fahrers wird mit Zeit und Textfassung NUR ANGEHAENGT. Der aktuelle Stand
(`fed_freigabe`, settings `fed_global`, `fed_freund_live`, `fed_event_teilnahme`, `fed_team_bedingung`) bleibt die
schnelle Wahrheit fuer den Abgleich; das Register ist der Nachweis (Art. 7 Abs. 1 DSGVO).

Textfassungen: FASSUNGEN muss zu `TEXT_FASSUNG` in web/src/federation/transparenz.tsx passen (Test). Wird ein Text
geaendert, beide hochzaehlen. Eine Fassung bezeichnet den deutschen (massgeblichen) und den englischen Text; Uebersetzungen
in weitere App-Sprachen (seit 06.12.2026) sind Lesehilfen und aendern keine Fassung (texte.py, „RECHTLICHE FASSUNG"). Keine IP-Adressen (datensparsam). Kontoloeschung loescht die Eintraege (Fremdschluessel
ON DELETE CASCADE) — der Nachweis endet mit dem Konto.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

FASSUNGEN = {
    "netzweit": "netzweit-16",          # NetzweitText + FedGlobalAbfrage + WAHL_TEXT + Haken „Ja, ich nehme an den weltweiten Ranglisten teil" (21.11.2026; -5 22.11.: ohne Serverlisten, Spot/Zeit/Foil nur mit Privatsphaere im Netz; -6 01.12.: Spot/Zeit/Caption/Foil im Dialog vorausgewaehlt; -7 01.12.: Track-Option ohne „ohne Puls", Puls eigener Haken; -8 01.12.: Zielbild drei Wahlen — Foil/Caption immer, keine Stufe je Server, Interaktion nur mit Ja, Stufe 1/2 + federationsweite Events in den Radios; -9 02.12.: „nicht Pumpfoil“ von anderen Servern blendet netzweit aus; -10 02.12.: Ausruestung Foil/Stab/Mast/Brett in Stufe 1; -11 02.12.: Hinweis „noch kein Server verbunden, Ja wirkt erst ab dem Verbinden“ (OHNE_PARTNER_TEXT), Livegang; -12 02.12.: kein Versprechen „wir sagen vorher Bescheid“ — gilt ja fuer alle kuenftigen Server, stattdessen Verweis auf die Empfaengerliste; -13 02.12.: Likes/Kommentare/Meldungen netzweit gesynct — Kommentare an alle Server, ohne Ja nur anonyme Likes als Zahl und pseudonyme Meldungen; -14 03.12.: Aufnahmegeraet, bei Plattform-Aufnahmen deren Name + Zeichnung der Fahrt in Stufe 1; -15 03.12.: Bild der Fahrtform in Ebenen in Stufe 1; -16 03.12.: Uhr/verknuepfte Plattform ausdruecklich, Wahl Stufe 1 mit Ausruestung/Uhr/Bild)
    "stufe": "stufe-10",                          # (-10 02.12.2026: Bildtexte Stufe 1 mit Ausruestung) Freigabe je Partner — seit 01.12.2026 nur Widerruf (-9: STUFE_ERKLAERUNG entfernt, Stufe 3/4 keine Fahrer-Wahl)
    "live": "live-1",                  # freundLive (fed.ts)
    "event": "event-bausteine-3",      # Text = Bausteine (bedingungen.py); die genaue Fassung steht als Hash in details (-2 01.12.2026: Baustein „daten" — Event-Daten nach Netz-Privatsphaere, Review B2; -3 01.12.: „empfaenger" an alle Partner/Stufe 1 nur Anzeige, Abmelden bis Ende + Wartezeit, Referee Board bis endgueltig)
    "team": "team-2",                  # FedTeamBedingung-Dialog (-2 27.11.2026: Team im Netz auch ohne Event, mit Mitgliederliste)
    "team_netz": "team-netz-2",        # Beitritts-Dialog / Teamseite: Teamleitung bestimmt die Verteilung im Netz (TEAM_NETZ_TEXT)
    "puls": "puls-3",                  # Puls-Haken je Partner — seit 01.12.2026 nur Widerruf (-3: PULS_TEXT entfernt, Puls ist Feld der Netz-Privatsphaere)
    "netz": "netz-8",                  # NETZ_FELDER_TEXT (transparenz.tsx), AUFTRAG-5 E7 (-2 01.12.2026: Vorgabe an, Wahl im Zustimmungsdialog; -3 01.12.: Puls als Feld, Knoten-Sperren; -4: Foil kein Feld mehr, immer mit; -5: Startzeit aus -> in Events nur Sessions ganz im Zeitraum; -6: Ort aus auch Spot-Karte/Heatmap, Puls nie in Event-Daten; -7: Puls nicht vorausgewaehlt, Art. 9 DSGVO); -8 03.12.: vierter Haken „Bild der Fahrt"
    "details_netzweit": "details-netzweit-11",  # DETAILS_NETZWEIT_TEXT (transparenz.tsx), 20.11.2026 (-6 22.11.: Beschriftungen Stufe 1/2; -8 01.12.: Stufe 2 = automatisch bei globalen Events; -9: Event-Daten nach Netz-Privatsphaere; -10: ein Satz je Aussage, Puls nach Haken, keine Ausnahme fuer Zusatzbedingungen, Absage haftet; -11: keine „Ausruestung" (reist nicht mit, Foil ist Stufe 1), Abmelden bis Ende + Wartezeit, Puls nur ausdruecklich)
    "weiterleitung": "weiterleitung-1",         # WEITERLEITUNG_TEXT (transparenz.tsx), 20.11.2026
}
BESTAND = "bestand-vor-14.11.2026"


class FedEinwilligung(Base):
    __tablename__ = "fed_einwilligung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    art: Mapped[str] = mapped_column(String(300))
    wert: Mapped[str] = mapped_column(String(12))                 # erteilt | widerrufen | geaendert
    zeit: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    textfassung: Mapped[str] = mapped_column(String(80))
    weg: Mapped[str] = mapped_column(String(12), default="web")    # web | bestand | (spaeter rest, app)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)


def _familie(art: str) -> str:
    return art.split(":", 1)[0]


def letzter(db: Session, uid: int, art: str) -> FedEinwilligung | None:
    return (db.query(FedEinwilligung).filter_by(user_id=uid, art=art[:300])
            .order_by(FedEinwilligung.id.desc()).first())


# Jan 21.11.2026: „vielleicht mit einem 'debump' das man da nicht wild drauf rumklickert … oder einmal pro stunde" — jede
# neue Zustimmung schickt alle Sessions des Fahrers neu ins Netz, jeder Widerruf Loeschmarken fuer alle. Der WIDERRUF
# geht immer sofort (darf nicht schwerer sein als die Zustimmung); gesperrt ist nur das erneute Ja nach einem Widerruf.
NEU_JA_SPERRE_S = 3600


def neu_ja_sperre(db: Session, uid: int, art: str) -> datetime | None:
    """Ab wann `art` nach dem letzten Widerruf wieder erteilt werden darf — None, wenn jetzt schon."""
    from datetime import timedelta
    r = letzter(db, uid, art)
    if r is None or r.wert != "widerrufen" or r.zeit is None:
        return None
    t = r.zeit if r.zeit.tzinfo else r.zeit.replace(tzinfo=timezone.utc)
    ab = t + timedelta(seconds=NEU_JA_SPERRE_S)
    return ab if ab > datetime.now(timezone.utc) else None


def neu_ja_pruefen(db: Session, uid: int, *arten: str) -> None:
    """HTTP 429 `erneut_ab:<ISO>`, wenn eine der Arten eben erst widerrufen wurde."""
    from fastapi import HTTPException
    sperren = [x for x in (neu_ja_sperre(db, uid, a) for a in arten) if x is not None]
    if sperren:
        raise HTTPException(429, "erneut_ab:" + max(sperren).isoformat(timespec="seconds"))


def eintragen(db: Session, uid: int, art: str, wert: str, details: dict | None = None, weg: str = "web",
              textfassung: str | None = None, auch_ohne_vorher: bool = False) -> bool:
    """Anhaengen, wenn sich etwas aendert (gleicher Wert + gleiche Details = nichts). Aufrufer committet.
    `auch_ohne_vorher` (01.12.2026, Review A7): ein „nein" als erste ausdrueckliche Wahl festhalten (Zustimmungsdialog)."""
    d = json.dumps(details, sort_keys=True) if details else None
    alt = letzter(db, uid, art)
    if alt is not None and alt.wert == wert and alt.details_json == d:
        return False
    if alt is None and wert == "widerrufen" and not auch_ohne_vorher:
        return False                          # nie zugestimmt -> nichts zu widerrufen
    db.add(FedEinwilligung(user_id=uid, art=art[:300], wert=wert, zeit=datetime.now(timezone.utc),
                           textfassung=textfassung or FASSUNGEN.get(_familie(art), "?"), weg=weg, details_json=d))
    return True


def verlauf(db: Session, uid: int) -> dict:
    """Fuer die Fahrer-Seite: aktueller Stand je Art + Verlauf (neueste zuerst)."""
    rows = db.query(FedEinwilligung).filter_by(user_id=uid).order_by(FedEinwilligung.id.desc()).limit(500).all()
    stand: dict[str, dict] = {}
    out = []
    for r in rows:
        e = {"art": r.art, "wert": r.wert, "zeit": r.zeit.isoformat() if r.zeit else None, "textfassung": r.textfassung,
             "weg": r.weg, "details": json.loads(r.details_json) if r.details_json else None}
        out.append(e)
        stand.setdefault(r.art, e)
    return {"stand": [s for s in stand.values() if s["wert"] != "widerrufen"], "verlauf": out}


def bestand_nachtragen(db: Session) -> int:
    """Einmal je Art: wer HEUTE schon zugestimmt hat und noch keinen Eintrag hat, bekommt einen mit
    textfassung = BESTAND (Zeit = jetzt; wann er urspruenglich zugestimmt hat, ist nicht bekannt). Idempotent."""
    from .. import models
    from .auftritt import InstEinstellung, _jetzt, _lesen
    from .modelle import FedFreigabe, FedFreundLive, FedFremdNutzer, FedPartner
    from .relay2 import zustimmung
    if _lesen(db, "fed_register_bestand", False):
        return 0                      # einmal genuegt: danach schreibt jede Zustimmungsstelle selbst (Grundsatz 3)
    n = 0
    hat = {(r.user_id, r.art) for r in db.query(FedEinwilligung.user_id, FedEinwilligung.art)}
    for u in db.query(models.User).filter(models.User.settings_json.ilike("%fed_global%")):
        if zustimmung(u) is True and (u.id, "netzweit") not in hat:
            n += eintragen(db, u.id, "netzweit", "erteilt", weg="bestand", textfassung=BESTAND)
    partner = {p.id: p.instanz for p in db.query(FedPartner)}
    for f in db.query(FedFreigabe).filter(FedFreigabe.stufe >= 2):
        art = f"stufe:{partner.get(f.partner_id, f.partner_id)}"
        if (f.user_id, art) not in hat and partner.get(f.partner_id):
            n += eintragen(db, f.user_id, art, "erteilt", {"stufe": int(f.stufe)}, weg="bestand", textfassung=BESTAND)
    for fl in db.query(FedFreundLive):
        nn = db.query(FedFremdNutzer).filter_by(user_id=fl.freund_id).first()
        if nn is None:
            continue
        art = f"live:{partner.get(nn.partner_id, nn.partner_id)}:{nn.remote_id}"
        if (fl.user_id, art) not in hat:
            n += eintragen(db, fl.user_id, art, "erteilt", weg="bestand", textfassung=BESTAND)
    e = db.get(InstEinstellung, "fed_register_bestand") or InstEinstellung(schluessel="fed_register_bestand", wert_json="false")
    e.wert_json, e.geaendert_at = json.dumps(True), _jetzt()
    db.add(e)
    db.commit()
    return n


UMSTELLUNG_0112 = "umstellung"      # weg der Systemeintraege der Umstellung vom 01.12.2026 (passt in String(12))


def freigaben_je_partner_umstellen(db: Session) -> int:
    """01.12.2026 (Review A9 + Jan): je Partner gibt es nur noch Stufe 1. Stufe 1 und 2 gelten nur netzweit; Stufe 3
    (Backup) und 4 (Spiegel) sind keine Fahrer-Wahl mehr („das ist Auftragsverarbeitung und geht getrennt oder nur
    innerhalb desselben Betreibers"). Alte Freigaben >= 2 (nur Testnetz, keine echten Fahrer) -> Stufe 1, Puls-Haken weg,
    je Zeile ein Register-Eintrag „widerrufen" (weg „umstellung"). Die Heimat-Schluessel fuer Stufe 3
    (fed_nutzer_schluessel) werden geloescht. Das Aufraeumen beim Partner laeuft danach von selbst im naechsten Takt:
    stufe4.spiegeln schickt fuer jede weggefallene Freigabe DELETE je Block an den Partner (das Backup der Stufe 3 samt
    stufe3.ausliefern ist seit 06.12.2026 ausgebaut). Stufe 5 (eigener Betreiber) haengt nicht an fed_freigabe und bleibt.
    Idempotent: beim zweiten Lauf gibt es nichts mehr. Aufrufer: modelle.schema_nachziehen (einmal je Prozessstart)."""
    import logging
    from .modelle import FedFreigabe, FedNutzerSchluessel, FedPartner
    zeilen = db.query(FedFreigabe).filter(FedFreigabe.stufe >= 2).all()
    n_schl = db.query(FedNutzerSchluessel).delete(synchronize_session=False)
    if not zeilen:
        if n_schl:
            db.commit()
            logging.getLogger(__name__).warning("Federation: %s Stufe-3-Schluessel geloescht (Umstellung 01.12.2026)", n_schl)
        return 0
    partner = {p.id: p.instanz for p in db.query(FedPartner)}
    grund = {"grund": "Umstellung 01.12.2026: Stufe 1 und 2 gelten nur noch netzweit, Stufe 3/4 sind keine Fahrer-Wahl",
             "stufe": 1}
    for f in zeilen:
        inst = partner.get(f.partner_id, str(f.partner_id))
        f.stufe = 1
        if f.puls:
            f.puls = False
            eintragen(db, f.user_id, f"puls:{inst}", "widerrufen", grund, weg=UMSTELLUNG_0112)
        eintragen(db, f.user_id, f"stufe:{inst}", "widerrufen", grund, weg=UMSTELLUNG_0112)
    db.commit()
    logging.getLogger(__name__).warning("Federation: %s Freigaben je Partner (Stufe 2–4) auf Stufe 1 umgestellt, %s "
                                        "Stufe-3-Schluessel geloescht (01.12.2026) — Partner raeumen im naechsten Takt auf",
                                        len(zeilen), n_schl)
    return len(zeilen)
