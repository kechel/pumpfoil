"""„Wo liegen meine Daten" (Review C 11, Jan 02.12.2026: vor dem Livegang bauen).

Je verbundenem Server: was von mir dort liegt (Profil, Sessions der Stufe 1, Details der Stufe 2) und wann zuletzt etwas
von mir an ihn ging. Grundlage ist allein unser Aenderungs-Log (`fed_aenderung`) und der Abholstand je Partner
(`fed_partner.geliefert_bis` = hoechste an ihn ausgelieferte Log-Nummer, `abgeholt_bis` = von ihm quittiert):

  * meine Eintraege = was wir gerade von mir ausgeben (`fed_ausgabe` mit `nutzer_id`): Profil/Sessions der Stufe 1 an
    alle, Basis-/Details-Eintraege der Stufe 2 je Partner (Schluessel "<partner>:…");
  * sichtbar fuer den Partner wie im Feed (`ausgabe.feed`): Stufe 1 an alle, Stufe 2 nur an ihn, Stichtag der Verbindung;
  * „liegt dort" = der neueste an ihn AUSGELIEFERTE Eintrag zum Schluessel ist keine Loeschmarke;
  * „zuletzt uebertragen" = Zeit des neuesten ausgelieferten Eintrags zu mir (die Zeit, zu der er im Log stand — der
    genaue Abholzeitpunkt wird nicht gespeichert, er liegt meist Sekunden bis Minuten danach);
  * „wartet" = Eintraege zu mir, die der Partner noch nicht abgeholt hat.

Nur lesend. Ehrlich, wo wir es nicht wissen: Server, die nur ueber das Relay (Stufe 1, weitergereicht) etwas von mir
haben, stehen ohne Zeitpunkt dabei; ein Hot-Swap-Ersatz desselben Betreibers haelt ohnehin eine Kopie von allem.
"""
from __future__ import annotations

from collections import defaultdict

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

PROFIL = ("nutzer", "loeschung_nutzer")
SESSION = ("session", "loeschung_session")
DETAILS = ("details", "loeschung_details")


def _art_art(art: str) -> str | None:
    if art in PROFIL:
        return "profil"
    if art in SESSION:
        return "session"
    if art in DETAILS:
        return "details"
    return None


def verbundene(db: Session) -> list:
    """Direkt verbundene Server ANDERER Betreiber (Empfaenger im Sinne der Einwilligung). Gleicher Betreiber (Hot Swap,
    eigener Ersatz) zaehlt nicht — der ist kein fremder Verantwortlicher."""
    from .modelle import FedPartner
    return (db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True),
                                        FedPartner.eigener_betreiber.isnot(True))
            .order_by(FedPartner.instanz).all())


def netz_bekannt(db: Session) -> list[str]:
    """Alle uns bekannten Server im Netz ausser uns (wie /api/fed/empfaenger „netz"): Partner, Relay-Herkuenfte und wer
    signierte Netz-Summen schickt."""
    import json
    from . import konfig
    from . import zahlen as _z
    from .modelle import FedPartner
    bekannt = {p.instanz for p in db.query(FedPartner).filter_by(aktiv=True)}
    try:
        bekannt |= {json.loads(z.inhalt).get("instanz") for z in db.query(_z.FedNetzZahl)}
    except Exception:  # noqa: BLE001
        pass
    return sorted(i for i in bekannt if i and i != konfig.instanz())


def stand(db: Session, user) -> dict:
    from . import details_netz, relay2, stichtag
    from .hotswap import zustand as _hs_zustand
    from .modelle import FedAenderung, FedAusgabe, FedPartner, wirksame_stufe

    ja = relay2.zustimmung(user) is True
    s2 = bool(details_netz.zustimmung(user))
    s1_profil: set[str] = set()
    s1_sessions: set[str] = set()
    details: dict[int, set[str]] = defaultdict(set)
    for art, k, st in db.query(FedAusgabe.art, FedAusgabe.schluessel, FedAusgabe.stufe).filter(
            FedAusgabe.nutzer_id == user.id):
        if st == 1 and art == "nutzer":
            s1_profil.add(k)
        elif st == 1 and art == "session":
            s1_sessions.add(k)
        elif st == 2 and art == "details" and ":" in k:
            pid, uuid = k.split(":", 1)
            details[int(pid)].add(uuid)

    partner = (db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True))
               .order_by(FedPartner.instanz).all())
    out = []
    for p in partner:
        profil_k = s1_profil          # Basisdaten je Partner (fed_ausgabe art „basis") gibt es seit 06.12.2026 nicht mehr
        session_k = s1_sessions
        details_k = details.get(p.id, set())
        eintrag = {"instanz": p.instanz, "basis_url": p.basis_url, "stufe": wirksame_stufe(p),
                   "stufe2_verbindung": details_netz.partner_s2(p),
                   "gleicher_betreiber": bool(p.eigener_betreiber),
                   "ersatz": bool(p.eigener_betreiber) and _hs_zustand(p) == "wirksam",
                   "profil": False, "sessions": 0, "details": 0, "zuletzt": None, "wartet": 0,
                   "quittiert_bis_aktuell": None}
        alle_k = profil_k | session_k | details_k
        if alle_k:
            sicht = or_(FedAenderung.stufe <= 1, and_(FedAenderung.stufe == 2, FedAenderung.partner_id == p.id))
            bed = stichtag.feed_bedingung(p, None)
            q = (db.query(FedAenderung.id, FedAenderung.art, FedAenderung.schluessel, FedAenderung.at)
                 .filter(FedAenderung.schluessel.in_(alle_k), FedAenderung.art.in_(PROFIL + SESSION + DETAILS), sicht))
            if bed is not None:
                q = q.filter(bed)
            geliefert = int(p.geliefert_bis or 0)
            liegt: dict[tuple[str, str], bool] = {}
            zuletzt = None
            letzte_id = 0
            for lid, art, k, at in q.order_by(FedAenderung.id):
                was = _art_art(art)
                menge = {"profil": profil_k, "session": session_k, "details": details_k}[was]
                if k not in menge:          # gleicher Schluessel, andere Art (z. B. Nutzer-ID als Team-Schluessel)
                    continue
                if lid > geliefert:
                    eintrag["wartet"] += 1
                    continue
                liegt[(was, k)] = not art.startswith("loeschung_")
                zuletzt, letzte_id = at, lid
            eintrag["profil"] = any(v for (w, _), v in liegt.items() if w == "profil")
            eintrag["sessions"] = sum(1 for (w, _), v in liegt.items() if w == "session" and v)
            eintrag["details"] = sum(1 for (w, _), v in liegt.items() if w == "details" and v)
            eintrag["zuletzt"] = zuletzt.isoformat() if zuletzt else None
            # hat er den letzten ausgelieferten Eintrag zu mir schon quittiert (naechste Abfrage mit since >= Nummer)?
            eintrag["quittiert_bis_aktuell"] = (int(p.abgeholt_bis or 0) >= letzte_id) if letzte_id else None
        out.append(eintrag)

    direkt = {p.instanz for p in partner}
    weitere = [i for i in netz_bekannt(db) if i not in direkt] if ja else []
    return {"ja": ja, "stufe": 2 if (ja and s2) else 1 if ja else 0, "partner": out, "weitere": weitere,
            "verbunden": [p.instanz for p in verbundene(db)]}
