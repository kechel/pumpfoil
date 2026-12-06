"""Direktnachrichten ueber Instanzen hinweg. Baut auf den normalen DMs auf, ohne api/chat.py anzufassen.

Jeder Fahrer einer Partner-Instanz, mit dem man schreibt, hat hier ein Schatten-Konto (anmeldung.schatten_konto).
Die normale DM-Oberflaeche funktioniert damit unveraendert. Der Weiterleiter (jede Minute im Abgleich) sucht
DM-Nachrichten, an denen ein Schatten-Konto beteiligt ist und die nicht selbst von einem Partner kamen, und schickt
sie signiert an dessen Heimat (POST /fed/v1/dm). Zwei Faelle:

  a) ein eigener Nutzer schreibt einem Schatten-Konto  -> an dessen Heimat, dort von „Schatten von uns" an ihren Nutzer
  b) ein Gast (Schatten-Konto, hier angemeldet) schreibt einem eigenen Nutzer -> KOPIE an seine Heimat, damit sein
     Postfach dort vollstaendig ist; die Heimat legt sie als Nachricht IHRES Nutzers an den Schatten unseres Nutzers ab.
     Das nimmt die Heimat nur an, wenn sich der Nutzer vorher bei uns als Gast angemeldet hat (fed_gast_bei).

Ein Partner darf nur fuer seine eigenen Nutzer sprechen: die fremde Seite einer Nachricht muss immer zu ihm gehoeren.
Sperren (UserBlock) gelten wie lokal; ein gesperrtes oder verstecktes Konto bekommt nichts.
Seit 11.11.2026 auch Bearbeiten, Loeschen und Bilder (Jan: „eine chatnachricht nachtraeglich bearbeiten kam auf dem
anderen node noch nicht an, gehen schon bilder? … und loeschen?"): je gesendeter Nachricht merkt sich fed_chat_aus einen
Hash aus Text und Bildern; aendert er sich, geht sie unter derselben fed_id als Aenderung neu raus, ist sie geloescht
oder ausgeblendet, eine Loeschung. Bilder reisen als Daten mit (hoechstens MAX_BILDER, je MAX_BILD_BYTES).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from . import anmeldung, kennung, konfig, signatur
from .modelle import FedChatAus, FedChatEin, FedChatLikeAus, FedFremdNutzer, FedGastBei, FedPartner

log = logging.getLogger(__name__)
FENSTER = timedelta(days=7)      # aeltere Nachrichten werden nicht mehr nachgeschickt
MAX_VERSUCHE = 30
MAX_BILDER = 4
MAX_BILD_BYTES = 3 * 1024 * 1024


def _scope(a: int, b: int) -> str:
    x, y = sorted([a, b])
    return f"dm:{x}-{y}"


def _teile(scope: str) -> tuple[int, int] | None:
    try:
        a, b = scope[3:].split("-")
        return int(a), int(b)
    except (ValueError, IndexError):
        return None


def dm_ziel(db: Session, heimat: str, remote_id: str) -> dict:
    """Schatten-Konto fuer einen Partner-Fahrer sicherstellen, damit man ihm eine DM schreiben kann."""
    p = db.query(FedPartner).filter_by(instanz=heimat.lower(), aktiv=True).filter(FedPartner.nur_relay.isnot(True)).first()   # R2-F24
    if not p:
        raise HTTPException(404, "Partner unbekannt")
    if p.interaktionen is False or getattr(p, "interaktionen_gegen", None) is False:   # L1; seit 03.12.2026 beide Seiten
        raise HTTPException(403, "Nachrichten mit dieser Instanz sind abgeschaltet")
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=str(remote_id)).first()
    if not n:
        raise HTTPException(404, "Fahrer unbekannt")
    u = anmeldung.schatten_konto(db, p, n.remote_id, n.display_name, n.land, n.avatar_url)
    db.commit()
    return {"user_id": u.id, "name": u.display_name}


_SPERRE_DM = 0x5046_444D          # Advisory-Lock: nur EIN Weiterleiter gleichzeitig (Takt + Sofort-Faden, 11.11.2026)


def weiterleiten(db: Session, limit: int = 200) -> int:
    """Offene DM-Nachrichten an Schatten-Konten (bzw. von Gaesten) an die Heimat schicken. Gibt die Zahl zurueck.
    Laeuft schon ein anderer Weiterleiter (anderer Prozess), tut dieser Aufruf nichts — der andere erledigt es."""
    if not konfig.aktiv():
        return 0
    from sqlalchemy import text
    # Eigene Verbindung fuer das Lock: die Session gibt ihre Verbindung bei jedem Commit an den Pool zurueck, ein
    # Unlock liefe dann auf einer anderen Verbindung ins Leere und das Lock bliebe haengen.
    with db.get_bind().connect() as sperre:
        if not sperre.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _SPERRE_DM}).scalar():
            return 0
        try:
            return _weiterleiten(db, limit)
        finally:
            sperre.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SPERRE_DM})


def _fotos(db: Session, mid: int) -> list[models.ChatPhoto]:
    return db.query(models.ChatPhoto).filter_by(message_id=mid).order_by(models.ChatPhoto.sort, models.ChatPhoto.id).all()


def _stand(m: models.ChatMessage, fotos: list[models.ChatPhoto]) -> str:
    import hashlib
    return hashlib.sha256((m.text or "").encode() + b"|" + "|".join(f.url for f in fotos).encode()).hexdigest()


def _bilder(fotos: list[models.ChatPhoto]) -> list[str]:
    import base64
    from .stufe4 import _media_bytes
    out = []
    for f in fotos[:MAX_BILDER]:
        roh = _media_bytes(f.url)
        if roh and len(roh) <= MAX_BILD_BYTES:
            out.append(base64.b64encode(roh).decode())
    return out


def _senden(db: Session, p: FedPartner, zeile: FedChatAus, body: dict) -> bool:
    try:
        r = signatur.anfrage(p, "POST", "/fed/v1/dm", json.dumps(body).encode(), timeout=20)
        if r.status_code in (200, 409):
            zeile.gesendet_at, zeile.fehler = datetime.now(timezone.utc), None
            return True
        zeile.versuche = (zeile.versuche or 0) + 1
        zeile.fehler = f"HTTP {r.status_code}: {r.text[:200]}"
        if r.status_code == 403:
            zeile.versuche = MAX_VERSUCHE      # gesperrt/abgelehnt: nicht weiter versuchen
    except Exception as exc:  # noqa: BLE001
        zeile.versuche = (zeile.versuche or 0) + 1
        zeile.fehler = str(exc)[:300]
    return False


def _weiterleiten(db: Session, limit: int) -> int:
    schatten = {n.user_id: n for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.isnot(None))}
    if not schatten:
        return 0
    partner = {p.id: p for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False)}    # Relay-Herkunft: kein DM-Weg
    from . import jugend
    # Review A13 (01.12.2026): nichts von/zu unter 16 UND (neu) nichts von/zu eigenen Fahrern ohne „Ja" nach draussen;
    # Loeschungen (Schritt 1) gehen immer
    _jung = jugend.raus_ids(db)
    n_ok = 0
    # 1) Geloeschte oder ausgeblendete, schon gesendete Nachrichten -> Loeschung (fed_id bleibt dieselbe)
    for zeile in db.query(FedChatAus).filter(FedChatAus.gesendet_at.isnot(None), FedChatAus.stand != "geloescht").all():
        m = db.get(models.ChatMessage, zeile.message_id)
        if m is not None and not m.hidden:
            continue
        p = partner.get(zeile.partner_id)
        if p is None:
            continue
        if _senden(db, p, zeile, {"fed_id": f"{konfig.instanz()}:{zeile.message_id}", "loeschen": True}):
            zeile.stand = "geloescht"
            n_ok += 1
        db.commit()
    # 2) Neue und geaenderte Nachrichten in Raeumen mit Schatten-Konten
    ein = db.query(FedChatEin.message_id)
    raeume = {sc for (sc,) in db.query(models.ChatRoomState.scope)
              .filter(models.ChatRoomState.user_id.in_(list(schatten)), models.ChatRoomState.scope.like("dm:%"))}
    seit = datetime.now(timezone.utc) - FENSTER
    msgs = (db.query(models.ChatMessage)
            .filter(models.ChatMessage.scope.in_(list(raeume) or ["-"]), models.ChatMessage.created_at >= seit,
                    models.ChatMessage.hidden.isnot(True), models.ChatMessage.id.notin_(ein))
            .order_by(models.ChatMessage.id).limit(2000).all())
    for m in msgs:
        if n_ok >= limit:
            break
        t = _teile(m.scope)
        if not t:
            continue
        andere = t[1] if m.user_id == t[0] else t[0]
        if m.user_id in schatten and andere in schatten:
            continue        # zwei Fremde unter sich: nicht unsere Sache
        if (m.user_id not in schatten and m.user_id in _jung) or (andere not in schatten and andere in _jung):
            continue        # AUFTRAG-5 E5: nichts von/zu unter 16 nach draussen
        if andere in schatten:          # a) eigener Nutzer -> Schatten
            s = schatten[andere]
            von = {"instanz": konfig.instanz(), "id": kennung.fahrer(m.user_id)}
            an = {"instanz": partner[s.partner_id].instanz if s.partner_id in partner else None, "id": s.remote_id}
            autor = db.get(models.User, m.user_id)
        elif m.user_id in schatten:     # b) Gast schrieb hier -> Kopie an seine Heimat
            s = schatten[m.user_id]
            von = {"instanz": partner[s.partner_id].instanz if s.partner_id in partner else None, "id": s.remote_id}
            an = {"instanz": konfig.instanz(), "id": kennung.fahrer(andere)}
            autor = db.get(models.User, andere)   # der eigene Nutzer: Name/Bild fuer den Schatten drueben
        else:
            continue
        p = partner.get(s.partner_id)
        if p is None or p.interaktionen is False:      # L1: neue/geaenderte DMs nicht bei abgeschalteten Interaktionen
            continue                                   # (Loeschungen oben gehen immer raus)
        zeile = db.get(FedChatAus, m.id)
        if zeile is not None and zeile.versuche and zeile.versuche >= MAX_VERSUCHE:
            continue
        fotos = _fotos(db, m.id)
        stand = _stand(m, fotos)
        if zeile is not None and zeile.gesendet_at is not None and zeile.stand in (stand, None):
            if zeile.stand is None:
                zeile.stand = stand          # vor dem 11.11. gesendet: Stand nachtragen, nicht neu schicken
                db.commit()
            continue
        aenderung = zeile is not None and zeile.gesendet_at is not None
        if zeile is None:
            zeile = FedChatAus(message_id=m.id, partner_id=p.id, versuche=0)
            db.add(zeile)
        body = {"fed_id": f"{konfig.instanz()}:{m.id}", "von": von, "an": an, "text": m.text,
                "antwort_auf": _kanonisch(db, m.reply_to_id) if m.reply_to_id else None,   # Zitat-Bezug (11.11.2026)
                "at": m.created_at.isoformat() if m.created_at else None, "aenderung": aenderung,
                "bilder": _bilder(fotos),
                "eigener": {"id": kennung.fahrer(autor.id), "name": autor.display_name, "avatar": autor.avatar_url} if autor else None}
        if _senden(db, p, zeile, body):
            zeile.stand = stand
            n_ok += 1
        db.commit()
    return n_ok + _likes_weiterleiten(db, schatten, {i: q for i, q in partner.items() if q.interaktionen is not False})


# ------------------------------------------------------------------ Likes auf DMs (seit 11.11.2026)
# Jede Instanz spricht nur fuer IHRE Nutzer: sie meldet je ueber die Grenze gegangener Nachricht die Menge der eigenen
# Nutzer, die sie geliked haben; der Partner setzt die Likes der zugehoerigen Schatten-Konten genau darauf. Likes, die
# ein Gast (Schatten-Konto, hier angemeldet) hier setzt, bleiben hier — seine Heimat sieht sie nicht (bewusst einfach).

def _kanonisch(db: Session, mid: int) -> str | None:
    e = db.query(FedChatEin.fed_id).filter_by(message_id=mid).first()
    if e:
        return e[0]
    a = db.get(FedChatAus, mid)
    return f"{konfig.instanz()}:{mid}" if a is not None and a.gesendet_at is not None else None


def _lokal_aus_kanonisch(db: Session, fid, scope: str) -> int | None:
    """Kanonische fed_id einer DM -> lokale Nachrichten-ID, nur wenn sie in DIESER Unterhaltung liegt."""
    if not isinstance(fid, str) or ":" not in fid:
        return None
    if fid.startswith(konfig.instanz() + ":"):
        try:
            mid = int(fid.split(":", 1)[1])
        except ValueError:
            return None
    else:
        e = db.get(FedChatEin, fid)
        mid = e.message_id if e else None
    m = db.get(models.ChatMessage, mid) if mid else None
    return m.id if m is not None and m.scope == scope else None


def _likes_weiterleiten(db: Session, schatten: dict, partner: dict) -> int:
    import hashlib
    seit = datetime.now(timezone.utc) - FENSTER
    ein = {mid: fid for fid, mid in db.query(FedChatEin.fed_id, FedChatEin.message_id)}
    aus = {z.message_id: z.partner_id for z in db.query(FedChatAus).filter(FedChatAus.gesendet_at.isnot(None),
                                                                          FedChatAus.stand != "geloescht")}
    nach_instanz = {p.instanz: p for p in partner.values()}
    kandidaten = set(ein) | set(aus)
    if not kandidaten:
        return 0
    from . import jugend
    raus = jugend.raus_ids(db)
    msgs = (db.query(models.ChatMessage.id).filter(models.ChatMessage.id.in_(kandidaten),
                                                   models.ChatMessage.created_at >= seit,
                                                   models.ChatMessage.hidden.isnot(True)).all())
    likes: dict[int, list[int]] = {}
    for mid, uid in db.query(models.ChatLike.message_id, models.ChatLike.user_id).filter(
            models.ChatLike.message_id.in_([m for (m,) in msgs] or [0])):
        if uid not in schatten and uid not in raus:          # Review A13: Likes eigener Fahrer ohne „Ja" nicht
            likes.setdefault(mid, []).append(uid)
    gemeldet = {z.fed_id: z for z in db.query(FedChatLikeAus)}
    n = 0
    for (mid,) in msgs:
        if mid in ein:
            fid = ein[mid]
            p = nach_instanz.get(fid.split(":", 1)[0])
        else:
            fid = f"{konfig.instanz()}:{mid}"
            p = partner.get(aus[mid])
        if p is None:
            continue
        wer = sorted(kennung.fahrer(u) for u in likes.get(mid, []))
        stand = hashlib.sha256(",".join(wer).encode()).hexdigest()
        z = gemeldet.get(fid)
        if (z is None and not wer) or (z is not None and z.stand == stand):
            continue
        try:
            r = signatur.anfrage(p, "POST", "/fed/v1/dm",
                                 json.dumps({"fed_id": fid, "nur_likes": True, "likes": wer}).encode(), timeout=15)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code != 200:
            continue
        if z is None:
            db.add(FedChatLikeAus(fed_id=fid, partner_id=p.id, stand=stand))
        else:
            z.stand = stand
        db.commit()
        n += 1
    return n


def _likes_empfangen(db: Session, p: FedPartner, d: dict) -> dict:
    """Like-Stand der Nutzer von p fuer eine DM-Nachricht uebernehmen (nur ihre Schatten-Konten hier)."""
    fid = str(d.get("fed_id") or "")
    ich = konfig.instanz()
    if fid.startswith(ich + ":"):
        try:
            mid = int(fid.split(":", 1)[1])
        except ValueError:
            raise HTTPException(400, "fed_id")
        if db.get(FedChatAus, mid) is None:
            raise HTTPException(404, "unbekannt")
    elif fid.startswith(p.instanz + ":"):
        e = db.get(FedChatEin, fid)
        if e is None:
            raise HTTPException(404, "unbekannt")
        mid = e.message_id
    else:
        raise HTTPException(400, "fed_id passt nicht")
    m = db.get(models.ChatMessage, mid)
    if m is None:
        return {"ok": True}
    t = _teile(m.scope)
    sch = {n.remote_id: n.user_id for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.partner_id == p.id,
                                                                          FedFremdNutzer.user_id.isnot(None))}
    beteiligt = {u for u in sch.values() if t and u in t}
    if not beteiligt:
        raise HTTPException(403, "Ein Partner darf nur fuer seine eigenen Nutzer sprechen")
    liste = d.get("likes") if isinstance(d.get("likes"), list) else []
    soll = {sch[str(r)] for r in liste if str(r) in sch and sch[str(r)] in beteiligt}
    for lk in db.query(models.ChatLike).filter(models.ChatLike.message_id == mid,
                                               models.ChatLike.user_id.in_(list(beteiligt))).all():
        if lk.user_id not in soll:
            db.delete(lk)
        else:
            soll.discard(lk.user_id)
    for uid in soll:
        db.add(models.ChatLike(message_id=mid, user_id=uid))
    db.commit()
    return {"ok": True}


def _bilder_ablegen(db: Session, m: models.ChatMessage, autor_id: int, bilder: list) -> None:
    """Bilder einer eingehenden DM speichern (ersetzt vorhandene)."""
    import base64
    from ..media import ImageError, delete_media, save_image
    for f in db.query(models.ChatPhoto).filter_by(message_id=m.id).all():
        delete_media(f.url)
        db.delete(f)
    db.flush()                          # Fotos vor der Nachricht weg (Fremdschluessel)
    for i, b64 in enumerate((bilder or [])[:MAX_BILDER]):
        try:
            roh = base64.b64decode(b64)
            if len(roh) > MAX_BILD_BYTES:
                continue
            url = save_image(roh, subdir="chat", max_dim=1600, thumb_dim=480)
        except (ValueError, ImageError):
            continue
        db.add(models.ChatPhoto(message_id=m.id, user_id=autor_id, url=url, sort=i))


def empfangen(db: Session, p: FedPartner, d: dict) -> dict:
    """POST /fed/v1/dm vom Partner p. Eine Seite muss uns gehoeren, die andere p."""
    if p.interaktionen is False and not d.get("loeschen"):
        raise HTTPException(403, "Nachrichten mit dieser Instanz sind abgeschaltet")   # L1; Loeschungen immer annehmen
    if d.get("nur_likes"):
        return _likes_empfangen(db, p, d)
    fed_id = str(d.get("fed_id") or "")
    if not fed_id.startswith(p.instanz + ":"):
        raise HTTPException(400, "fed_id passt nicht zum Absender")
    vorhanden = db.get(FedChatEin, fed_id)
    if vorhanden is not None:
        m = db.get(models.ChatMessage, vorhanden.message_id)
        if d.get("loeschen"):
            if m is not None:
                _bilder_ablegen(db, m, m.user_id, [])
                db.delete(m)
            # Zuordnung mit weg: wird die Nachricht beim Absender wieder eingeblendet (Moderation), kommt sie als neue an
            db.delete(vorhanden)
            db.commit()
            return {"ok": True, "geloescht": True}
        if d.get("aenderung") and m is not None:
            m.text = str(d.get("text") or "").strip()[:2000]
            _bilder_ablegen(db, m, m.user_id, d.get("bilder") or [])
            db.commit()
            return {"ok": True, "geaendert": True}
        return {"ok": True, "doppelt": True}
    if d.get("loeschen"):
        return {"ok": True}                 # nie angekommen, also nichts zu loeschen
    von, an = d.get("von") or {}, d.get("an") or {}
    text = str(d.get("text") or "").strip()[:2000]
    if not text and not d.get("bilder"):
        raise HTTPException(400, "leer")
    ich = konfig.instanz()
    eigener = d.get("eigener") or {}
    if an.get("instanz") == ich and von.get("instanz") == p.instanz:
        # a) Fahrer von p schreibt unserem Nutzer
        lokal = db.get(models.User, kennung.fahrer_lokal_id(an.get("id")) or 0)
        autor_schatten = anmeldung.schatten_konto(db, p, str(von.get("id")), eigener.get("name"), None,
                                                  eigener.get("avatar"))
        autor, gegen = autor_schatten, lokal
    elif von.get("instanz") == ich and an.get("instanz") == p.instanz:
        # b) Kopie: unser Nutzer hat als Gast bei p geschrieben
        lokal = db.get(models.User, kennung.fahrer_lokal_id(von.get("id")) or 0)
        if lokal is None or not db.query(FedGastBei.id).filter_by(user_id=lokal.id, partner_id=p.id).first():
            raise HTTPException(403, "Nutzer ist bei diesem Partner nicht als Gast angemeldet")
        gegen_schatten = anmeldung.schatten_konto(db, p, str(an.get("id")), eigener.get("name"), None,
                                                  eigener.get("avatar"))
        autor, gegen = lokal, gegen_schatten
    else:
        raise HTTPException(403, "Ein Partner darf nur fuer seine eigenen Nutzer sprechen")
    if lokal is None or lokal.blocked or lokal.hidden or lokal.social_allowed is False:
        raise HTTPException(403, "Empfaenger nicht erreichbar")
    from .jugend import interaktion_erlaubt
    if not interaktion_erlaubt(lokal):
        # Review A13 (01.12.2026): Nachrichten von Fahrern anderer Server nur an eigene Fahrer mit „Ja", nie unter 16.
        # Seit 01.12.2026 abends auch b) (Kopie einer Nachricht, die unser Fahrer als Gast bei p schrieb): vorher galt die
        # Pruefung nur fuer a) — nach einem Widerruf landete die Kopie trotzdem hier. Aendern/Loeschen vorhandener
        # Nachrichten (oben) bleibt erlaubt.
        raise HTTPException(403, "Empfaenger nicht erreichbar")
    from ..api.chat import _blocked_between, _notify_subscribers
    if _blocked_between(db, autor.id, gegen.id):
        raise HTTPException(403, "Blockiert")
    scope = _scope(autor.id, gegen.id)
    m = models.ChatMessage(scope=scope, user_id=autor.id, text=text, reply_to_id=_lokal_aus_kanonisch(db, d.get("antwort_auf"), scope))
    db.add(m)
    db.flush()
    db.add(FedChatEin(fed_id=fed_id, message_id=m.id))
    if d.get("bilder"):
        _bilder_ablegen(db, m, autor.id, d["bilder"])
    for uid, gelesen in ((autor.id, m.id), (gegen.id, 0)):
        st = db.query(models.ChatRoomState).filter_by(user_id=uid, scope=scope).first()
        if st is None:
            db.add(models.ChatRoomState(user_id=uid, scope=scope, last_read_id=gelesen, push=uid == gegen.id))
        else:
            st.left = False
            if gelesen:
                st.last_read_id = gelesen
    db.commit()
    try:
        _notify_subscribers(db, m, autor)
    except Exception:  # noqa: BLE001 — Push ist auf den Knoten ohnehin aus
        log.info("Federation: Push fuer DM %s nicht verschickt", m.id)
    return {"ok": True}
