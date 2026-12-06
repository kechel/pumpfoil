"""Stufe 5 neu: Zwillinge (Jan 11.11.2026).

STAND 01.12.2026 (Jan: „das layout und die node-konfiguration raus aus dem spiegel … die koennen auch jeweils andere
mesh-partner haben"; Zwilling-Ankuendigung auch raus): Punkte 1 (Partnerliste) und 2 (Ankuendigung) unten gibt es NICHT
mehr — jeder Zwilling hat seine eigenen Partner, die Endpunkte sagen ab. Geblieben: Punkt 3 (Nutzer, Sessions, Konto-
Block gegenseitig, stufe4/stufe5) und die Uebernahme im Ernstfall. Aeltere Vertreter-Eintraege (vertritt_id) bleiben,
wie sie sind; neue entstehen nicht mehr.

„Zwei EIGENSTAENDIGE Knoten (eigene Adresse, eigener Schluessel, beide mit eigenen Nutzern), die sich gegenseitig ALLES
spiegeln … beide zeigen dieselben Zahlen und Ansichten, und jeder ist allein voll funktionsfaehig als Ersatz. Dazu
Vertrauensstufen und Verknuepfungen der Partner mit uebernehmen und direkt mit ihnen sprechen koennen."

Umsetzung ohne Weiterreichen (kein Ping-Pong, keine Herkunfts-Buchfuehrung je Eintrag): jeder Zwilling spricht mit
ALLEN Partnern des Paares SELBST.
  1. Partnerliste: jeder Zwilling schickt dem anderen seine Partner (Instanz, Adressen, Schluessel, stufe_max,
     Interaktionen). Der Empfaenger legt fehlende als eigene Partner an, `ueber_zwilling=<absender>` (Admin sieht die
     Herkunft). Entfernt das Original einen Partner, schaltet der Zwilling ihn ab.
  2. Ankuendigung: jeder Zwilling sagt seinen Partnern signiert „<instanz> ist mein Zwilling". Der Partner legt ihn
     mit DENSELBEN Einstellungen an wie das Original (`vertritt_id`) — ohne Aufnahmeantrag, weil gleicher Betreiber —
     und gleicht sie bei jedem Lauf nach (stufe_max, Interaktionen, aktiv). Nutzer-Freigaben (Stufe 2–4) fuer das
     Original gelten fuer den Vertreter mit (`mit_vertretern`), in der Freigaben-Liste steht nur das Original.
  3. Nutzer, Sessions, Auftritt: wie bisher stufe4/stufe5 (alle eigenen Nutzer an den Zwilling, beide Richtungen).
Folge: beide holen dieselben Partner-Daten direkt -> gleiche Zahlen; faellt einer aus, hat der andere alle Partner.

Zwilling = aktiver Partner mit eigener_betreiber (Admin › Partner bzw. `fed.py partner-eigen <instanz> an`).
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from .modelle import FedPartner

log = logging.getLogger(__name__)


def zwillinge(db: Session) -> list[FedPartner]:
    return (db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.eigener_betreiber.is_(True),
                                        FedPartner.vertritt_id.is_(None), FedPartner.nur_relay.isnot(True)).all())


def mit_vertretern(db: Session, p: FedPartner) -> list[FedPartner]:
    """Der Partner selbst und die Zwillinge, die er uns angekuendigt hat (gleiche Freigaben)."""
    return [p] + db.query(FedPartner).filter(FedPartner.vertritt_id == p.id, FedPartner.aktiv.is_(True)).all()


def vertreter_ids(db: Session) -> dict[int, list[int]]:
    """Original-ID -> IDs seiner aktiven Vertreter."""
    out: dict[int, list[int]] = {}
    for q in db.query(FedPartner).filter(FedPartner.vertritt_id.isnot(None), FedPartner.aktiv.is_(True)):
        out.setdefault(q.vertritt_id, []).append(q.id)
    return out


def freigabe_partner_id(p: FedPartner) -> int:
    """Fuer Freigaben zaehlt beim Vertreter das Original."""
    return p.vertritt_id or p.id


def vertreter_angleichen(db: Session) -> int:
    """Vertreter uebernehmen die Einstellungen des Originals (der Betreiber stellt nur das Original ein)."""
    n = 0
    for q in db.query(FedPartner).filter(FedPartner.vertritt_id.isnot(None)):
        o = db.get(FedPartner, q.vertritt_id)
        if o is None:
            continue
        # Ein noch nicht bestaetigter Zwilling (S1) bleibt aus, egal was das Original macht
        soll = (o.stufe_max, bool(o.interaktionen), bool(o.aktiv) and q.zwilling_wartet_seit is None)
        if (q.stufe_max, bool(q.interaktionen), bool(q.aktiv)) != soll:
            q.stufe_max, q.interaktionen, q.aktiv = soll
            n += 1
    if n:
        db.commit()
    return n


# ------------------------------------------------------------------ Empfang (api.py ruft das auf)
def bestaetigen(db: Session, inst: str, ja: bool, admin_id: int) -> dict:
    """Admin bestaetigt bzw. lehnt einen angekuendigten Zwilling ab (S1)."""
    from fastapi import HTTPException
    q = db.query(FedPartner).filter_by(instanz=inst.lower()).first()
    if q is None or q.vertritt_id is None or q.zwilling_wartet_seit is None:
        raise HTTPException(404, "kein wartender Zwilling")
    o = db.get(FedPartner, q.vertritt_id)
    if not ja:
        db.delete(q)
        db.commit()
        log.info("zwilling: %s abgelehnt (admin %s)", inst, admin_id)
        return {"instanz": inst, "abgelehnt": True}
    q.zwilling_wartet_seit = None
    q.aktiv = bool(o and o.aktiv)
    db.commit()
    log.info("zwilling: %s bestaetigt (admin %s, vertritt %s)", inst, admin_id, o.instanz if o else None)
    return {"instanz": inst, "aktiv": q.aktiv}


def wirkung(db: Session, q: FedPartner) -> dict[int, int]:
    """Wie viele Fahrer-Freigaben (je Stufe) mit der Bestaetigung auch fuer diesen Zwilling gelten wuerden."""
    from sqlalchemy import func
    from .modelle import FedFreigabe
    return {int(s): int(n) for s, n in db.query(FedFreigabe.stufe, func.count()).filter(
        FedFreigabe.partner_id == q.vertritt_id, FedFreigabe.stufe >= 2).group_by(FedFreigabe.stufe)}


# ------------------------------------------------------------------ Konto-Block (Uhren, Verknuepfungen, DMs) — nur an Zwillinge
# Jan 11.11.2026: „Kontoverknuepfungen + gepaarte Uhren … nur S5 … PASSIV". Der Block liegt beim Zwilling nur als Datei
# im Spiegel (stufe4.ablegen), es wird NICHTS in die Live-Tabellen geschrieben: kein Abruf bei Polar & Co. (Refresh-Tokens
# rotieren, zwei Abrufer machten sich gegenseitig ungueltig), keine Uhr meldet sich dort an. Erst `uebernehmen` (fed.py
# zwilling-uebernehmen) setzt alles aktiv — gleiche Domain nach DNS-Umstellung, gleiche App-Registrierungen.
KONTO_BLOCK = "_zwilling"
DM_MAX = 500


def _link_klassen():
    from .. import models
    return {n: getattr(models, c) for n, c in (("polar", "PolarLink"), ("coros", "CorosLink"), ("coros_mcp", "CorosMcpLink"),
                                               ("garmin", "GarminLink"), ("suunto", "SuuntoLink"), ("strava", "StravaLink"))
            if hasattr(models, c)}


def _zeile(obj, ohne=("id", "user_id")) -> dict:
    from datetime import date, datetime as _dt
    out = {}
    for c in obj.__table__.columns:
        if c.name in ohne:
            continue
        v = getattr(obj, c.key)
        out[c.name] = v.isoformat() if isinstance(v, (_dt, date)) else v
    return out


def konto_block(db: Session, u) -> dict:
    from .. import models
    geraete = [_zeile(d, ohne=("id", "user_id", "last_seen_at")) for d in
               db.query(models.DeviceToken).filter_by(user_id=u.id).order_by(models.DeviceToken.id)]
    links = {}
    for name, K in _link_klassen().items():
        z = db.query(K).filter_by(user_id=u.id).first()
        if z is not None:
            links[name] = _zeile(z)
    dms = [{"scope": m.scope, "text": m.text, "created_at": m.created_at.isoformat(), "hidden": bool(m.hidden)}
           for m in db.query(models.ChatMessage).filter(models.ChatMessage.user_id == u.id,
                                                        models.ChatMessage.scope.like("dm:%"))
           .order_by(models.ChatMessage.id.desc()).limit(DM_MAX)]
    from .zwilling_teams import teams_block      # Baustein (3), 12.11.2026: Teams + Team-Events reisen mit
    return {"art": "zwilling", "geraete": geraete, "links": links, "dms": dms[::-1], "teams": teams_block(db, u)}


def _setzen(obj, werte: dict) -> None:
    from datetime import datetime as _dt
    from sqlalchemy import DateTime
    for c in obj.__table__.columns:
        if c.name in werte and c.name not in ("id", "user_id"):
            v = werte[c.name]
            if v is not None and isinstance(c.type, DateTime) and isinstance(v, str):
                v = _dt.fromisoformat(v)
            setattr(obj, c.key, v)


def konto_wiederherstellen(db: Session, user, blk: dict) -> dict:
    """Uhren + Verknuepfungen eines uebernommenen Nutzers aktiv setzen (DMs macht `uebernehmen` gesammelt, sie brauchen
    die neue ID beider Seiten)."""
    from sqlalchemy.exc import IntegrityError
    from .. import models
    n = {"geraete": 0, "links": 0, "uebersprungen": 0}
    for g in blk.get("geraete") or []:
        if not g.get("token") or db.query(models.DeviceToken.id).filter_by(token=g["token"]).first():
            n["uebersprungen"] += 1
            continue
        d = models.DeviceToken(user_id=user.id)
        _setzen(d, g)
        db.add(d)
        n["geraete"] += 1
    klassen = _link_klassen()
    for name, werte in (blk.get("links") or {}).items():
        K = klassen.get(name)
        if K is None or db.query(K).filter_by(user_id=user.id).first() is not None:
            n["uebersprungen"] += 1
            continue
        z = K(user_id=user.id)
        _setzen(z, werte)
        db.add(z)
        try:
            db.flush()
            n["links"] += 1
        except IntegrityError:
            db.rollback()
            n["uebersprungen"] += 1
    db.commit()
    return n


def uebernehmen(db: Session, instanz: str, analysen_abwarten_s: float = 0) -> dict:
    """Ernstfall: der Zwilling `instanz` ist weg, wir uebernehmen ALLE seine Nutzer aus dem Spiegel — Konten (gleiche
    Zugangsdaten), Sessions + Fotos (stufe4.uebernehmen), Uhren + Verknuepfungen (aktiv), DMs (IDs umgeschrieben).
    Danach DNS des Zwillings auf uns zeigen lassen; Uhren und Apps laden dann weiter (gleiche Domain)."""
    from .. import models
    from . import anmeldung, stufe4
    from .modelle import FedFremdNutzer, FedSpiegelEin, FedSpiegelKonto
    z = db.query(FedPartner).filter_by(instanz=instanz.lower()).first()
    if z is None or not z.eigener_betreiber:
        raise ValueError(f"{instanz} ist kein Zwilling (eigener Betreiber)")
    erg = {"nutzer": 0, "schon_da": 0, "sessions": 0, "fotos": 0, "geraete": 0, "links": 0, "dms": 0, "fehler": []}
    idmap: dict[str, int] = {}
    for k in db.query(FedSpiegelKonto).filter_by(partner_id=z.id).all():
        rid = k.remote_user                     # nach einem rollback nicht mehr vom Objekt lesen (laedt neu)
        try:
            vorhanden = db.query(models.User).filter(models.User.email == k.email).first()
            if vorhanden is not None and not db.query(FedFremdNutzer).filter_by(user_id=vorhanden.id, partner_id=z.id).first():
                idmap[k.remote_user] = vorhanden.id
                erg["schon_da"] += 1
                continue
            n = db.query(FedFremdNutzer).filter_by(partner_id=z.id, remote_id=k.remote_user).first()
            user = db.get(models.User, n.user_id) if n is not None and n.user_id else None
            if user is None:
                prof = (stufe4._lesen(z.id, k.remote_user, "_profil").get("zeile") or {})
                user = anmeldung.schatten_konto(db, z, k.remote_user, prof.get("display_name"), None, None)
                db.commit()
            r = stufe4.uebernehmen(db, user)
            erg["nutzer"] += 1
            erg["sessions"] += r.get("sessions", 0)
            erg["fotos"] += r.get("fotos", 0)
            idmap[k.remote_user] = user.id
            if db.query(FedSpiegelEin).filter_by(partner_id=z.id, remote_user=k.remote_user, block=KONTO_BLOCK).first():
                w = konto_wiederherstellen(db, user, stufe4._lesen(z.id, k.remote_user, KONTO_BLOCK))
                erg["geraete"] += w["geraete"]
                erg["links"] += w["links"]
        except Exception as exc:  # noqa: BLE001 — ein Nutzer darf die anderen nicht aufhalten
            db.rollback()
            erg["fehler"].append(f"{rid}: {exc}"[:200])
    # DMs: Scope dm:<a>-<b> mit den IDs des Zwillings -> neue IDs; nur wenn beide Seiten jetzt hier sind
    from datetime import datetime as _dt
    for remote, uid in idmap.items():
        try:
            blk = stufe4._lesen(z.id, remote, KONTO_BLOCK)
        except Exception:  # noqa: BLE001
            continue
        for m in blk.get("dms") or []:
            try:
                a, b = m["scope"][3:].split("-")
            except ValueError:
                continue
            na, nb = idmap.get(a), idmap.get(b)
            if na is None or nb is None:
                continue
            sc = f"dm:{min(na, nb)}-{max(na, nb)}"
            t = _dt.fromisoformat(m["created_at"])
            if db.query(models.ChatMessage.id).filter_by(scope=sc, user_id=uid, created_at=t).first():
                continue
            db.add(models.ChatMessage(scope=sc, user_id=uid, text=m["text"], hidden=bool(m.get("hidden")), created_at=t))
            erg["dms"] += 1
    db.commit()
    # Teams + Team-Events (zwilling_teams.py): erst jetzt, wenn alle Konten eine neue ID haben
    from . import zwilling_teams
    bloecke = []
    for remote in idmap:
        try:
            bloecke.append(stufe4._lesen(z.id, remote, KONTO_BLOCK).get("teams") or [])
        except Exception:  # noqa: BLE001
            continue
    try:
        erg["teams"] = zwilling_teams.uebernehmen(db, z.instanz, bloecke, idmap)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        erg["fehler"].append(f"teams: {exc}"[:300])
    # Sessions sind erst nach der Analyse vollstaendig (Laeufe, Kennzahlen). Ein Skript muss warten, sonst endet der
    # Prozess mitten in der Warteschlange; im laufenden Dienst arbeitet der Arbeiter einfach weiter.
    from .stufe3 import analysen_abwarten
    erg["analysen_offen"] = analysen_abwarten(analysen_abwarten_s) if analysen_abwarten_s else None
    return erg
