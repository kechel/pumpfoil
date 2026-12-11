"""Relay-Stufe 2: Stufe-1-Daten netzweit (Jan 12.11.2026).

„per opt-in je user das 'relayen' erlaubt, signiert vom quell-node des nutzers, und dann global ueber alle auch alle
lvl 1 daten syncen / verteilen / relayen" — „entweder will ich in den globalen bestenlisten stehen, oder eben nicht …
popup beim login abfragen wenn das noch nicht gesetzt ist" — „im popup sollte beides stehen und der federation-link die
globalen events auf dem node includieren".

  * Zustimmung je Nutzer: settings_json["fed_global"] (None = noch nicht gefragt -> nein), ja setzt auch die Teilnahme
    an globalen Events des eigenen Knotens (global_events_aus = false).
  * Die Heimat schreibt `netzweit: true|false` in die signierten Belege (stufe1): Nutzer-Eintrag und jede Session.
    Loeschmarken tragen ebenfalls einen Beleg der Heimat — kein Weiterreicher kann fremde Daten verschwinden lassen.
  * Jeder Knoten fuehrt ein Relay-Log (fed_relay_log): eigene netzweite Eintraege + die seiner Partner (mit gueltigem
    Beleg) + die, die er selbst weitergereicht bekam. Partner holen es ab Cursor (/fed/v1/relay).
  * Empfaenger: kommt ein Eintrag von einem Ursprung, der KEIN direkter Partner ist, legt er ihn unter einer Relay-
    Herkunft (fed_partner.nur_relay) ab — nie direkt angesprochen, nimmt keine Anfragen von ihr an; Schluessel selbst
    per https://<instanz>/fed/v1/info geholt. Direkte Partner kommen weiter direkt (doppelt wird nichts gespeichert).
  * Details (Stufe 2) nur mit eigener Zustimmung „Stufe 2 netzweit" (details_netz.py, 20.11.2026) und NUR ueber
    Stufe-2-Verbindungen: Detail-Eintraege gehen nur an Partner, denen wir Stufe 2 geben, und kommen nur von solchen.
Schalter (Admin): fed_relay_daten (Vorgabe an) — aus: wir geben nur eigene Eintraege heraus.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base
from . import konfig

log = logging.getLogger(__name__)
SCHALTER = "fed_relay_daten"
ARTEN = ("nutzer", "session", "loeschung_nutzer", "loeschung_session", "teilnahme", "loeschung_teilnahme", "loeschung_konto",
         "details", "loeschung_details",
         "event_nutzer", "loeschung_event_nutzer", "event_session", "loeschung_event_session",
         "team", "loeschung_team", "plattform", "loeschung_plattform", "team_mitglied", "loeschung_team_mitglied",
         "name", "loeschung_name", "spot", "loeschung_spot", "spotnotiz", "loeschung_spotnotiz",
         "s2_erreichbar",
         "kommentar", "loeschung_kommentar", "kommentar_in", "loeschung_kommentar_in", "like_in", "loeschung_like_in",
         "meldung_in", "loeschung_meldung_in", "ki_nachricht", "loeschung_ki_nachricht")
# Teams im Netz (27.11.2026, Jan: „federation-weit muss auch immer federation-weit heissen"): Team-Eintraege mit `netz`
# (Team-Bedingungen Fassung 2) reisen wie Nutzer ueber das Relay; einmal gelaufen, gehen auch spaetere Fassungen (netz
# aus) und die Loeschmarke hinterher, damit die Empfaenger das Team wieder ausblenden.
DETAIL_ARTEN = ("details", "loeschung_details")
# Event-Daten (event_daten.py, 20.11.2026): versiegelt an den Gastgeber, nur ueber Stufe-2-Verbindungen wie die Details.
EVENT_ARTEN = ("event_nutzer", "loeschung_event_nutzer", "event_session", "loeschung_event_session")
# Stufe-2-Signal + Beitritt zu Teams anderer Knoten (27.11.2026, Jan: „beitritt erst ab stufe 2 bitte, macht ja keinen
# sinn sonst"): reisen wie Details nur ueber Stufe-2-Verbindungen. Hat ein Knoten das Signal eines anderen, kommen seine
# Beitritte dort an (der Weg ist derselbe).
S2_ARTEN = ("s2_erreichbar", "team_mitglied", "loeschung_team_mitglied")
NUR_S2 = DETAIL_ARTEN + EVENT_ARTEN + S2_ARTEN
S2_SIGNAL_S = 6 * 3600              # eigenes Signal hoechstens so oft neu
S2_STAND_S = 600                    # ... aber alle 10 min, wenn der eigene Stand (stand_bis) weiter ist (01.12.2026)
S2_GUELTIG_S = 3 * 86400            # fremdes Signal gilt so lange


class FedRelayLog(Base):
    __tablename__ = "fed_relay_log"
    __table_args__ = (Index("ix_fed_relay_log_eintrag", "herkunft", "art", "schluessel"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    herkunft: Mapped[str] = mapped_column(String(253))
    art: Mapped[str] = mapped_column(String(24))
    schluessel: Mapped[str] = mapped_column(String(80))
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------------ Zustimmung
def zustimmung(u) -> bool | None:
    try:
        v = json.loads(u.settings_json or "{}").get("fed_global")
    except ValueError:
        return None
    return v if isinstance(v, bool) else None


def zustimmung_setzen(db: Session, u, an: bool, weg: str = "web", details: dict | None = None) -> dict:
    """`weg`/`details` (01.12.2026, Review A1/A2): REST, Team-Beitritt und Event-Klick tragen ihren eigenen Weg (und den
    Anbieter) ins Register ein — vorher stand dort immer „web"."""
    s = json.loads(u.settings_json or "{}")
    war = s.get("fed_global") is True
    s["fed_global"] = bool(an)
    if an:
        s["global_events_aus"] = False        # netzweit heisst auch: globale Events des eigenen Knotens
    if not an and s.get("fed_details_netzweit") is True:   # ohne Stufe 1 netzweit keine Details netzweit (20.11.2026)
        s["fed_details_netzweit"] = False
        from .register import eintragen as _e
        _e(db, u.id, "details_netzweit", "widerrufen", details={**(details or {}), "grund": "netzweit widerrufen"}, weg=weg)
    u.settings_json = json.dumps(s)
    from .register import eintragen                 # AUFTRAG-4: Nachweis mit Zeit und Textfassung
    eintragen(db, u.id, "netzweit", "erteilt" if an else "widerrufen", details=details, weg=weg)
    db.commit()
    folgen = netzweit_folgen(db, u, weg=weg) if war and not an else {}
    return {"fed_global": bool(an), "global_events_aus": bool(s.get("global_events_aus")), **folgen}


def netzweit_folgen(db: Session, u, weg: str = "web") -> dict:
    """Widerruf von „netzweit" (Jan, 28.11.2026: „eher wie eine dsgvo loeschung … unter account … mit hinweis auf die
    ganzen folgen"): abmelden von allen noch nicht endgueltigen federationsweiten Events und austreten aus Teams
    anderer Knoten — ohne netzweit zaehlte man dort nicht mehr. Endgueltige Ergebnisse bleiben (20.11.2026)."""
    from fastapi import HTTPException
    from . import fedweit, teams_beitritt
    events = 0
    for t in fedweit.aktive_eigene_teilnahmen(db, u.id):
        try:
            fedweit.setzen(db, u, t[0], t[1], False, weg=weg, grund=fedweit.AB_GRUND_NETZWEIT)   # keine eigene Absage (01.12.2026)
            events += 1
        except HTTPException:
            db.rollback()                 # schon endgueltig: Ergebnis bleibt
    teams = teams_beitritt.alle_austreten(db, u, weg=weg)
    try:
        from . import abgleich, ausgabe
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    except Exception:  # noqa: BLE001 — der naechste Takt holt es nach
        db.rollback()
    return {"abgemeldet_events": events, "ausgetreten_teams": teams}


def relay_an(db: Session) -> bool:
    from .auftritt import _lesen
    return bool(_lesen(db, SCHALTER, True))


def relay_setzen(db: Session, an: bool, admin_id: int) -> bool:
    from .auftritt import InstEinstellung, _jetzt
    e = db.get(InstEinstellung, SCHALTER) or InstEinstellung(schluessel=SCHALTER, wert_json="true")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(bool(an)), admin_id, _jetzt()
    db.add(e)
    db.commit()
    return bool(an)


# ------------------------------------------------------------------ Relay-Log
def _letzter(db: Session, herkunft: str, art_basis: str, k: str) -> FedRelayLog | None:
    return (db.query(FedRelayLog).filter(FedRelayLog.herkunft == herkunft, FedRelayLog.schluessel == k,
                                         FedRelayLog.art.in_((art_basis, "loeschung_" + art_basis)))
            .order_by(FedRelayLog.id.desc()).first())


def anhaengen(db: Session, herkunft: str, art: str, k: str, d: dict | None) -> None:
    """Eintrag ins Relay-Log, wenn er etwas Neues sagt. Rueckzug (netzweit false) und Loeschung nur, wenn der Eintrag
    vorher netzweit lief."""
    if art == "loeschung_konto":
        # AUFTRAG-3 L4 (Befund 13c): die Kontoloeschung reist ueberall hin, wo der Fahrer netzweit lief (er hat dann
        # einen Nutzer-Eintrag im Relay-Log) — einmal; Konto-Eintraege selbst gibt es im Relay-Log nicht.
        from sqlalchemy import func as _f
        lief_n = db.query(_f.max(FedRelayLog.id)).filter(FedRelayLog.herkunft == herkunft, FedRelayLog.schluessel == k,
                                                        FedRelayLog.art.in_(("nutzer", "loeschung_nutzer"))).scalar()
        lief_e = db.query(_f.max(FedRelayLog.id)).filter(       # Event-Daten (20.11.2026): auch wer nur bei einem
            FedRelayLog.herkunft == herkunft, FedRelayLog.art == "event_nutzer",        # federationsweiten Event mitmachte
            FedRelayLog.daten_json.like(f'%"nutzer": "{k}"%')).scalar()
        lief = max(lief_n or 0, lief_e or 0)
        # 01.12.2026: „schon" nur, wenn die Loeschmarke NACH dem letzten netzweiten Eintrag kam — seit konten_stand nur
        # Konten mit Ja fuehrt, kann auf Widerruf (loeschung_konto) ein neues Ja und spaeter die echte Loeschung folgen;
        # die zweite Marke ging sonst nie ins Relay.
        schon = db.query(FedRelayLog.id).filter(FedRelayLog.herkunft == herkunft, FedRelayLog.schluessel == k,
                                                FedRelayLog.art == art, FedRelayLog.id > lief).first()
        if lief and not schon:
            db.add(FedRelayLog(herkunft=herkunft, art=art, schluessel=k, daten_json=json.dumps(d or {}, sort_keys=True, default=str),
                               at=datetime.now(timezone.utc)))
        return
    basis = art.replace("loeschung_", "")
    alt = _letzter(db, herkunft, basis, k)
    weg = art.startswith("loeschung_") or not (d or {}).get("netzweit")
    if weg:
        if alt is None or alt.art.startswith("loeschung_"):
            return
        art = "loeschung_" + basis
    daten = json.dumps(d or {}, sort_keys=True, default=str)
    if alt is not None and alt.art == art and alt.daten_json == daten:
        return
    db.add(FedRelayLog(herkunft=herkunft, art=art, schluessel=k, daten_json=daten, at=datetime.now(timezone.utc)))


def team_anhaengen(db: Session, herkunft: str, art: str, k: str, d: dict | None) -> None:
    """Team (bzw. seine Loeschmarke) ins Relay-Log, wenn es im Netz gezeigt wird oder dort schon lief."""
    alt = _letzter(db, herkunft, "team", k)
    lief = alt is not None and not alt.art.startswith("loeschung_")
    if art == "team":
        if not (d or {}).get("netz") and not lief:
            return
        anhaengen(db, herkunft, "team", k, {**(d or {}), "netzweit": True})
    elif lief:
        anhaengen(db, herkunft, "loeschung_team", k, d)


def teams_nachziehen(db: Session) -> int:
    """Teams im Netz, die vor dem 27.11.2026 (Teams im Relay) schon verteilt waren, einmal ins Relay-Log: eigene (frisch
    signiert) und die direkter Partner (mit deren Beleg). Danach traegt jede Aenderung sie von selbst weiter."""
    from . import stufe1
    from .modelle import FedFremdTeam, FedPartner
    ich, n = konfig.instanz(), 0
    gelaufen = {(h, k) for h, k in db.query(FedRelayLog.herkunft, FedRelayLog.schluessel)
                .filter(FedRelayLog.art.in_(("team", "loeschung_team")))}
    from .modelle import FedAenderung
    for k, d in stufe1.teams_stand(db).items():
        if not d.get("netz") or (ich, k) in gelaufen:
            continue
        # derselbe Beleg wie im Aenderungs-Log (den haben die direkten Partner) — ein neu signierter waere juenger, und
        # die Bestandsliste liesse dann die weitergereichte Fassung nicht mehr gelten
        a = (db.query(FedAenderung).filter_by(art="team", schluessel=k, stufe=stufe1.STUFE)
             .order_by(FedAenderung.id.desc()).first())
        daten = json.loads(a.daten_json) if a is not None and a.daten_json else None
        if not daten or not daten.get("netz"):
            continue                    # noch nicht ausgegeben: kommt mit dem naechsten Takt ueber schreib()
        team_anhaengen(db, ich, "team", k, daten)
        n += 1
    for t, p in (db.query(FedFremdTeam, FedPartner).join(FedPartner, FedPartner.id == FedFremdTeam.partner_id)
                 .filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.is_(False))):
        if (p.instanz, t.remote_id) in gelaufen:
            continue
        d = json.loads(t.daten_json or "{}")
        if d.get("netz") and stufe1.beleg_gilt(p, "team", t.remote_id, d):
            team_anhaengen(db, p.instanz, "team", t.remote_id, d)
            n += 1
    if n:
        db.commit()
    return n


def ausgabe(db: Session, since: int, limit: int, an_instanz: str) -> dict:
    q = db.query(FedRelayLog).filter(FedRelayLog.id > since, FedRelayLog.herkunft != an_instanz)
    from .details_netz import partner_s2
    from .modelle import FedPartner
    if not partner_s2(db.query(FedPartner).filter_by(instanz=an_instanz).first()):
        q = q.filter(FedRelayLog.art.notin_(NUR_S2))     # Details + Event-Daten nur an Stufe-2-Partner
    if not relay_an(db):
        q = q.filter(FedRelayLog.herkunft == konfig.instanz())
    zeilen = q.order_by(FedRelayLog.id).limit(min(max(limit, 1), 1000) + 1).all()
    mehr = len(zeilen) > limit
    zeilen = zeilen[:limit]
    from .ausgabe import MAX_SEITE_BYTES             # nach Groesse deckeln wie /changes (02.12.2026, > 16 MB)
    summe = 0
    for i, z in enumerate(zeilen):
        summe += len(z.daten_json or "")
        if i > 0 and summe > MAX_SEITE_BYTES:
            zeilen, mehr = zeilen[:i], True
            break
    bis = zeilen[-1].id if zeilen else since
    if not zeilen:      # Cursor trotzdem nach vorn, sonst fragt der Partner ewig dieselben gefilterten Zeilen ab
        bis = max(since, db.query(FedRelayLog.id).order_by(FedRelayLog.id.desc()).limit(1).scalar() or since)
    return {"instanz": konfig.instanz(), "bis": bis, "mehr": mehr,
            "eintraege": [{"herkunft": z.herkunft, "art": z.art, "schluessel": z.schluessel,
                           "daten": json.loads(z.daten_json)} for z in zeilen]}


# ------------------------------------------------------------------ Verdichten (Lauf 4, 12.11.2026)
VERDICHTET_BIS = "fed_relay_verdichtet_bis"


def verdichten(db: Session) -> int:
    """Je (Herkunft, Art-Basis, Schluessel) nur den NEUESTEN Eintrag behalten — das Log waechst dann mit dem Bestand,
    nicht mit jeder Aenderung (Lauf 4: 2000 Sessions anlegen + loeschen = 4100 Zeilen, ~1,5 KB je Zeile).
    Inkrementell: nur Schluessel, die seit dem letzten Lauf neue Zeilen bekamen. Loeschmarken bleiben (als neuester
    Eintrag) stehen — auch ein lange abwesender Partner bekommt die Loeschung noch (DSGVO). Partner lesen per Cursor
    (id > X); da immer der neueste Eintrag bleibt, verpasst keiner den aktuellen Stand."""
    from sqlalchemy import text
    from .auftritt import InstEinstellung, _jetzt, _lesen
    ab = int(_lesen(db, VERDICHTET_BIS, 0) or 0)
    bis = db.query(FedRelayLog.id).order_by(FedRelayLog.id.desc()).limit(1).scalar() or 0
    if bis <= ab:
        return 0
    n = db.execute(text("""
        WITH neu AS (SELECT DISTINCT herkunft, replace(art, 'loeschung_', '') AS b, schluessel
                     FROM fed_relay_log WHERE id > :ab AND id <= :bis),
             letzt AS (SELECT neu.herkunft, neu.b, neu.schluessel,
                              (SELECT max(x.id) FROM fed_relay_log x WHERE x.herkunft = neu.herkunft
                                 AND x.schluessel = neu.schluessel AND x.art IN (neu.b, 'loeschung_' || neu.b)) AS m
                       FROM neu)
        DELETE FROM fed_relay_log r USING letzt
        WHERE r.herkunft = letzt.herkunft AND r.schluessel = letzt.schluessel
          AND r.art IN (letzt.b, 'loeschung_' || letzt.b) AND r.id < letzt.m"""), {"ab": ab, "bis": bis}).rowcount or 0
    e = db.get(InstEinstellung, VERDICHTET_BIS) or InstEinstellung(schluessel=VERDICHTET_BIS, wert_json="0")
    e.wert_json, e.geaendert_at = json.dumps(bis), _jetzt()
    db.add(e)
    db.commit()
    if n:
        log.info("Relay-Log verdichtet: %s alte Zeilen entfernt (bis id %s)", n, bis)
    return n


# ------------------------------------------------------------------ holen + einspielen
def _relay_herkunft(db: Session, instanz: str):
    """Relay-Herkunft (nur_relay) fuer einen Ursprung, der KEIN direkter Partner ist; None bei direktem Partner."""
    from .events import gastgeber_schluessel, _SCHLUESSEL_CACHE
    from .modelle import FedPartner
    from . import serverliste
    if serverliste.gesperrt(instanz):
        return None                               # Baustein 7: Sperrliste
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    if p is not None:
        gepinnt = serverliste.schluessel_von(instanz)
        if p.nur_relay and gepinnt and gepinnt != p.schluessel:
            p.schluessel = gepinnt                # signierte Liste schlaegt den frueher per https geholten Schluessel
        # 02.12.2026: blockierte Relay-Herkunft (Admin › Partner › „Nur über Relay bekannt“ › Blockieren) nimmt nichts an
        return p if p.nur_relay and p.aktiv else None
    _SCHLUESSEL_CACHE.pop(instanz, None)
    k = gastgeber_schluessel(db, instanz)          # selbst bei ihm geholt (https), nie vom Weiterreicher
    if not k:
        return None
    p = FedPartner(instanz=instanz, basis_url=f"https://{instanz}", schluessel=k, aktiv=True, nur_relay=True, stufe_max=1,
                   interaktionen=False, ausliefern_ab=None)   # Relay-Herkunft: kein eigener Stichtag (stichtag.py)
    db.add(p)
    db.flush()
    db.info["fed_neue_herkunft"] = instanz     # R2-F24: bleibt nur, wenn der Eintrag einen gueltigen Heimat-Beleg traegt
    return p


def _tombstone_ok(p, art: str, k: str, d: dict | None) -> bool:
    from .stufe1 import beleg_pruefen
    b = beleg_pruefen((d or {}).get("beleg"), p.schluessel)
    return bool(b) and b.get("heimat") == p.instanz and b.get("art") == art and b.get("schluessel") == k


class FedRelayZurueck(Base):
    """Eintraege einer Art, die diese Fassung noch nicht kennt (05.12.2026, Jan: „korrigiere das doch direkt"). Vorher
    verworfen, der Lesezeiger lief aber weiter — wer ein Paket spaeter einspielte als der Absender, verlor jede neue Art
    fuer immer (KI-Board 04.12.). Jetzt zurueckgelegt und nach dem Update beim naechsten Abholen vom selben Partner
    nachgeholt, mit denselben Pruefungen wie frisch empfangene. `weg`: relay (Relay-Log) oder direkt (Stufe-1-Feed)."""
    __tablename__ = "fed_relay_zurueck"
    __table_args__ = (Index("ix_fed_relay_zurueck_von_art", "weg", "von", "art"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    weg: Mapped[str] = mapped_column(String(8))
    von: Mapped[str] = mapped_column(String(253))          # direkter Partner, von dem der Eintrag kam
    art: Mapped[str] = mapped_column(String(24))
    eintrag_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


ZURUECK_MAX = 50_000                # Zeilen insgesamt (datensparsam; aelteste fallen zuerst)
ZURUECK_BYTES = 256 * 1024          # groesser als jeder echte Eintrag
ZURUECK_TAGE = 180                  # wer so lange nicht aktualisiert, bekommt die Daten nicht mehr
_ART_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")


def zuruecklegen(db: Session, weg: str, von: str, e: dict) -> bool:
    """Eintrag mit wohlgeformter, hier unbekannter Art fuer spaeter merken (ohne Commit). False = zu gross/kaputt."""
    art = e.get("art")
    if not von or not isinstance(art, str) or not _ART_RE.match(art):
        return False
    roh = json.dumps(e, sort_keys=True, default=str)
    if len(roh) > ZURUECK_BYTES:
        return False
    db.add(FedRelayZurueck(weg=weg, von=von, art=art, eintrag_json=roh, at=datetime.now(timezone.utc)))
    return True


def zurueck_holen(db: Session, weg: str, von: str, bekannt, limit: int = 500) -> list[dict]:
    """Zurueckgelegte Eintraege von `von`, deren Art jetzt bekannt ist — in alter Reihenfolge, aus der Tabelle entfernt."""
    zs = (db.query(FedRelayZurueck).filter(FedRelayZurueck.weg == weg, FedRelayZurueck.von == von,
                                          FedRelayZurueck.art.in_(tuple(bekannt)))
          .order_by(FedRelayZurueck.id).limit(limit).all())
    es = []
    for z in zs:
        try:
            es.append(json.loads(z.eintrag_json))
        except ValueError:
            pass
        db.delete(z)
    db.commit()
    return es


def _zurueckgelegte_nachholen(db: Session, p) -> int:
    n = 0
    while es := zurueck_holen(db, "relay", p.instanz, ARTEN):
        n += einspielen(db, es, von=p)
    return n


def zurueckgelegte_aufraeumen(db: Session, jetzt: datetime | None = None) -> int:
    from datetime import timedelta
    j = jetzt or datetime.now(timezone.utc)
    n = db.query(FedRelayZurueck).filter(FedRelayZurueck.at < j - timedelta(days=ZURUECK_TAGE)).delete()
    grenze = db.query(FedRelayZurueck.id).order_by(FedRelayZurueck.id.desc()).offset(ZURUECK_MAX).limit(1).scalar()
    if grenze is not None:
        n += db.query(FedRelayZurueck).filter(FedRelayZurueck.id <= grenze).delete()
    db.commit()
    return n


def einspielen(db: Session, eintraege: list[dict], von=None) -> int:
    from .details_netz import partner_s2
    ich, n = konfig.instanz(), 0
    von_s2 = partner_s2(von)
    for e in eintraege:
        # R2-F23 (Review 2): ein einziger kaputter/vergifteter Eintrag warf vorher eine Ausnahme durch `holen` — der Cursor
        # blieb stehen, der Relay-Empfang (auch Loeschmarken) war dauerhaft lahm. Jetzt je Eintrag einzeln
        # (Commit je Eintrag): was scheitert, wird verworfen (nicht weitergereicht), der Rest laeuft.
        if not isinstance(e, dict) or not (e.get("daten") is None or isinstance(e.get("daten"), dict)):
            continue
        try:
            h = str(e.get("herkunft") or "").lower()
            if (von is not None and e.get("art") not in ARTEN and h and h != ich
                    and zuruecklegen(db, "relay", von.instanz, e)):
                db.commit()
                continue
            db.info.pop("fed_neue_herkunft", None)
            n += _eintrag(db, e, ich, von_s2)
            neu_h = db.info.pop("fed_neue_herkunft", None)
            if neu_h and not _beleg_der_herkunft(db, neu_h, e):
                db.rollback()                 # R2-F24: keine Relay-Herkunft aus einem Eintrag ohne gueltigen Beleg
                continue
            db.commit()                       # je Eintrag: ein spaeterer Fehler nimmt nichts Frueheres mit
        except Exception:  # noqa: BLE001
            db.rollback()
            log.warning("Relay: Eintrag %s/%s verworfen (Fehler beim Einspielen)", e.get("herkunft"), e.get("schluessel"),
                        exc_info=True)
    db.commit()
    return n


def _beleg_der_herkunft(db: Session, h: str, e: dict) -> bool:
    """Traegt der Eintrag einen gueltigen Beleg der (gerade angelegten) Herkunft h? Auch wenn er selbst noch wartet
    (Details vor ihrer Session) — dann ist die Herkunft echt und die Warteschlange braucht ihre Zeile."""
    from .modelle import FedPartner
    from .stufe1 import beleg_pruefen
    p = db.query(FedPartner).filter_by(instanz=h).first()
    b = beleg_pruefen(((e.get("daten") or {}) if isinstance(e.get("daten"), dict) else {}).get("beleg"), p.schluessel) if p else None
    return bool(b) and b.get("heimat") == h


def _eintrag(db: Session, e: dict, ich: str, von_s2: bool) -> int:
    from . import stufe1
    h, art, k, d = str(e.get("herkunft") or "").lower(), e.get("art"), str(e.get("schluessel") or ""), e.get("daten")
    if not h or h == ich or art not in ARTEN or not k:
        return 0
    if art in NUR_S2 and not von_s2:
        return 0                  # Details und Event-Daten nur ueber Stufe-2-Verbindungen
    if art in EVENT_ARTEN:
        # Event-Daten gibt es nur im Relay-Log (kein Stufe-1-Weg) — auch von einem direkten Partner als Heimat
        from . import event_daten
        p = event_daten.herkunft_fuer(db, h)
        if p is None or not event_daten.einspielen(db, p, art, k, d):
            return 0
        anhaengen(db, h, art, k, d)
        return 1
    if art == "s2_erreichbar":
        return _s2_einspielen(db, h, k, d)
    if art in ("ki_nachricht", "loeschung_ki_nachricht"):
        # KI-Board (ki_board.py, 04.12.2026): auch von direkten Partnern nur ueber das Relay-Log, Beleg des Ursprungs
        from . import ki_board
        sauber = ki_board.einspielen(db, h, art, k, d)
        if sauber is None:
            return 0
        anhaengen(db, h, art, k, sauber)
        return 1
    p = _relay_herkunft(db, h)
    if p is None:
        return 0                  # direkter Partner (holen wir selbst) oder Schluessel nicht zu bekommen
    if art in ("plattform", "loeschung_plattform"):
        if not _plattform_einspielen(db, p, art, k, d):
            return 0
    elif art in DETAIL_ARTEN:
        if not _details_einspielen(db, p, art, k, d):
            return 0
        if art == "details" and not _puls_weiter_ok(db, p, d):
            return 1              # A19: angewandt (ohne Puls), aber Puls-Beleg nicht weiterreichen (details_netz.hat_puls)
    elif art.startswith("loeschung_"):
        if not _tombstone_ok(p, art, k, d):
            log.info("Relay: Loeschung %s/%s ohne gueltigen Heimat-Beleg verworfen", h, k)
            return 0
        if not stufe1.einspielen(db, p, art, k, d):
            return 0              # aeltere/bekannte Loeschmarke: nicht weiterreichen
    elif not _netzweit_belegt(p, art, d):
        return 0                  # ohne Zustimmung nichts ablegen (Rueckzug kommt als loeschung_*)
    elif art == "session" and not _stichtag_ok(p, d):
        # Relay bleibt dumm (Jan 30.11.2026): vor dem Stichtag nicht ablegen, aber mit gueltigem Heimat-Beleg weiterreichen
        if not stufe1.beleg_gilt(p, art, k, d):
            return 0
    else:
        vorher = db.query(stufe1.FedFremdSession.id).filter_by(session_uuid=k).first() if art == "session" else None
        if not stufe1.einspielen(db, p, art, k, d):
            return 0              # wieder eingespielter alter Beleg: ohne Wirkung, nicht weiterreichen
        db.flush()                # ohne Autoflush sieht die Abfrage die neue Zeile sonst nicht
        if art == "session" and vorher is None and not db.query(stufe1.FedFremdSession.id).filter_by(session_uuid=k).first():
            return 0              # Beleg ungueltig -> stufe1 hat abgelehnt
    anhaengen(db, h, art, k, d)
    return 1


# Arten, deren `netzweit` die Zustimmung EINES Fahrers ist und deshalb im signierten Beleg der Heimat steht (stufe1.ausgeben:
# session/nutzer seit Beginn des Relays 12.11.2026, teilnahme seit 14.11., team_mitglied seit 27.11.).
NETZWEIT_IM_BELEG = ("nutzer", "session", "teilnahme", "team_mitglied")


def _netzweit_belegt(p, art: str, d: dict | None) -> bool:
    """Darf ein Relay-Eintrag abgelegt werden? 01.12.2026 (Review A14 / S5R-L1): vorher entschied das UNSIGNIERTE
    Aussenfeld `netzweit` — ein Knoten, dem ein Fahrer ohne „Ja" ausdruecklich eine Stufe gab, hielt gueltige Belege mit
    `netzweit: false` und konnte sie mit `netzweit: true` aussen in sein Relay-Log stellen. Jetzt zaehlt fuer
    Fahrer-Arten nur, was die Heimat signiert hat; ein Beleg ohne das Feld gilt als nicht netzweit (kein Uebergang noetig:
    die Heimat schreibt es seit dem ersten Relay-Tag in jeden dieser Belege, aeltere gibt es im Relay nicht).
    Gemeingut (Namens-Hash, Spots, Spot-Beschreibungen) und Teams im Netz sind federationsweit per Entscheidung, ihr
    Aussenfeld setzt jeder Knoten selbst (stufe1.RELAY_GEMEINGUT, team_anhaengen) — dort bleibt es beim Aussenfeld."""
    if not (d or {}).get("netzweit"):
        return False
    if art not in NETZWEIT_IM_BELEG:
        return True
    from .stufe1 import beleg_pruefen
    b = beleg_pruefen((d or {}).get("beleg"), p.schluessel)
    return bool(b) and b.get("netzweit") is True


def _stichtag_ok(p, d: dict | None) -> bool:
    """Gilt die Session fuer uns? Heimat-Tag aus stichtag.py (p ist hier die Relay-Herkunft; direkte Partner holen wir
    selbst und kommen gar nicht bis hierher)."""
    from . import stichtag
    return stichtag.session_ok(p, (d or {}).get("start"))


def _plattform_einspielen(db: Session, p, art: str, k: str, d: dict | None) -> bool:
    """Plattform-Kennung einer Relay-Herkunft (plattform.py): Beleg der Heimat, Reihenfolge, dann ablegen (Bilder von
    https://<heimat>/media/inst/…, Hash geprueft) bzw. vergessen."""
    from datetime import datetime as _dt, timezone as _tz
    from . import plattform
    from .reihenfolge import pruefen as _reihe
    from .stufe1 import beleg_gilt, beleg_pruefen
    if k != "plattform" or not beleg_gilt(p, art, k, d) or not _reihe(db, p, art, k, d):
        return False
    if art == "plattform":
        inhalt = beleg_pruefen(d["beleg"], p.schluessel) or {}
        plattform.uebernehmen(p, inhalt)
    else:
        p.plattform_json, p.plattform_at = None, _dt.now(_tz.utc)
    return True


def s2_signal(db: Session) -> bool:
    """Eigenes Stufe-2-Signal ins Relay-Log (hoechstens alle S2_SIGNAL_S). True = neu.

    Seit 01.12.2026 traegt es auch den eigenen Stand (`stand_bis`, ausgabe.stand_lesen): Knoten, die uns nur ueber das
    Relay kennen, bekamen ihn nie (er steht nur im direkten Feed) — der Gastgeber eines federationsweiten Events wartete
    dann endlos auf sie (fedweit.wartet_auf, Befund node1 <- node5). Mit neuem Stand geht das Signal alle S2_STAND_S raus."""
    from .ausgabe import stand_lesen
    from .stufe1 import beleg_art
    ich = konfig.instanz()
    stand = stand_lesen(db)
    alt = _letzter(db, ich, "s2_erreichbar", ich)
    if alt is not None:
        alter = (datetime.now(timezone.utc) - alt.at.astimezone(timezone.utc)).total_seconds()
        try:
            alt_stand = (json.loads(alt.daten_json or "{}").get("stand_bis"))
        except ValueError:
            alt_stand = None
        neuer_stand = bool(stand) and stand != alt_stand
        if alter < S2_STAND_S or (alter < S2_SIGNAL_S and not neuer_stand):
            return False
    jetzt = datetime.now(timezone.utc).isoformat(timespec="seconds")
    inhalt = {"at": jetzt, **({"stand_bis": stand} if stand else {})}
    db.add(FedRelayLog(herkunft=ich, art="s2_erreichbar", schluessel=ich, at=datetime.now(timezone.utc),
                       daten_json=json.dumps({"netzweit": True, "beleg": beleg_art("s2_erreichbar", ich, inhalt),
                                              **({"stand_bis": stand} if stand else {})})))
    db.commit()
    return True


def _s2_einspielen(db: Session, h: str, k: str, d: dict | None) -> int:
    """Stufe-2-Signal eines anderen Knotens (kam ueber eine Stufe-2-Verbindung, s. NUR_S2): Beleg der Heimat pruefen,
    ins eigene Relay-Log (weiterreichen + merken). Auch von einem direkten Partner als Heimat."""
    from .modelle import FedPartner
    from .reihenfolge import pruefen as _reihe
    from .stufe1 import beleg_gilt
    if k != h:
        return 0
    p = db.query(FedPartner).filter_by(instanz=h, aktiv=True).first()
    if p is None or p.nur_relay:
        p = _relay_herkunft(db, h)
    if p is None or not beleg_gilt(p, "s2_erreichbar", k, d) or not _reihe(db, p, "s2_erreichbar", k, d):
        return 0
    if p.nur_relay:
        _stand_merken(p, d)              # direkte Partner melden ihn im Feed (abgleich.py)
    anhaengen(db, h, "s2_erreichbar", k, d)
    return 1


def _stand_merken(p, d: dict | None) -> None:
    """Stand einer Relay-Herkunft aus ihrem signierten Signal (nur vorwaerts)."""
    from .stufe1 import beleg_pruefen
    inhalt = beleg_pruefen((d or {}).get("beleg"), p.schluessel) or {}
    roh = inhalt.get("stand_bis") or ((inhalt.get("daten") or {}).get("stand_bis") if isinstance(inhalt.get("daten"), dict) else None)
    if not roh:
        return
    try:
        sb = datetime.fromisoformat(str(roh).replace("Z", "+00:00"))
    except ValueError:
        return
    sb = sb if sb.tzinfo else sb.replace(tzinfo=timezone.utc)
    alt = p.stand_bis if p.stand_bis is None or p.stand_bis.tzinfo else p.stand_bis.replace(tzinfo=timezone.utc)
    if alt is None or sb > alt:
        p.stand_bis = sb


def s2_erreichbar(db: Session, instanz: str) -> bool:
    """Ist `instanz` ueber Stufe-2-Verbindungen erreichbar? Direkter Partner mit Stufe 2 oder ein frisches Signal von ihr."""
    from .details_netz import partner_s2
    from .modelle import FedPartner
    instanz = (instanz or "").lower()
    if instanz == konfig.instanz():
        return True
    p = db.query(FedPartner).filter_by(instanz=instanz, aktiv=True).first()
    if p is not None and not p.nur_relay and partner_s2(p):
        return True
    z = _letzter(db, instanz, "s2_erreichbar", instanz)
    return bool(z is not None and not z.art.startswith("loeschung_")
                and (datetime.now(timezone.utc) - z.at.astimezone(timezone.utc)).total_seconds() < S2_GUELTIG_S)


def holen(db: Session, p) -> int:
    """Relay-Log eines direkten Partners abholen (im Abgleich je Partner)."""
    from . import signatur
    n = _zurueckgelegte_nachholen(db, p)      # nach einem Update: was die alte Fassung nicht kannte
    for _ in range(20):
        r = signatur.anfrage(p, "GET", f"/fed/v1/relay?since={p.relay_cursor or 0}&limit=500", timeout=60)
        if r.status_code == 404:
            return n                  # aeltere Fassung
        if r.status_code != 200 or not signatur.antwort_pruefen(p, r):
            raise RuntimeError(f"Relay: HTTP {r.status_code} bzw. Antwort nicht signiert")
        j = r.json()
        n += einspielen(db, j.get("eintraege") or [], von=p)
        # Empfangene Loeschmarken je Herkunft und Art festhalten (fed_loesch_eingang, 11.12.2026; ohne Schluessel)
        je: dict[str, dict[str, int]] = {}
        for e in j.get("eintraege") or []:
            if isinstance(e, dict) and str(e.get("art") or "").startswith("loeschung_"):
                h = str(e.get("herkunft") or p.instanz).lower()[:253]
                je.setdefault(h, {})[e["art"]] = je.get(h, {}).get(e["art"], 0) + 1
        if je:
            from .abgleich import eingang_merken
            for h, loesch in je.items():
                eingang_merken(db, h, loesch, "relay")
        from . import durchsatz
        durchsatz.zaehlen(p.instanz, "rein", eintraege=len(j.get("eintraege") or []))
        p.relay_cursor = int(j.get("bis") or p.relay_cursor or 0)
        db.commit()
        if not j.get("mehr"):
            break
    return n


def _puls_weiter_ok(db: Session, p, d: dict | None) -> bool:
    from .details_netz import puls_weiter_ok
    from .stufe1 import beleg_pruefen
    return puls_weiter_ok(db, beleg_pruefen((d or {}).get("beleg"), p.schluessel))


def _vorgeprueft_anwenden(db: Session, p, k: str, d: dict) -> bool:
    """Wartende Details, die ohne Rohbeleg aufgehoben wurden (A19, Knoten mit Puls aus): Reihenfolge nach der damals
    geprueften Signierzeit, dann ohne Puls an die Session. Nie weiterreichen (kein Beleg mehr)."""
    from .modelle import FedFremdSession
    from .reihenfolge import pruefen as _reihe
    from .stufe2 import ERLAUBT_DETAILS, ohne_puls
    f = db.query(FedFremdSession).filter_by(session_uuid=k, partner_id=p.id).first()
    if f is None or not d.get("signiert") or not _reihe(db, p, "details", k, None, signiert=str(d["signiert"])):
        return False
    det = {x: v for x, v in (d.get("vorgeprueft") or {}).items() if x in ERLAUBT_DETAILS}
    f.details_json, f.stufe = json.dumps(ohne_puls(det)), 2
    return True


def _details_einspielen(db: Session, p, art: str, k: str, d: dict | None) -> bool:
    """Stufe 2 netzweit: Beleg der Heimat pruefen, Reihenfolge, an die (weitergereichte) Session haengen. False = verwerfen
    (dann auch nicht weiterreichen)."""
    from .details_netz import beleg_ok, details_aus_beleg, puls_weiter_ok
    from .modelle import FedFremdSession
    from .reihenfolge import pruefen as _reihe
    inhalt = beleg_ok((d or {}).get("beleg"), p.instanz, p.schluessel, art, k)
    if not inhalt:
        log.info("Relay: Details %s/%s ohne gueltigen Heimat-Beleg verworfen", p.instanz, k)
        return False
    f = db.query(FedFremdSession).filter_by(session_uuid=k, partner_id=p.id).first()
    if f is None:
        from .stufe2 import warten    # Session noch nicht da (verdichtetes Log): warten, angewandt + weitergereicht,
        if art == "details" and not puls_weiter_ok(db, inhalt):
            # A19 (01.12.2026): Puls aus — nicht den rohen Beleg mit Puls aufheben, sondern die schon gepruefte Fassung
            # ohne Puls (+ Signierzeit fuer die Reihenfolge); angewandt wird sie ohne Weiterreichen (_vorgeprueft_anwenden)
            warten(db, p, k, "relay", art, {"vorgeprueft": details_aus_beleg(inhalt), "signiert": inhalt.get("signiert")})
            return False
        warten(db, p, k, "relay", art, d if art == "details" else None)   # sobald sie ankommt
        return False
    if not _reihe(db, p, art, k, d):
        return False                  # aelter oder schon bekannt
    if art == "details":
        f.details_json, f.stufe = json.dumps(details_aus_beleg(inhalt)), 2
    else:
        if f.details_json:
            from .ereignisse import melden
            melden(db, "rueckruf.details", {"heimat": p.instanz, "session_uuid": k})
        f.details_json, f.stufe = None, 1
    return True
