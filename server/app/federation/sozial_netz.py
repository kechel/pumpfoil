"""Likes und Kommentare netzweit SYNCHRONISIERT (02.12.2026).

Jan, 02.12.2026: „warum wird das nicht einfach mit gesynct und dann lokal ganz normal angezeigt?" — bis dahin holte jeder
Knoten Likes/Kommentare einer Partner-Session live bei deren Heimat (sozial.weiterleiten); ueber Relay ging es gar nicht.
Jetzt reisen sie wie alles andere im Stand-Abgleich (stufe1.ausgeben: Stand je Schluessel, Aenderung -> Eintrag, weg ->
signierte Loeschmarke) und ueber das Relay (relay2, federationsweit), und jeder Knoten zeigt sie lokal mit dem normalen
Kommentar-Baustein (Chat-Raum `fed:<netz-kennung>`).

Arten (alle mit Beleg des Knotens, der sie ausgibt; Familien in reihenfolge.FAMILIE):
  * `kommentar_in` — Kommentar eines EIGENEN Fahrers an einer Session eines ANDEREN Knotens, Schluessel
    `<session>:<eigene Nachrichten-id>`. Nur mit netzweitem Ja des Verfassers (Jan 02.12.2026: ohne Ja wird nicht
    gesynct; Kommentieren an fremden Sessions setzt das Ja ohnehin voraus). Die Heimat der Session spielt ihn als
    Kommentar eines Gast-Kontos ein — mit IHREN Regeln (Hausrecht): Kommentare aus, Sperre zwischen Inhaber und
    Verfasser, gesperrtes Konto, Session nicht (mehr) im Netz -> nicht uebernommen.
  * `like_in` — Like eines eigenen Fahrers an einer Session eines anderen Knotens. Mit Ja: Schluessel
    `<session>:<konto-id>`, mit Name/Bild wie lokal. OHNE Ja (Jan 02.12.2026: „likes halte ich fuer unkritisch … auch
    wenn man nicht zugestimmt hat" — „anonym, nur als Zaehler"): seit 06.12.2026 je Session EIN Eintrag
    `<session>:anonym` mit `anonym: <Anzahl>` (Jan: „nur die gesamtanzahl … ohne zuordenbarkeit"; das fruehere Pseudonym
    je Fahrer war ueber Sessions verknuepfbar). Die Heimat traegt die Anzahl ueber verborgene Platz-Konten je Knoten
    (zaehlen in jeder Like-Zahl, nie in „Wer hat geliked") und summiert so je Session und Knoten.
  * `kommentar` — die Kommentare an den EIGENEN Sessions, wie die Heimat sie zeigt (lokale Verfasser mit Ja + die
    uebernommenen `kommentar_in`), Schluessel `<session>:<nachrichten-id>`. Was die Heimat loescht, ausblendet oder nicht
    mehr zeigt (Kommentare aus, Session raus, Verfasser widerruft), faellt aus ihrem Stand -> Loeschmarke ueberall.
    `ursprung` nennt den `kommentar_in`, aus dem ein Kommentar kam — der Knoten des Verfassers erkennt so seinen eigenen.
  * `meldung_in` (02.12.2026, Jan: „melden auch ueber das netzwerk nicht direkt") — Meldung eines eigenen Fahrers an
    einer Session eines anderen Knotens bzw. an einem Kommentar dort, IMMER pseudonym (sozial._melder, HMAC je Knoten):
    „sieht nicht nach Pumpfoil aus" (`<session>:np:<Pseudonym>`, mit Notiz), „unangemessen" (`<session>:un:<Pseudonym>`),
    Kommentar melden (`<session>:k<Nachrichten-id der Heimat>:<Pseudonym>`). Geht auch OHNE netzweites Ja (Moderation,
    kein Name — wie bisher „nicht Pumpfoil"); nicht mit Melde-Sperre, nie unter 16. Die Heimat wendet sie an wie lokale
    Meldungen ueber ein verborgenes technisches Konto je Pseudonym (wie anonyme Likes); faellt der Eintrag weg (Konto
    geloescht), nimmt sie die Meldung zurueck. Der Partner-Schalter „Likes & Kommentare" sperrt Meldungen nicht.
Zahlen (like_count/comment_count) bleiben im Session-Eintrag der Heimat (stufe1._zahlen_dazu).
Unter 16 / Widerspruch (jugend.ist_jung): nichts verlaesst den Knoten, auch kein anonymer Like.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base
from . import kennung, konfig

log = logging.getLogger(__name__)

ARTEN = ("kommentar", "loeschung_kommentar", "kommentar_in", "loeschung_kommentar_in", "like_in", "loeschung_like_in",
         "meldung_in", "loeschung_meldung_in")
MELDE_ARTEN = {"np": "nicht_pumpfoil", "un": "unangemessen"}
SCOPE = "fed:"                       # Chat-Raum einer Partner-Session: fed:<netz-kennung>
PUSH_FRISCH = timedelta(hours=1)     # Push an den Inhaber nur fuer frische Kommentare (nicht beim Vollabgleich)


class FedKommentar(Base):
    """Zuordnung Netz-Eintrag <-> lokale Chat-Nachricht. art: `eingang` (wir sind Heimat, Kommentar kam als kommentar_in),
    `spiegel` (Kopie eines fremden Kommentars an einer Partner-Session), `eigen` (die Heimat bestaetigt unseren eigenen)."""
    __tablename__ = "fed_kommentar"
    __table_args__ = (UniqueConstraint("herkunft", "art", "schluessel", name="uq_fed_kommentar"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    herkunft: Mapped[str] = mapped_column(String(253))
    art: Mapped[str] = mapped_column(String(12))
    schluessel: Mapped[str] = mapped_column(String(80))
    chat_message_id: Mapped[int] = mapped_column(Integer, index=True)


class FedLike(Base):
    """Like eines EIGENEN Fahrers an einer Partner-Session (die Session liegt nicht hier, deshalb nicht session_likes)."""
    __tablename__ = "fed_like"
    __table_args__ = (UniqueConstraint("user_id", "session_uuid", name="uq_fed_like"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_uuid: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


ANON = "anonym"          # Schluessel-Teil fuer die Anzahl der Likes ohne Ja je Session (like_in)
ANON_MAX = 10000


class FedLikeEingang(Base):
    """Bei der Heimat: welcher session_likes-Eintrag aus welchem like_in kam (zum Zuruecknehmen)."""
    __tablename__ = "fed_like_eingang"
    __table_args__ = (UniqueConstraint("herkunft", "schluessel", name="uq_fed_like_eingang"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    herkunft: Mapped[str] = mapped_column(String(253))
    schluessel: Mapped[str] = mapped_column(String(80))
    session_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer)


class FedMeldung(Base):
    """Meldung eines EIGENEN Fahrers an einer Partner-Session („np" nicht Pumpfoil, „un" unangemessen). Kommentar-Meldungen
    brauchen keine eigene Tabelle: sie sind die lokalen chat_reports an gespiegelten Kommentaren (fed_kommentar spiegel)."""
    __tablename__ = "fed_meldung"
    __table_args__ = (UniqueConstraint("user_id", "session_uuid", "art", name="uq_fed_meldung"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_uuid: Mapped[str] = mapped_column(String(64), index=True)
    art: Mapped[str] = mapped_column(String(4))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FedMeldungEingang(Base):
    """Bei der Heimat: was aus welchem meldung_in angewendet wurde (zum Zuruecknehmen)."""
    __tablename__ = "fed_meldung_eingang"
    __table_args__ = (UniqueConstraint("herkunft", "schluessel", name="uq_fed_meldung_eingang"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    herkunft: Mapped[str] = mapped_column(String(253))
    schluessel: Mapped[str] = mapped_column(String(80))
    session_id: Mapped[int] = mapped_column(Integer, index=True)
    message_id: Mapped[int | None] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(Integer)


# ------------------------------------------------------------------ Hilfen
def scope_fuer(uuid: str) -> str:
    return SCOPE + uuid


def uuid_aus_scope(scope: str | None) -> str | None:
    return scope[len(SCOPE):] if scope and scope.startswith(SCOPE) else None


def _session_teil(k: str) -> str:
    return (k or "").split(":", 1)[0]


def _zeit(t) -> str | None:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds") if t else None


def _dt(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _gaeste(db: Session) -> dict[int, tuple]:
    """user_id -> (Heimat-Instanz, remote_id, Name, Bild) aller Gast-/Schattenkonten."""
    from .modelle import FedFremdNutzer, FedPartner
    return {n.user_id: (p.instanz, n.remote_id, n.display_name, n.avatar_url)
            for n, p in db.query(FedFremdNutzer, FedPartner).join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id)
            .filter(FedFremdNutzer.user_id.isnot(None))}


def _anon_mail(herkunft: str, pseudonym: str) -> str:
    from .anmeldung import GAST_DOMAIN
    return f"anon-{hashlib.sha256(f'{herkunft}|{pseudonym}'.encode()).hexdigest()[:24]}@{GAST_DOMAIN}"


def _anon_konto(db: Session, herkunft: str, pseudonym: str) -> models.User:
    """Technisches, verborgenes Konto ohne Namen/Bild fuer einen anonymen Netz-Like: zaehlt in jeder Like-Zahl mit, steht
    in keiner Liste (verborgene Konten fehlen in „Wer hat geliked", Community, Suche)."""
    mail = _anon_mail(herkunft, pseudonym)
    u = db.query(models.User).filter_by(email=mail).first()
    if u is None:
        u = models.User(email=mail, password_hash="!", display_name=None, hidden=True)
        db.add(u)
        db.flush()
    return u


# ------------------------------------------------------------------ Stand (stufe1.ausgeben)
def _fremd_scope_nachrichten(db: Session):
    M = models.ChatMessage
    return db.query(M).filter(M.scope.like(SCOPE + "%"), M.hidden.isnot(True))


def kommentar_in_stand(db: Session) -> dict[str, dict]:
    """Eigene Fahrer -> Kommentare an Partner-Sessions (nur mit Ja, nie Gaeste, nie unter 16)."""
    from .jugend import ist_jung
    from .relay2 import zustimmung
    from .stufe1 import _abs
    spiegel = {i for (i,) in db.query(FedKommentar.chat_message_id).filter(FedKommentar.art == "spiegel")}
    heimat_k = {i: (h, k) for i, h, k in db.query(FedKommentar.chat_message_id, FedKommentar.herkunft, FedKommentar.schluessel)
                .filter(FedKommentar.art.in_(("spiegel", "eigen")))}
    gaeste = _gaeste(db)
    out: dict[str, dict] = {}
    for m in _fremd_scope_nachrichten(db):
        if m.id in spiegel or m.user_id in gaeste:
            continue
        u = db.get(models.User, m.user_id)
        if u is None or u.hidden or u.blocked or ist_jung(u) or zustimmung(u) is not True:
            continue
        uuid = uuid_aus_scope(m.scope)
        antwort = heimat_k.get(m.reply_to_id)
        out[f"{uuid}:{m.id}"] = {"session": uuid, "nutzer": kennung.fahrer(u.id), "name": u.display_name or "Foiler",
                                 "avatar": _abs(u.avatar_url), "text": (m.text or "")[:2000],
                                 "antwort_auf": antwort[1] if antwort else None, "zeit": _zeit(m.created_at)}
    return out


def like_in_stand(db: Session) -> dict[str, dict]:
    """Eigene Fahrer -> Likes an Partner-Sessions. Mit Ja mit Name, ohne Ja nur als Anzahl je Session (`<session>:anonym`)."""
    from .jugend import ist_jung
    from .relay2 import zustimmung
    from .stufe1 import _abs
    out: dict[str, dict] = {}
    anon: dict[str, int] = {}
    for fl, u in db.query(FedLike, models.User).join(models.User, models.User.id == FedLike.user_id):
        if u.hidden or u.blocked or ist_jung(u):
            continue
        if zustimmung(u) is True:
            fk = kennung.fahrer(u.id)
            out[f"{fl.session_uuid}:{fk}"] = {"session": fl.session_uuid, "nutzer": fk,
                                              "name": u.display_name or "Foiler", "avatar": _abs(u.avatar_url)}
        else:
            anon[fl.session_uuid] = anon.get(fl.session_uuid, 0) + 1
    # Ohne Ja (Jan 06.12.2026: „keine Kennung"): je Session EIN Eintrag mit der Anzahl, kein Pseudonym je Fahrer — ein
    # stabiles Pseudonym waere ueber Sessions hinweg verknuepfbar. Die Heimat summiert je Session und Knoten.
    for uuid, n in anon.items():
        out[f"{uuid}:{ANON}"] = {"session": uuid, "anonym": n}
    return out


def _darf_melden(u: models.User | None) -> bool:
    from .jugend import ist_jung
    return u is not None and not u.hidden and not u.blocked and not getattr(u, "flag_blocked", False) and not ist_jung(u)


def meldung_in_stand(db: Session) -> dict[str, dict]:
    """Eigene Fahrer -> Meldungen an Partner-Sessions und deren Kommentaren, nur pseudonym (auch ohne Ja)."""
    from .sozial import _melder
    gaeste = _gaeste(db)
    out: dict[str, dict] = {}
    for fm, u in db.query(FedMeldung, models.User).join(models.User, models.User.id == FedMeldung.user_id):
        if u.id in gaeste or fm.art not in MELDE_ARTEN or not _darf_melden(u):
            continue
        d = {"session": fm.session_uuid, "art": MELDE_ARTEN[fm.art]}
        if fm.art == "np" and fm.note:
            d["note"] = fm.note[:500]
        out[f"{fm.session_uuid}:{fm.art}:{_melder(u)['id']}"] = d
    R = models.ChatReport
    for r, z in (db.query(R, FedKommentar).join(FedKommentar, FedKommentar.chat_message_id == R.message_id)
                 .filter(FedKommentar.art == "spiegel")):
        u = db.get(models.User, r.user_id)
        if u is None or u.id in gaeste or not _darf_melden(u):
            continue
        uuid, _, mid = z.schluessel.partition(":")
        if not mid.isdigit():
            continue
        out[f"{uuid}:k{mid}:{_melder(u)['id']}"] = {"session": uuid, "art": "kommentar", "kommentar": z.schluessel}
    return out


def kommentar_stand(db: Session) -> dict[str, dict]:
    """Kommentare an den EIGENEN Sessions, wie diese Heimat sie zeigt — nur Sessions im Netz, nur sichtbare Kommentare,
    nur Verfasser mit Ja (lokal) bzw. Gaeste (kamen als kommentar_in, also mit Ja ihrer Heimat)."""
    from .. import kommentare
    from . import kennung
    from .jugend import ist_jung
    from .relay2 import zustimmung
    from .stufe1 import _abs, sichtbar
    M = models.ChatMessage
    gaeste = _gaeste(db)
    ursprung = {i: (h, k) for i, h, k in db.query(FedKommentar.chat_message_id, FedKommentar.herkunft, FedKommentar.schluessel)
                .filter(FedKommentar.art == "eingang")}
    ok_session: dict[int, bool] = {}
    zeilen = db.query(M).filter(M.scope.like(kommentare.PRAEFIX + "%"), M.hidden.isnot(True)).all()
    behalten: dict[int, M] = {}
    for m in zeilen:
        sid = kommentare.session_id(m.scope)
        if sid is None:
            continue
        if sid not in ok_session:
            s = db.get(models.Session, sid)
            ok_session[sid] = bool(s is not None and not s.deleted and not kommentare.aus(s.user) and sichtbar(db, sid))
        if not ok_session[sid]:
            continue
        u = db.get(models.User, m.user_id)
        if u is None or u.hidden or u.blocked:
            continue
        if u.id not in gaeste and (ist_jung(u) or zustimmung(u) is not True):
            continue
        behalten[m.id] = m
    out: dict[str, dict] = {}
    for m in behalten.values():
        sid = kommentare.session_id(m.scope)
        uuid = kennung.netz(sid)
        u = db.get(models.User, m.user_id)
        if u.id in gaeste:
            h, rid, name, av = gaeste[u.id]
            autor = {"heimat": h, "id": rid, "name": name or u.display_name, "avatar": _abs(av)}
        else:
            autor = {"heimat": konfig.instanz(), "id": kennung.fahrer(u.id), "name": u.display_name or "Foiler",
                     "avatar": _abs(u.avatar_url)}
        d = {"session": uuid, "autor": autor, "text": (m.text or "")[:2000], "zeit": _zeit(m.created_at),
             "antwort_auf": f"{uuid}:{m.reply_to_id}" if m.reply_to_id in behalten else None}
        if m.id in ursprung:
            d["ursprung"] = {"heimat": ursprung[m.id][0], "schluessel": ursprung[m.id][1]}
        out[f"{uuid}:{m.id}"] = d
    return out


# ------------------------------------------------------------------ Einspielen (stufe1.einspielen / relay2)
def _aus(p) -> bool:
    """Schalter „Likes & Kommentare" je DIREKTEM Partner (Admin › Partner, Vorgabe an). Relay-Herkuenfte haben ihn nicht
    (dort gilt nur Blockieren = aktiv aus, relay2._relay_herkunft)."""
    return p is not None and not getattr(p, "nur_relay", False) and p.interaktionen is False


def einspielen(db: Session, p, art: str, k: str, d: dict | None) -> None:
    """p = Herkunft des Eintrags (direkter Partner oder Relay-Herkunft); Beleg ist schon geprueft. Loeschmarken wirken
    immer; Neues von einem Partner mit „Likes & Kommentare" aus nicht."""
    weg = art.startswith("loeschung_")
    basis = art.replace("loeschung_", "")
    if basis == "meldung_in":                         # Moderation: kein Partner-Schalter, keine Einwilligung
        _meldung_in(db, p, k, None if weg else d)
        return
    if not weg and _aus(p):
        return
    if basis == "kommentar_in":
        _kommentar_in(db, p, k, None if weg else d)
    elif basis == "like_in":
        _like_in(db, p, k, None if weg else d)
    elif basis == "kommentar":
        _kommentar(db, p, k, None if weg else d)


def _lokale_session(db: Session, uuid: str):
    from . import kennung
    s = kennung.lokal_session(db, uuid)
    return s if s is not None and not s.deleted else None


def _kommentar_in(db: Session, p, k: str, d: dict | None) -> None:
    from .. import kommentare
    from ..api import chat
    from .anmeldung import schatten_konto
    from .stufe1 import sichtbar
    s = _lokale_session(db, _session_teil(k))
    if s is None:
        return                                        # nicht unsere Session: nur weiterreichen (Relay)
    z = db.query(FedKommentar).filter_by(herkunft=p.instanz, art="eingang", schluessel=k).first()
    if d is None:                                     # Verfasser hat geloescht / widerrufen
        if z is not None:
            m = db.get(models.ChatMessage, z.chat_message_id)
            if m is not None:
                db.delete(m)
            db.delete(z)
        return
    gast = schatten_konto(db, p, str(d.get("nutzer") or "")[:40], d.get("name"), None, d.get("avatar"))
    db.flush()
    text = str(d.get("text") or "").strip()[:2000]
    if not text or gast.blocked or gast.chat_readonly:
        return
    if not sichtbar(db, s.id, p) or kommentare.aus(s.user) or chat._blocked_between(db, gast.id, s.user_id):
        return                                        # Hausrecht der Heimat: nicht uebernehmen
    if z is not None:
        m = db.get(models.ChatMessage, z.chat_message_id)
        if m is not None and m.text != text:
            m.text = text                             # Bearbeitung des Verfassers
        return
    antwort = None
    a = str(d.get("antwort_auf") or "")
    if a and _session_teil(a) == _session_teil(k):
        try:
            o = db.get(models.ChatMessage, int(a.split(":", 1)[1]))
        except (ValueError, IndexError):
            o = None
        if o is not None and o.scope == kommentare.scope(s.id):
            antwort = o.id
    m = models.ChatMessage(scope=kommentare.scope(s.id), user_id=gast.id, text=text, reply_to_id=antwort,
                           created_at=_dt(d.get("zeit")) or datetime.now(timezone.utc))
    db.add(m)
    db.flush()
    db.add(FedKommentar(herkunft=p.instanz, art="eingang", schluessel=k, chat_message_id=m.id))
    if m.created_at >= datetime.now(timezone.utc) - PUSH_FRISCH:
        try:
            chat._kommentar_push(db, m, gast, s)       # wie lokal: Push an den Inhaber (abschaltbar „comment")
        except Exception:  # noqa: BLE001 — ein Push darf das Einspielen nicht kippen
            log.warning("Netz-Kommentar: Push fehlgeschlagen", exc_info=True)


def _anon_anzahl(db: Session, p, k: str, s, n: int) -> None:
    """`<session>:anonym` = Anzahl der Likes ohne Ja von diesem Knoten an dieser Session. Getragen von verborgenen
    Platz-Konten je Knoten (anon 1..n, nur hier bekannt, reisen nie) — so zaehlt jede Like-Zahl sie mit, ohne dass
    „Wer hat geliked" sie zeigt. Ueberzaehlige Plaetze gehen weg, fehlende kommen dazu."""
    alt = {z.schluessel: z for z in db.query(FedLikeEingang).filter(FedLikeEingang.herkunft == p.instanz,
                                                                      FedLikeEingang.schluessel.like(f"{k}#%"))}
    soll = {f"{k}#{i}" for i in range(1, n + 1)}
    for sk, z in alt.items():
        if sk not in soll:
            db.query(models.SessionLike).filter_by(user_id=z.user_id, session_id=z.session_id).delete(synchronize_session=False)
            db.delete(z)
    for i in range(1, n + 1):
        sk = f"{k}#{i}"
        if sk in alt:
            continue
        u = _anon_konto(db, p.instanz, f"platz-{i}")
        if not db.query(models.SessionLike.id).filter_by(user_id=u.id, session_id=s.id).first():
            db.add(models.SessionLike(user_id=u.id, session_id=s.id))
        db.add(FedLikeEingang(herkunft=p.instanz, schluessel=sk, session_id=s.id, user_id=u.id))


def _like_in(db: Session, p, k: str, d: dict | None) -> None:
    from .anmeldung import schatten_konto
    from .stufe1 import sichtbar
    s = _lokale_session(db, _session_teil(k))
    if s is None:
        return
    if k.endswith(":" + ANON):                        # Anzahl ohne Ja (06.12.2026)
        n = d.get("anonym") if isinstance(d, dict) else 0
        n = n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= ANON_MAX else 0
        if n and not sichtbar(db, s.id, p):
            n = 0
        _anon_anzahl(db, p, k, s, n)
        return
    z = db.query(FedLikeEingang).filter_by(herkunft=p.instanz, schluessel=k).first()
    if d is None:
        if z is not None:
            db.query(models.SessionLike).filter_by(user_id=z.user_id, session_id=z.session_id).delete(synchronize_session=False)
            db.delete(z)
        return
    if z is not None or not sichtbar(db, s.id, p):
        return
    if d.get("anonym"):                               # alte Form (Pseudonym je Fahrer, bis 06.12.2026)
        u = _anon_konto(db, p.instanz, k.split(":", 1)[1] if ":" in k else k)
    else:
        u = schatten_konto(db, p, str(d.get("nutzer") or "")[:40], d.get("name"), None, d.get("avatar"))
        db.flush()
        if u.blocked:
            return
    if not db.query(models.SessionLike.id).filter_by(user_id=u.id, session_id=s.id).first():
        db.add(models.SessionLike(user_id=u.id, session_id=s.id))
    db.add(FedLikeEingang(herkunft=p.instanz, schluessel=k, session_id=s.id, user_id=u.id))


def _meldung_in(db: Session, p, k: str, d: dict | None) -> None:
    from .. import kommentare
    from ..api import chat, community
    from ..api.sessions import FlagIn, flag_not_pumpfoil
    from fastapi import HTTPException
    from .stufe1 import sichtbar
    teile = (k or "").split(":")
    if len(teile) != 3:
        return
    uuid, code, pseudo = teile
    s = _lokale_session(db, uuid)
    if s is None:
        return                                        # nicht unsere Session: nur weiterreichen (Relay)
    z = db.query(FedMeldungEingang).filter_by(herkunft=p.instanz, schluessel=k).first()
    if d is None:                                     # zurueckgenommen (Konto weg, Melde-Sperre, …)
        if z is None:
            return
        if code == "un" and db.query(models.SessionVote.id).filter_by(user_id=z.user_id, session_id=z.session_id,
                                                                      kind="inappropriate").first():
            community.toggle_vote(z.session_id, kind="inappropriate", user=db.get(models.User, z.user_id), db=db)
        elif code in ("np", "un"):
            # „un" wirkt seit 24.12.2026 wie „np" (community.toggle_vote): beide teilen sich EINE Meldung — sie faellt erst,
            # wenn auch die andere Kennung dieses Melders zurueckgenommen ist
            andere = f"{uuid}:{'un' if code == 'np' else 'np'}:{pseudo}"
            if db.query(FedMeldungEingang.id).filter_by(herkunft=p.instanz, schluessel=andere).first() is None:
                db.query(models.SessionFlag).filter_by(session_id=z.session_id, user_id=z.user_id).delete(synchronize_session=False)
        elif z.message_id:
            n = db.query(models.ChatReport).filter_by(message_id=z.message_id, user_id=z.user_id).delete(synchronize_session=False)
            m = db.get(models.ChatMessage, z.message_id)
            if n and m is not None and (m.report_count or 0) > 0:
                m.report_count -= 1                   # ausgeblendet bleibt sie — das entscheidet die Moderation
        db.delete(z)
        return
    if z is not None:
        return
    # Nur Sessions im Netz — oder solche, die gerade WEGEN einer Meldung ausgeblendet sind: weitere Meldungen muessen
    # moeglich bleiben wie lokal (community.toggle_vote, R2-G6), sonst haengt die Wirkung an der Reihenfolge
    if not sichtbar(db, s.id, p) and not (s.flagged or s.needs_classification):
        return
    melder = _anon_konto(db, p.instanz, pseudo)
    if melder.blocked or getattr(melder, "flag_blocked", False):
        return                                        # Heimat hat diesem Melder das Melden entzogen
    mid = None
    try:
        if code == "np":
            note = (d or {}).get("note")
            flag_not_pumpfoil(s.id, FlagIn(note=str(note)[:500] if note else None), user=melder, db=db)
        elif code == "un":
            if not db.query(models.SessionVote.id).filter_by(user_id=melder.id, session_id=s.id, kind="inappropriate").first():
                community.toggle_vote(s.id, kind="inappropriate", user=melder, db=db)
        elif code.startswith("k") and code[1:].isdigit():
            m = db.get(models.ChatMessage, int(code[1:]))
            if m is None or m.scope != kommentare.scope(s.id):
                return                                # nur Kommentare DIESER Session
            mid = m.id
            if db.query(models.ChatReport.id).filter_by(message_id=m.id, user_id=melder.id).first() is None:
                db.add(models.ChatReport(message_id=m.id, user_id=melder.id))
                m.report_count = (m.report_count or 0) + 1
                if m.report_count >= chat.AUTOHIDE_REPORTS:
                    m.hidden = True
        else:
            return
    except HTTPException:
        return                                        # z. B. Sperre zwischen Inhaber und Melder: wirkt nicht
    db.add(FedMeldungEingang(herkunft=p.instanz, schluessel=k, session_id=s.id, message_id=mid, user_id=melder.id))


def _autor_konto(db: Session, p, a: dict) -> models.User | None:
    from .anmeldung import schatten_konto
    from .modelle import FedPartner
    h, rid = str(a.get("heimat") or "").lower(), str(a.get("id") or "")
    if not h or not rid:
        return None
    if h == konfig.instanz():
        try:
            return db.get(models.User, int(rid))
        except ValueError:
            return None
    hp = db.query(FedPartner).filter_by(instanz=h).first()
    if hp is None:                                    # Verfasser auf einem Knoten, den wir nicht kennen: unter der
        hp, rid = p, f"{h}/{rid}"                     # Heimat der Session fuehren (Konto je Verfasser bleibt eindeutig)
        if len(rid) > 40:
            rid = "h" + hashlib.sha256(rid.encode()).hexdigest()[:39]
    return schatten_konto(db, hp, rid[:40], a.get("name"), None, a.get("avatar"))


def _kommentar(db: Session, p, k: str, d: dict | None) -> None:
    from .modelle import FedFremdSession
    uuid = _session_teil(k)
    zz = db.query(FedKommentar).filter(FedKommentar.herkunft == p.instanz, FedKommentar.schluessel == k,
                                       FedKommentar.art.in_(("spiegel", "eigen"))).all()
    if d is None:                                     # Heimat zeigt ihn nicht mehr (Hausrecht, Widerruf, Session weg)
        for z in zz:
            m = db.get(models.ChatMessage, z.chat_message_id)
            if m is not None:
                if z.art == "spiegel":
                    db.delete(m)
                else:
                    m.hidden = True                   # eigener Kommentar, von der Heimat entfernt: hier ausblenden
            db.delete(z)
        return
    if not db.query(FedFremdSession.id).filter_by(session_uuid=uuid).first():
        return                                        # Session kennen wir nicht (Stichtag, nur Weiterreicher)
    scope = scope_fuer(uuid)
    u = d.get("ursprung") or {}
    if isinstance(u, dict) and str(u.get("heimat") or "").lower() == konfig.instanz():
        try:
            mid = int(str(u.get("schluessel") or "").split(":", 1)[1])
        except (ValueError, IndexError):
            return
        m = db.get(models.ChatMessage, mid)
        if m is not None and m.scope == scope and not zz:
            db.add(FedKommentar(herkunft=p.instanz, art="eigen", schluessel=k, chat_message_id=m.id))
        return
    text = str(d.get("text") or "").strip()[:2000]
    if not text:
        return
    antwort = None
    a = str(d.get("antwort_auf") or "")
    if a:
        za = db.query(FedKommentar).filter(FedKommentar.herkunft == p.instanz, FedKommentar.schluessel == a,
                                           FedKommentar.art.in_(("spiegel", "eigen"))).first()
        antwort = za.chat_message_id if za else None
    if zz:
        m = db.get(models.ChatMessage, zz[0].chat_message_id)
        if m is not None:
            m.text, m.reply_to_id = text, antwort
        return
    autor = _autor_konto(db, p, d.get("autor") or {})
    if autor is None:
        return
    db.flush()
    m = models.ChatMessage(scope=scope, user_id=autor.id, text=text, reply_to_id=antwort,
                           created_at=_dt(d.get("zeit")) or datetime.now(timezone.utc))
    db.add(m)
    db.flush()
    db.add(FedKommentar(herkunft=p.instanz, art="spiegel", schluessel=k, chat_message_id=m.id))


# ------------------------------------------------------------------ Lokale Seite (Chat-Raum fed:<uuid>, Like)
def _fremd_oder_404(db: Session, uuid: str | None):
    from fastapi import HTTPException
    from .modelle import FedFremdSession, FedPartner
    f = db.query(FedFremdSession).filter_by(session_uuid=uuid).first() if uuid else None
    if f is None:
        raise HTTPException(404, "Session nicht gefunden")
    from .sozial import _AUS_TEXT
    p = db.get(FedPartner, f.partner_id)
    if _aus(p):
        raise HTTPException(403, _AUS_TEXT(p))
    return f


def darf_kommentieren(db: Session, scope: str, user: models.User) -> None:
    """Vor dem Schreiben in fed:<uuid>: Session muss hier bekannt sein; Kommentieren ueber Servergrenzen nur mit Ja."""
    from fastapi import HTTPException
    from .jugend import interaktion_sperre
    f = _fremd_oder_404(db, uuid_aus_scope(scope))
    try:
        if json.loads(f.daten_json or "{}").get("kommentare_aus"):
            raise HTTPException(403, "Kommentare sind für diese Session abgeschaltet")
    except ValueError:
        pass
    if user.social_allowed is False:
        raise HTTPException(403, "social_disabled")
    interaktion_sperre(user)


def like_stand(db: Session, uuid: str, user: models.User | None) -> dict:
    """Like-Zahl (Heimat, Stufe 1) + eigener Like. Ist der eigene Like jünger als der letzte Stand der Heimat, zaehlt er
    schon mit (sonst sprang die Zahl nach dem Tippen zurueck, bis der Abgleich ihn zurueckbringt)."""
    from .modelle import FedFremdSession
    f = db.query(FedFremdSession).filter_by(session_uuid=uuid).first()
    try:
        n = int(json.loads(f.daten_json or "{}").get("like_count") or 0) if f else 0
    except (ValueError, TypeError):
        n = 0
    fl = db.query(FedLike).filter_by(user_id=user.id, session_uuid=uuid).first() if user else None
    if fl is not None and f is not None and f.aktualisiert_at and fl.created_at and fl.created_at > f.aktualisiert_at:
        n += 1
    un = bool(user and db.query(FedMeldung.id).filter(FedMeldung.user_id == user.id, FedMeldung.session_uuid == uuid,
                                                      FedMeldung.art.in_(("un", "np"))).first())
    return {"like_count": n, "liked": fl is not None, "my_inappropriate": un}


def like_umschalten(db: Session, uuid: str, user: models.User) -> dict:
    from fastapi import HTTPException
    from .jugend import sperre
    _fremd_oder_404(db, uuid)
    if user.social_allowed is False:
        raise HTTPException(403, "social_disabled")
    sperre(user)                                      # unter 16: nichts ueber Servergrenzen (auch kein anonymer Like)
    fl = db.query(FedLike).filter_by(user_id=user.id, session_uuid=uuid).first()
    if fl is None:
        db.add(FedLike(user_id=user.id, session_uuid=uuid))
    else:
        db.delete(fl)
    db.commit()                                       # der naechste Takt gibt den Stand aus (like_in_stand)
    return like_stand(db, uuid, user)


# ------------------------------------------------------------------ Melden (lokal speichern, netzweit im Takt)
def _melde_pruefung(db: Session, uuid: str, user: models.User):
    from fastapi import HTTPException
    from .jugend import sperre
    from .modelle import FedFremdSession
    f = db.query(FedFremdSession).filter_by(session_uuid=uuid).first()
    if f is None:
        raise HTTPException(404, "Session nicht gefunden")
    if getattr(user, "flag_blocked", False):
        raise HTTPException(403, "Melden ist für dein Konto deaktiviert")
    sperre(user)                                      # unter 16: nichts ueber Servergrenzen
    return f


def unangemessen_umschalten(db: Session, uuid: str, user: models.User) -> dict:
    """„Melden" an einer Partner-Session = „sieht nicht nach Pumpfoil aus" (Jan 24.12.2026, wie community.toggle_vote).
    Nur eine alte „unangemessen"-Meldung laesst sich noch zuruecknehmen."""
    _melde_pruefung(db, uuid, user)
    fm = db.query(FedMeldung).filter_by(user_id=user.id, session_uuid=uuid, art="un").first()
    if fm is None:
        nicht_pumpfoil_melden(db, uuid, user, None)
    else:
        db.delete(fm)
        db.commit()
    return like_stand(db, uuid, user)


def nicht_pumpfoil_melden(db: Session, uuid: str, user: models.User, note: str | None) -> dict:
    """„Sieht nicht nach Pumpfoil aus" an einer Partner-Session — einmal je Melder, wirkt bei der Heimat (meldung_in)."""
    _melde_pruefung(db, uuid, user)
    if db.query(FedMeldung.id).filter_by(user_id=user.id, session_uuid=uuid, art="np").first() is None:
        db.add(FedMeldung(user_id=user.id, session_uuid=uuid, art="np", note=(note or "").strip()[:500] or None))
        db.commit()
    return {"ok": True}
