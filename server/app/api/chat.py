"""Chat-Engine (gemeinsam für Session-Diskussion + Spot-Chat). Nur Text.
scope = "session:<id>" | "spot:<name>". Polling-basiert (kein Realtime nötig)."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import blocks, kommentare, models
from ..suche import wort_bedingung as _such
from ..schalter import darf_chat_fotos
from ..accounts import NEW_ACCOUNT_AGE_S, is_new_account
from ..db import get_db
from ..naming import owner_label, owner_label_sql
from ..push import send_push, wants
from ..ratelimit import enforce_user_tiers
from .deps import current_admin, current_user

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

# Globaler Community-Chat: EIN fester Raum, in dem alle Nutzer standardmäßig drin sind
# (auch neue). Kein Push per Default; verlassen/wieder beitreten möglich (ChatRoomState.left).
GLOBAL_SCOPE = "global:main"

# fed:<netz-kennung> (02.12.2026): Kommentare an einer Partner-Session, netzweit synchronisiert (federation/sozial_netz.py)
_SCOPE_RE = re.compile(r"^(session:\d+|spot:.{1,120}|dm:\d+-\d+|global:[a-z0-9_-]{1,40}|team:\d+|fed:[a-z0-9]{8,64})$")


def _dm_parts(scope: str) -> tuple[int, int] | None:
    """(a, b) der beiden User-IDs eines dm:-Scopes, sonst None."""
    if not scope or not scope.startswith("dm:"):
        return None
    try:
        a, b = scope[3:].split("-", 1)
        return (int(a), int(b))
    except Exception:
        return None


def _team_id(scope: str) -> int | None:
    """Team-ID eines team:-Scopes (Team-Chat, 31.10.2026, docs/TEAMS.md), sonst None."""
    if not scope or not scope.startswith("team:"):
        return None
    try:
        return int(scope[5:])
    except ValueError:
        return None


def privater_raum(scope: str) -> bool:
    """Raeume, die NIE in Entdeckungs-/Uebersichtslisten fuer Fremde auftauchen duerfen."""
    return scope.startswith("dm:") or scope.startswith("team:")


def _require_access(scope: str, user_id: int, db: Session) -> None:
    """DM-Scopes sind privat: nur die beiden Beteiligten dürfen lesen/schreiben.
    Team-Chats: nur AKTIVE Mitglieder des Teams (eine offene Anfrage reicht nicht)."""
    parts = _dm_parts(scope)
    if parts is not None and user_id not in parts:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Kein Zugriff auf diesen Chat")
    tid = _team_id(scope)
    if tid is not None:
        from .. import teams as T
        if not T.aktiv(T.mitglied(db, tid, user_id)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Kein Zugriff auf diesen Chat")


def _blocked_between(db: Session, a: int, b: int) -> bool:
    from sqlalchemy import and_
    return db.query(models.UserBlock.id).filter(or_(
        and_(models.UserBlock.blocker_id == a, models.UserBlock.blocked_id == b),
        and_(models.UserBlock.blocker_id == b, models.UserBlock.blocked_id == a),
    )).first() is not None
DUP_WINDOW_S = 120          # gleiches Posting innerhalb 2 min = Duplikat
AUTOHIDE_REPORTS = 3        # ab so vielen Meldungen automatisch ausblenden

# --- Anti-Spam (Flood-Schutz für eingeloggte Nutzer) ---------------------------
# Per-User-Postlimit (Stufen: max_hits, window_s). Frische Konten strenger.
# „Neu" = jünger als NEW_ACCOUNT_AGE_S (24 h, s. accounts.py) — dieselbe Schwelle
# wie das „neu"-Badge in Community & Chat.
RATE_TIERS = [(5, 10), (30, 300)]             # etablierte Nutzer
RATE_TIERS_NEW = [(2, 10), (8, 300)]          # frische Konten
_URL_RE = re.compile(r"https?://|www\.", re.I)  # Link-Drossel für neue Konten


def _norm(text: str) -> str:
    """Normalisiert für Duplikatserkennung: Kleinschreibung + Whitespace kollabiert."""
    return " ".join((text or "").lower().split())


def _scope_label(scope: str) -> str:
    kind, _, rest = scope.partition(":")
    return rest if kind == "spot" else f"Session #{rest}"


def _scope_label_db(db: Session, scope: str, viewer_id: int | None = None) -> str:
    """Sprechendes Label für einen Chatraum:
    - spot:<name>     -> Spotname
    - session:<id>    -> „<Fahrer> · <Spot> · <Datum>" (Fahrername immer voran, auch
                         bei der eigenen Session); fehlt der Spot -> Datum; sonst „Session #id".
    Braucht die DB, um die Session-Diskussion nach Fahrer/Spot statt nur „#4" zu zeigen."""
    kind, _, rest = scope.partition(":")
    if kind == "global":
        return "Community-Chat"
    if kind == "team":
        t = db.get(models.Team, _team_id(scope) or 0)
        return f"Team {t.name}" if t is not None else "Team"
    if kind == "spot":
        return rest
    if kind == "fed":
        return "Session"
    if kind == "dm":
        parts = _dm_parts(scope)
        if parts and viewer_id:
            other_id = parts[1] if viewer_id == parts[0] else parts[0]
            ou = db.get(models.User, other_id)
            if ou:
                return owner_label(ou.display_name, ou.id)
        return "Direktnachricht"
    try:
        sid = int(rest)
    except ValueError:
        return _scope_label(scope)
    s = db.get(models.Session, sid)
    if s is not None:
        # „Ort verbergen" (Security-Review 29.10.2026): das Label landet in Push-Nachrichten und Raumlisten.
        from .. import ortverbergen
        ort = (ortverbergen.NEMO_NAME
               if ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(s.user)) else s.place_name)
        date = s.started_at.strftime("%d.%m.%y") if s.started_at else None
        if ort and date:
            base = f"{ort} · {date}"
        elif ort:
            base = ort
        elif date:
            base = date
        else:
            base = f"Session #{rest}"
        owner = owner_label(s.user.display_name, s.user.id) if s.user else None
        return f"{owner} · {base}" if owner else base
    return f"Session #{rest}"


def _scope_url(scope: str) -> str:
    # Push-Deeplink öffnet die eigenständige Chat-Ansicht (Fullscreen).
    from urllib.parse import quote
    return f"/chat?scope={quote(scope)}"


def _state(db: Session, user_id: int, scope: str) -> models.ChatRoomState:
    st = db.query(models.ChatRoomState).filter_by(user_id=user_id, scope=scope).first()
    if st is None:
        # last_read_id explizit auf 0: der Spalten-Default greift erst beim Flush, vorher
        # wäre der Wert None -> Vergleiche wie `up_to > last_read_id` crashen (int > None).
        st = models.ChatRoomState(user_id=user_id, scope=scope, last_read_id=0)
        db.add(st)
    return st


def _check_scope(scope: str) -> None:
    if not _SCOPE_RE.match(scope or ""):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger Chat-scope")


def _canon_scope(db: Session, scope: str) -> str:
    """Spot-Scope kanonisieren: `spot:<id>` -> `spot:<name>` (kanonisch = Name), damit
    App (Name) und PWA (id) im SELBEN Raum landen. Andere Scopes unverändert."""
    if scope and scope.startswith("spot:"):
        from ..spots import canon_spot_name
        return "spot:" + canon_spot_name(db, scope[5:])
    return scope


class PostIn(BaseModel):
    text: str = ""
    # Vorher hochgeladene Bilder (POST /api/chat/photos) — vorerst nur Admins (Jan, 30.09.2026).
    photo_ids: list[int] = []
    # Antwort auf eine Nachricht desselben Raums (Jan, 13.10.2026). Optional — aeltere Apps schicken
    # das Feld nicht und posten wie bisher.
    reply_to: int | None = None


MAX_CHAT_FOTOS = 10
ZITAT_ZEICHEN = 140   # Auszug des Originals ueber der Antwort


def _photos_for(db: Session, msg_ids: list[int]) -> dict[int, list[dict]]:
    """Batch: {message_id: [{id, url, thumb_url}, …]} in Reihenfolge."""
    if not msg_ids:
        return {}
    from ..media import thumb_url
    out: dict[int, list[dict]] = {}
    for p in (db.query(models.ChatPhoto).filter(models.ChatPhoto.message_id.in_(msg_ids))
              .order_by(models.ChatPhoto.message_id, models.ChatPhoto.sort, models.ChatPhoto.id).all()):
        out.setdefault(p.message_id, []).append({"id": p.id, "url": p.url, "thumb_url": thumb_url(p.url)})
    return out


def _hat_fotos(db: Session, msg_id: int) -> bool:
    return db.query(models.ChatPhoto.id).filter(models.ChatPhoto.message_id == msg_id).first() is not None


def _msg_out(m: models.ChatMessage, name: str, avatar: str | None, uid: int,
             author_new: bool = False, like_count: int = 0, liked: bool = False,
             photos: list | None = None, reply: dict | None = None) -> dict:
    return {
        "id": m.id, "user_id": m.user_id, "name": name, "avatar_url": avatar,
        "text": m.text, "created_at": m.created_at.isoformat() if m.created_at else None,
        "mine": m.user_id == uid, "hidden": m.hidden, "report_count": m.report_count,
        "author_new": author_new, "like_count": like_count, "liked": liked,
        "photos": photos or [],
        # NEU 13.10.2026, rein additiv: aeltere Apps kennen das Feld nicht und ignorieren es
        # (Android ignoreUnknownKeys, iOS Codable) — dort steht die Antwort wie eine normale Nachricht.
        "reply_to": reply,
    }


def _zitate(db: Session, msgs: list[models.ChatMessage], viewer: models.User,
            gesperrt: set[int] | None = None) -> dict[int, dict]:
    """Batch: {antwort_id: Zitat} fuer alle Antworten in `msgs`. Das Zitat folgt denselben
    Sichtbarkeitsregeln wie die Liste: verborgene Nachrichten (ausser fuer Admins) und Nachrichten
    versteckter Testkonten (ausser die eigenen) erscheinen als `missing`, geloeschte ebenso, und
    nur aus DEMSELBEN Raum — ein Zitat kann nie Text aus einem anderen Chat zeigen."""
    ziele = {m.reply_to_id for m in msgs if m.reply_to_id}
    if not ziele:
        return {}
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren"): Zitate von Nachrichten
    # gesperrter Konten (beide Richtungen) erscheinen als `missing` — die Antwort eines Dritten verraet den Text nicht.
    if gesperrt is None:
        gesperrt = blocks.ids_fuer(db, viewer)
    orig: dict[int, tuple] = {}
    for o, name, u_hidden in (
        db.query(models.ChatMessage, owner_label_sql(models.User), models.User.hidden)
        .join(models.User, models.ChatMessage.user_id == models.User.id)
        .filter(models.ChatMessage.id.in_(ziele)).all()
    ):
        orig[o.id] = (o, name, u_hidden)
    fotos = {mid for (mid,) in db.query(models.ChatPhoto.message_id)
             .filter(models.ChatPhoto.message_id.in_(ziele)).distinct().all()}
    out: dict[int, dict] = {}
    for m in msgs:
        if not m.reply_to_id:
            continue
        t = orig.get(m.reply_to_id)
        sichtbar = (t is not None and t[0].scope == m.scope
                    and (viewer.is_admin or not t[0].hidden)
                    and (not t[2] or t[0].user_id == viewer.id)
                    and t[0].user_id not in gesperrt)
        if not sichtbar:
            out[m.id] = {"id": m.reply_to_id, "missing": True}
            continue
        o, name, _ = t
        txt = " ".join((o.text or "").split())
        out[m.id] = {"id": o.id, "user_id": o.user_id, "name": name,
                     "text": txt[:ZITAT_ZEICHEN] + ("…" if len(txt) > ZITAT_ZEICHEN else ""),
                     "photo": o.id in fotos, "missing": False}
    return out


def _likes_for(db: Session, msg_ids: list[int], uid: int, gesperrt: set[int] | None = None) -> tuple[dict, set]:
    """Batch: {message_id: Anzahl 👍} + Menge der vom Nutzer selbst gelikten IDs.
    06.12.2026 („blockieren soll alles, auch rueckwirkend …"): Likes gesperrter Konten zaehlen nicht mit."""
    if not msg_ids:
        return {}, set()
    from sqlalchemy import func
    counts = dict(blocks.ohne(db.query(models.ChatLike.message_id, func.count())
                              .filter(models.ChatLike.message_id.in_(msg_ids)),
                              models.ChatLike.user_id, gesperrt or set())
                  .group_by(models.ChatLike.message_id).all())
    mine = {mid for (mid,) in db.query(models.ChatLike.message_id)
            .filter(models.ChatLike.message_id.in_(msg_ids), models.ChatLike.user_id == uid).all()}
    return counts, mine


@router.get("")
def list_messages(
    scope: str = Query(...), after: int = 0, before: int = 0, limit: int = 30, from_id: int = 0,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Chat-Nachrichten, immer aufsteigend (älteste -> neueste) zurückgegeben.
    - ohne Cursor: die neuesten `limit` Nachrichten (für initiales Laden).
    - after=<id>: alle Nachrichten neuer als id (Polling).
    - before=<id>: die `limit` Nachrichten direkt vor id (Hochscroll-Nachladen).
    - before=<id>&from_id=<id>: ALLE Nachrichten von from_id (einschliesslich) bis vor before, hoechstens
      500 — zum Springen auf ein zitiertes Original (Jan, 13.10.2026: „inkl. ggf. nachladen bis dahin")."""
    _check_scope(scope)
    scope = _canon_scope(db, scope)
    _require_access(scope, user.id, db)
    # 06.12.2026 „blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren": Nachrichten von Konten,
    # mit denen eine Sperre besteht (beide Richtungen), in JEDEM Raum ausblenden — auch die von vor der Sperre.
    # Admins: leere Menge (app/blocks.py).
    gesperrt = blocks.ids_fuer(db, user)
    if kommentare.session_id(scope) is not None and not user.is_admin:
        # Kommentare (app/kommentare.py): geloeschte Session oder vom Inhaber abgeschaltet -> nichts zeigen.
        s = kommentare.session_fuer(db, scope, user)
        if s is None or kommentare.aus(s.user):
            return []
        if s.user_id in gesperrt:   # 06.12.2026: Session eines gesperrten Kontos -> auch ihre Kommentare nicht
            return []
    lim = min(max(limit, 1), 100)
    q = (
        db.query(models.ChatMessage, owner_label_sql(models.User), models.User.avatar_url,
                 models.User.created_at)
        .join(models.User, models.ChatMessage.user_id == models.User.id)
        .filter(models.ChatMessage.scope == scope)
    )
    if not user.is_admin:
        q = q.filter(models.ChatMessage.hidden.isnot(True))
    # Versteckte Testkonten: ihre Nachrichten nur für sie selbst sichtbar.
    q = q.filter(or_(models.User.hidden.isnot(True), models.User.id == user.id))
    q = blocks.ohne(q, models.ChatMessage.user_id, gesperrt)   # 06.12.2026, s. oben
    if after:
        # Neue Nachrichten seit `after`: aufsteigend ab dem Cursor.
        rows = q.filter(models.ChatMessage.id > after).order_by(
            models.ChatMessage.id.asc()).limit(lim).all()
    elif from_id and before:
        rows = q.filter(models.ChatMessage.id >= from_id, models.ChatMessage.id < before).order_by(
            models.ChatMessage.id.asc()).limit(500).all()
    else:
        # Neueste (oder die vor `before`): absteigend holen, dann umdrehen.
        if before:
            q = q.filter(models.ChatMessage.id < before)
        rows = q.order_by(models.ChatMessage.id.desc()).limit(lim).all()
        rows = list(reversed(rows))
    ids = [m.id for m, _n, _a, _c in rows]
    counts, mine = _likes_for(db, ids, user.id, gesperrt)
    fotos = _photos_for(db, ids)
    zitate = _zitate(db, [m for m, _n, _a, _c in rows], user, gesperrt)
    return [_msg_out(m, name, avatar, user.id, is_new_account(created),
                     counts.get(m.id, 0), m.id in mine, fotos.get(m.id), zitate.get(m.id))
            for m, name, avatar, created in rows]


# Die Store-Testlogins, die wir Google und Apple in ihren Konsolen hinterlegen. Sie stehen
# NICHT im Chat und haben dort auch nichts zu suchen.
_STORE_TESTLOGINS = ("google-tester@kechel.de", "apple-tester@kechel.de")


def _ist_store_testroboter(db: Session, user: models.User, text: str) -> bool:
    """Postet hier gerade ein Store-Pruefroboter seine allererste Nachricht?

    HINTERGRUND (19.09.2026): Googles Pre-Launch-Report faehrt die App vor jeder Freigabe
    automatisch ab, tippt gefundene Zeichenketten in jedes Textfeld und schickt sie los. Dabei
    landete viermal unser eigenes Testlogin `google-tester@kechel.de` als oeffentliche Nachricht
    in einem Spot-Chat — einmal sogar als Anzeigename des Kontos, weshalb es aussah, als haette
    unser Testkonto gepostet. Tatsaechlich meldet sich der Roboter bei JEDEM Lauf mit einem
    frischen Wegwerf-Konto an (34 seit dem 24.07., 5,8 % aller Konten, zusammen 0 Sessions).
    „Das Testkonto ausblenden" kann deshalb prinzipiell nicht wirken — es gibt jedes Mal eine
    neue Identitaet, und nur an DIESEM Text ist sie zu erkennen.

    ZWEI SCHRANKEN, damit die Regel niemanden Echtes trifft (Jans Vorgabe: „vielleicht auch nur,
    wenn noch nie eine andere Nachricht von dem gleichen Account kam … falls ich die doch mal
    reinkopiere"):
      1. Es muss die ALLERERSTE Nachricht dieses Kontos sein.
      2. Admins sind ausgenommen.
    Wer die Adresse spaeter einmal zitiert — im Support, aus Versehen, aus Spass — bleibt also
    unberuehrt.
    """
    if user.is_admin:
        return False
    klein = text.lower()
    if not any(adr in klein for adr in _STORE_TESTLOGINS):
        return False
    schon_da = (db.query(models.ChatMessage.id)
                .filter(models.ChatMessage.user_id == user.id).first())
    return schon_da is None


@router.post("")
def post_message(
    body: PostIn, scope: str = Query(...),
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    _check_scope(scope)
    scope = _canon_scope(db, scope)
    _require_access(scope, user.id, db)
    # 1:1 mit dem Bot-Account -> die Nachricht geht an Jan (s. `_weiter_an`). Betrifft nur
    # aeltere Apps; die neuen zeigen dort gar kein Eingabefeld mehr.
    _k = _weiter_an(db, scope, user)
    if _k is not None:
        _a, _b = sorted([user.id, _k.id])
        scope = f"dm:{_a}-{_b}"
    _dm = _dm_parts(scope)
    _other_id = None
    if _dm is not None:
        _other_id = _dm[1] if user.id == _dm[0] else _dm[0]
        if _blocked_between(db, user.id, _other_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Blockiert — keine Nachrichten möglich")
    if user.chat_readonly:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Im Chat schreibgesperrt")
    _kommentar_session = None
    if scope.startswith("fed:"):
        from ..federation.sozial_netz import darf_kommentieren   # Partner-Session: bekannt + netzweites Ja
        darf_kommentieren(db, scope, user)
    if kommentare.session_id(scope) is not None:
        # Kommentar zu einer Session (app/kommentare.py): es muss sie geben, der Inhaber darf sie nicht
        # abgeschaltet haben, und zwischen Inhaber und Schreibendem darf keine Sperre bestehen.
        _kommentar_session = kommentare.session_fuer(db, scope, user)
        if _kommentar_session is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session nicht gefunden")
        if kommentare.aus(_kommentar_session.user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Kommentare sind für diese Session abgeschaltet")
        if (_kommentar_session.user_id != user.id
                and _blocked_between(db, user.id, _kommentar_session.user_id)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Blockiert — keine Kommentare möglich")
    text = (body.text or "").strip()
    # Bilder: vorerst NUR Admins (Jan, 30.09.2026), fuer alle per Schalter `CHAT_PHOTOS_ALL` (schalter.py). Nur eigene, noch nicht versandte Uploads.
    fotos: list[models.ChatPhoto] = []
    if body.photo_ids:
        if not darf_chat_fotos(user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bilder im Chat sind noch nicht freigeschaltet")
        ids = list(dict.fromkeys(body.photo_ids))[:MAX_CHAT_FOTOS]
        fotos = (db.query(models.ChatPhoto)
                 .filter(models.ChatPhoto.id.in_(ids), models.ChatPhoto.user_id == user.id,
                         models.ChatPhoto.message_id.is_(None)).all())
        if len(fotos) != len(ids):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekanntes oder schon versandtes Bild")
        fotos.sort(key=lambda p: ids.index(p.id))
    if not text and not fotos:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Leere Nachricht")
    if len(text) > 2000:
        text = text[:2000]
    # Antwort: Original muss im SELBEN Raum liegen und fuer den Schreibenden sichtbar sein.
    reply_to = None
    if body.reply_to:
        o = db.get(models.ChatMessage, body.reply_to)
        if o is None or o.scope != scope or (o.hidden and not user.is_admin):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannte Nachricht")
        reply_to = o.id

    now = datetime.now(timezone.utc)
    is_new = is_new_account(user.created_at)

    # Anti-Spam (Admins ausgenommen — sie moderieren).
    if not user.is_admin:
        # Layer 1+2: Per-User-Flood-Limit, frische Konten strenger.
        enforce_user_tiers(db, user.id, RATE_TIERS_NEW if is_new else RATE_TIERS, scope="chat")
        # Layer 3: Link-Drossel — neue Konten dürfen noch keine Links posten.
        if is_new and _URL_RE.search(text):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Neue Konten können noch keine Links posten — bitte etwas später erneut.",
            )

    # Layer 4: Duplikatserkennung — normalisiert, raum-übergreifend, kürzlich.
    since = now - timedelta(seconds=DUP_WINDOW_S)
    norm = _norm(text)
    recent = (
        db.query(models.ChatMessage)
        .filter(models.ChatMessage.user_id == user.id, models.ChatMessage.created_at >= since)
        .order_by(models.ChatMessage.id.desc()).limit(20).all()
    )
    for r in (recent if not fotos else []):   # Nachrichten mit Bildern sind nie ein Duplikat
        if _norm(r.text) != norm:
            continue
        if r.scope == scope:
            # Gleicher Raum: idempotent zurückgeben (Doppel-Tap/Retry).
            return _msg_out(r, user.display_name, user.avatar_url, user.id, is_new,
                            reply=_zitate(db, [r], user).get(r.id))
        # Gleicher Text in einem ANDEREN Raum -> Cross-Room-Spam blocken.
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Bitte denselben Text nicht in mehrere Räume posten.",
        )
    # Store-Pruefroboter: Nachricht gar nicht erst zeigen und das Wegwerf-Konto ausblenden
    # (s. `_ist_store_testroboter`). Bewusst KEIN Fehler nach aussen — der Roboter soll seinen
    # Durchlauf normal beenden, sonst meldet der Pre-Launch-Report einen Fehler in unserer App.
    roboter = _ist_store_testroboter(db, user, text)
    m = models.ChatMessage(scope=scope, user_id=user.id, text=text, hidden=roboter, reply_to_id=reply_to)
    db.add(m)
    if roboter:
        user.hidden = True
        log.info("Store-Testroboter erkannt: u%s (%s) in %s — Konto ausgeblendet",
                 user.id, user.email, scope)
    db.flush()
    for i, p in enumerate(fotos):
        p.message_id = m.id
        p.sort = i
    # Eigene Nachricht gilt als gelesen; Raum nicht mehr „verlassen".
    st = _state(db, user.id, scope)
    st.last_read_id = m.id
    st.left = False
    st.updated_at = datetime.now(timezone.utc)
    # DM: der Empfänger bekommt sofort einen Raum-State (Inbox + Push standardmäßig an),
    # damit die Direktnachricht auch ohne vorheriges Öffnen ankommt.
    if _other_id is not None:
        rst = db.query(models.ChatRoomState).filter_by(user_id=_other_id, scope=scope).first()
        if rst is None:
            db.add(models.ChatRoomState(user_id=_other_id, scope=scope, last_read_id=0, push=True))
        elif rst.left:
            rst.left = False
    db.commit()
    db.refresh(m)
    if _kommentar_session is not None:
        _kommentar_push(db, m, user, _kommentar_session)
    else:
        _notify_subscribers(db, m, user)
    return _msg_out(m, user.display_name, user.avatar_url, user.id, is_new,
                    photos=_photos_for(db, [m.id]).get(m.id), reply=_zitate(db, [m], user).get(m.id))


@router.post("/photos")
async def upload_chat_photo(
    file: UploadFile = File(...),
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Ein Bild fuer eine Chat-Nachricht hochladen — VOR dem Senden (Vorschau im Eingabefeld).
    Vorerst nur Admins, fuer alle per Schalter (schalter.py). Gleiche Aufbereitung wie Spot-Fotos: verkleinert, WebP, ohne EXIF/GPS."""
    if not darf_chat_fotos(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bilder im Chat sind noch nicht freigeschaltet")
    from ..media import ImageError, MAX_UPLOAD_BYTES, save_image, thumb_url
    raw = await file.read(MAX_UPLOAD_BYTES + 1)  # nie mehr als die Grenze + 1 Byte in den Speicher (Security-Review 29.10.2026)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Bild zu gross")
    try:
        url = save_image(raw, subdir="chat", max_dim=1600, thumb_dim=480)
    except ImageError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    p = models.ChatPhoto(user_id=user.id, url=url)
    db.add(p)
    db.commit()
    return {"id": p.id, "url": url, "thumb_url": thumb_url(url)}


def _fotos_weg(db: Session, message_id: int) -> list[str]:
    """Bilder, Meldungen und Likes einer Nachricht aus der DB nehmen; die Bild-URLs zum Loeschen NACH dem Commit zurueck.
    Meldungen und Likes zeigen per Fremdschluessel auf die Nachricht — ohne das endete das Loeschen eines gemeldeten
    oder gelikten Kommentars mit einem Datenbankfehler (gefunden 03.12.2026)."""
    db.query(models.ChatReport).filter(models.ChatReport.message_id == message_id).delete(synchronize_session=False)
    db.query(models.ChatLike).filter(models.ChatLike.message_id == message_id).delete(synchronize_session=False)
    urls = []
    for p in db.query(models.ChatPhoto).filter(models.ChatPhoto.message_id == message_id).all():
        urls.append(p.url)
        db.delete(p)
    db.flush()
    return urls


def _kommentar_push(db: Session, m: models.ChatMessage, author: models.User, s: models.Session) -> None:
    """Kommentar: Push nur an den Inhaber der Session (nicht an sich selbst), abschaltbar als Typ „comment"."""
    if s.user_id == author.id or not wants(db, s.user_id, "comment") or m.hidden:
        return
    send_push(db, s.user_id, f"💬 {_scope_label_db(db, m.scope)}",
              f"{author.display_name or 'Jemand'}: {m.text[:120] or '📷'}", f"/sessions/{s.id}#kommentare")


def _notify_subscribers(db: Session, m: models.ChatMessage, author: models.User) -> None:
    """Push an alle, die diesen Raum abonniert haben (außer dem Autor)."""
    subs = (
        db.query(models.ChatRoomState)
        .filter(models.ChatRoomState.scope == m.scope,
                models.ChatRoomState.push.is_(True),
                models.ChatRoomState.left.isnot(True),
                models.ChatRoomState.user_id != author.id)
        .all()
    )
    tid = _team_id(m.scope)
    if tid is not None:
        # Team-Chat: nur an aktive Mitglieder — wer ausgetreten ist, bekommt nichts mehr.
        from .. import teams as T
        aktive = set(T.mitglieder_ids(db, tid))
        subs = [st for st in subs if st.user_id in aktive]
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren"): kein Push an
    # Abonnenten, die mit dem Verfasser eine Sperre haben (beide Richtungen).
    _gesperrt = blocks.ids_fuer(db, author.id)
    if _gesperrt:
        subs = [st for st in subs if st.user_id not in _gesperrt]
    if not subs:
        return
    title = f"💬 {_scope_label_db(db, m.scope)}"
    body = f"{author.display_name or 'Jemand'}: {m.text[:120] or '📷'}"
    url = _scope_url(m.scope)
    for st in subs:
        if wants(db, st.user_id, "chat"):
            send_push(db, st.user_id, title, body, url)


@router.post("/{message_id}/report")
def report_message(
    message_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    m = db.get(models.ChatMessage, message_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden")
    # DMs: nur die Beteiligten (Security-Review 29.10.2026) — sonst konnten drei fremde Konten eine
    # 1:1-Nachricht per Meldung ausblenden lassen. Gleiche Antwort wie „gibt es nicht".
    try:
        _require_access(m.scope, user.id, db)
    except HTTPException:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden") from None
    if db.query(models.ChatReport).filter_by(message_id=message_id, user_id=user.id).first() is None:
        db.add(models.ChatReport(message_id=message_id, user_id=user.id))
        m.report_count = (m.report_count or 0) + 1
        if m.report_count >= AUTOHIDE_REPORTS:
            m.hidden = True
        db.commit()
    return {"ok": True, "report_count": m.report_count, "hidden": m.hidden}


@router.post("/{message_id}/like")
def like_message(
    message_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """👍 auf eine Chat-Nachricht umschalten (an/aus). Rückgabe: neuer Zustand + Anzahl."""
    from sqlalchemy import func
    m = db.get(models.ChatMessage, message_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden")
    # DMs: nur die Beteiligten (Security-Review 29.10.2026) — sonst konnten drei fremde Konten eine
    # 1:1-Nachricht per Meldung ausblenden lassen. Gleiche Antwort wie „gibt es nicht".
    try:
        _require_access(m.scope, user.id, db)
    except HTTPException:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden") from None
    existing = db.query(models.ChatLike).filter_by(message_id=message_id, user_id=user.id).first()
    if existing is not None:
        db.delete(existing); liked = False
    else:
        db.add(models.ChatLike(message_id=message_id, user_id=user.id)); liked = True
    db.commit()
    # 06.12.2026: Likes gesperrter Konten zaehlen fuer den Betrachter nicht (wie in list_messages).
    count = blocks.ohne(db.query(func.count()).select_from(models.ChatLike).filter_by(message_id=message_id),
                        models.ChatLike.user_id, blocks.ids_fuer(db, user)).scalar() or 0
    return {"liked": liked, "like_count": int(count)}


# Eigene Nachrichten dürfen innerhalb dieses Fensters bearbeitet/gelöscht werden.
EDIT_WINDOW_S = 3600  # 1 Stunde


def _own_editable(message_id: int, user: models.User, db: Session) -> models.ChatMessage:
    m = db.get(models.ChatMessage, message_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden")
    if m.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nicht deine Nachricht")
    created = m.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - created).total_seconds() > EDIT_WINDOW_S:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nachricht ist älter als 1 Stunde")
    return m


class EditIn(BaseModel):
    text: str = ""
    # Optional die KOMPLETTE neue Bildliste der Nachricht, in Reihenfolge (Jan, 30.09.2026: beim
    # Bearbeiten Bilder dazunehmen oder einzelne entfernen). Fehlt das Feld (alte Clients), bleiben
    # die Bilder unangetastet.
    photo_ids: list[int] | None = None


@router.patch("/{message_id}")
def edit_message(
    message_id: int, body: EditIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Eigene Nachricht bearbeiten (nur innerhalb 1 h)."""
    m = _own_editable(message_id, user, db)
    text = (body.text or "").strip()[:2000]
    weg_urls: list[str] = []
    if body.photo_ids is not None:
        ids = list(dict.fromkeys(body.photo_ids))[:MAX_CHAT_FOTOS]
        bisher = {p.id: p for p in db.query(models.ChatPhoto).filter(models.ChatPhoto.message_id == m.id).all()}
        neu_ids = [i for i in ids if i not in bisher]
        if neu_ids and not darf_chat_fotos(user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bilder im Chat sind noch nicht freigeschaltet")
        neue = {p.id: p for p in (db.query(models.ChatPhoto)
                .filter(models.ChatPhoto.id.in_(neu_ids), models.ChatPhoto.user_id == user.id,
                        models.ChatPhoto.message_id.is_(None)).all() if neu_ids else [])}
        if len(neue) != len(neu_ids):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekanntes oder schon versandtes Bild")
        for pid, p in bisher.items():          # nicht mehr in der Liste -> weg (Datei nach dem Commit)
            if pid not in ids:
                weg_urls.append(p.url)
                db.delete(p)
        for i, pid in enumerate(ids):
            p = bisher.get(pid) or neue[pid]
            p.message_id = m.id
            p.sort = i
        hat_bilder = bool(ids)
    else:
        hat_bilder = _hat_fotos(db, m.id)
    if not text and not hat_bilder:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Leerer Text")
    m.text = text
    db.commit()
    from ..media import delete_media
    for u in weg_urls:
        delete_media(u)
    return {"ok": True, "id": m.id, "text": m.text, "photos": _photos_for(db, [m.id]).get(m.id, [])}


@router.put("/{message_id}")
def edit_message_put(
    message_id: int, body: EditIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """PUT-Alias zu edit_message — native Clients (Android HttpURLConnection) koennen kein PATCH."""
    return edit_message(message_id, body, user, db)


@router.delete("/{message_id}")
def delete_message(
    message_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Eigene Nachricht löschen (nur innerhalb 1 h). Unter der EIGENEN Session darf der Inhaber jeden Kommentar
    loeschen, ohne Zeitgrenze (Hausrecht, app/kommentare.py)."""
    m = db.get(models.ChatMessage, message_id)
    s = kommentare.session_fuer(db, m.scope) if m is not None else None
    if not (m is not None and s is not None and s.user_id == user.id and m.user_id != user.id):
        m = _own_editable(message_id, user, db)
    urls = _fotos_weg(db, m.id)
    db.delete(m)
    db.commit()
    from ..media import delete_media
    for u in urls:
        delete_media(u)
    return {"ok": True, "id": message_id}


def _require_admin(user: models.User) -> None:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nur für Admins")


class HideIn(BaseModel):
    hidden: bool


@router.post("/{message_id}/hide")
def set_hidden(
    message_id: int, body: HideIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Admin: Nachricht aus-/einblenden (Freigeben einer gemeldeten Nachricht)."""
    _require_admin(user)
    m = db.get(models.ChatMessage, message_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden")
    m.hidden = bool(body.hidden)
    db.commit()
    return {"ok": True, "id": m.id, "hidden": m.hidden}


@router.post("/{message_id}/dismiss-reports")
def dismiss_reports(
    message_id: int,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Admin: Meldungen einer Nachricht als unbegründet verwerfen -> Zähler/Meldungen leeren,
    Nachricht bleibt sichtbar. Fällt danach aus der Prüfliste (report_count = 0)."""
    _require_admin(user)
    m = db.get(models.ChatMessage, message_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nachricht nicht gefunden")
    db.query(models.ChatReport).filter_by(message_id=message_id).delete()
    m.report_count = 0
    db.commit()
    return {"ok": True, "id": m.id}


@router.get("/reported")
def list_reported(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Admin: alle gemeldeten Nachrichten (report_count > 0), neueste zuerst."""
    _require_admin(user)
    rows = (
        db.query(models.ChatMessage, owner_label_sql(models.User), models.User.avatar_url,
                 models.User.created_at)
        .join(models.User, models.ChatMessage.user_id == models.User.id)
        .filter(models.ChatMessage.report_count > 0)
        .order_by(models.ChatMessage.report_count.desc(), models.ChatMessage.id.desc())
        .limit(200).all()
    )
    out = []
    for m, name, avatar, created in rows:
        d = _msg_out(m, name, avatar, user.id, is_new_account(created))
        d["scope"] = m.scope
        out.append(d)
    return out


class ReadonlyIn(BaseModel):
    user_id: int
    readonly: bool


@router.post("/moderation/readonly")
def set_readonly(
    body: ReadonlyIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Admin: einen Nutzer im Chat auf read-only setzen / wieder freigeben."""
    _require_admin(user)
    target = db.get(models.User, body.user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer nicht gefunden")
    target.chat_readonly = bool(body.readonly)
    db.commit()
    return {"ok": True, "user_id": target.id, "chat_readonly": target.chat_readonly}


# --- Mitgliedschaft / Unread / Verlassen / Push-Abo -------------------------

class ReadIn(BaseModel):
    scope: str
    up_to: int


@router.post("/read")
def mark_read(
    body: ReadIn, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Lesestand setzen (Chat-Komponente meldet die höchste gesehene id)."""
    _check_scope(body.scope)
    body.scope = _canon_scope(db, body.scope)
    _require_access(body.scope, user.id, db)
    st = _state(db, user.id, body.scope)
    if st.last_read_id is None or body.up_to > st.last_read_id:
        st.last_read_id = body.up_to
    st.left = False
    st.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "last_read_id": st.last_read_id}


@router.post("/leave")
def leave_room(
    scope: str = Query(...), user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Chatraum verlassen — taucht nicht mehr in „meine Chats"/Unread auf."""
    _check_scope(scope)
    scope = _canon_scope(db, scope)
    _require_access(scope, user.id, db)
    st = _state(db, user.id, scope)
    st.left = True
    st.push = False
    st.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


class SubIn(BaseModel):
    scope: str
    on: bool


@router.post("/subscribe")
def subscribe_room(
    body: SubIn, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Push-Benachrichtigung für neue Nachrichten in diesem Raum an/aus."""
    _check_scope(body.scope)
    body.scope = _canon_scope(db, body.scope)
    _require_access(body.scope, user.id, db)
    st = _state(db, user.id, body.scope)
    st.push = bool(body.on)
    if body.on:
        st.left = False
    st.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "push": st.push}


@router.get("/state")
def room_state(
    scope: str = Query(...), user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Status des aktuellen Raums für den Nutzer (Abo/verlassen/Lesestand)."""
    _check_scope(scope)
    scope = _canon_scope(db, scope)
    _require_access(scope, user.id, db)
    st = db.query(models.ChatRoomState).filter_by(user_id=user.id, scope=scope).first()
    k = _weiter_an(db, scope, user)
    # LESEBESTAETIGUNG, nur im 1:1 (Jan, 01.10.2026: „lesebestaetigungs-doppel-haken wie in WhatsApp,
    # aber nur im 1:1"): bis zu welcher Nachricht das Gegenueber gelesen hat. Der Lesestand wird nur
    # bei SICHTBAREM Chat gesetzt (Chat.tsx), damit ✓✓ nicht von einem Hintergrund-Tab kommt.
    gelesen_bis = None
    parts = _dm_parts(scope)
    if parts is not None and user.id in parts:
        other = parts[1] if user.id == parts[0] else parts[0]
        ost = db.query(models.ChatRoomState).filter_by(user_id=other, scope=scope).first()
        gelesen_bis = int(ost.last_read_id) if ost and ost.last_read_id else 0
    return {
        "gelesen_bis": gelesen_bis,
        "scope": scope,
        "push": bool(st and st.push),
        "left": bool(st and st.left),
        "last_read_id": (st.last_read_id if st else 0),
        # 1:1 mit dem Bot: statt Eingabefeld „Antworten bitte direkt an <Name>" (s. `_weiter_an`).
        "weiter_an": ({"id": k.id, "name": k.display_name, "avatar_url": k.avatar_url} if k else None),
    }


@router.get("/rooms")
def my_rooms(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """„Meine Chats" mit Ungelesen-Zähler + letzter Nachricht. Verlassene ausgeblendet."""
    from sqlalchemy import func

    # Nachrichten ausgeblendeter Testkonten sind für andere unsichtbar (wie in list_messages)
    # -> dürfen weder als „letzte Nachricht" noch als Ungelesen zählen (sonst ein (1)-Badge,
    # das nie wegklickbar ist, weil die Nachricht gar nicht angezeigt wird).
    _visible_author = or_(models.User.hidden.isnot(True), models.User.id == user.id)
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend …"): Nachrichten gesperrter Konten (beide Richtungen)
    # sind in der Liste unsichtbar -> weder „letzte Nachricht" noch Ungelesen.
    from sqlalchemy import and_
    _visible_author = and_(_visible_author, blocks.bedingung(models.ChatMessage.user_id, blocks.ids_fuer(db, user)))

    states = (
        db.query(models.ChatRoomState)
        .filter(models.ChatRoomState.user_id == user.id, models.ChatRoomState.left.isnot(True))
        .all()
    )
    out = []
    for st in states:
        # Session-Chats vorerst ausgeblendet; globalen Raum unten separat (immer oben) behandeln.
        if st.scope.startswith(("session:", "global:", "fed:")):
            continue
        # Team-Chat nur, solange man aktives Mitglied ist (sonst stuende die letzte Nachricht hier).
        if _team_id(st.scope) is not None:
            from .. import teams as T
            if not T.aktiv(T.mitglied(db, _team_id(st.scope), user.id)):
                continue
        last = (
            db.query(models.ChatMessage)
            .join(models.User, models.ChatMessage.user_id == models.User.id)
            .filter(models.ChatMessage.scope == st.scope, models.ChatMessage.hidden.isnot(True),
                    _visible_author)
            .order_by(models.ChatMessage.id.desc())
            .first()
        )
        if last is None:
            continue
        unread = (
            db.query(func.count(models.ChatMessage.id))
            .join(models.User, models.ChatMessage.user_id == models.User.id)
            .filter(models.ChatMessage.scope == st.scope,
                    models.ChatMessage.hidden.isnot(True),
                    models.ChatMessage.user_id != user.id,
                    _visible_author,
                    models.ChatMessage.id > st.last_read_id)
            .scalar()
        ) or 0
        row = {
            "scope": st.scope,
            "kind": st.scope.split(":", 1)[0],   # spot | dm | session
            "label": _scope_label_db(db, st.scope, user.id),
            "url": _scope_url(st.scope),
            "push": st.push,
            "unread": int(unread),
            "last_text": last.text[:120],
            "last_photo": _hat_fotos(db, last.id),
            "last_at": last.created_at.isoformat() if last.created_at else None,
        }
        parts = _dm_parts(st.scope)
        if parts is not None:
            oid = parts[1] if user.id == parts[0] else parts[0]
            ou = db.get(models.User, oid)
            row["other"] = {"id": oid, "name": ou.display_name if ou else None,
                            "avatar_url": ou.avatar_url if ou else None}
        out.append(row)
    out.sort(key=lambda r: (r["unread"] > 0, r["last_at"] or ""), reverse=True)

    # Globaler Community-Chat: IMMER ganz oben — außer der Nutzer hat ihn verlassen.
    # Neue Nutzer haben keinen State-Eintrag -> gelten als „drin" (unread 0, kein Push).
    gst = db.query(models.ChatRoomState).filter_by(user_id=user.id, scope=GLOBAL_SCOPE).first()
    if not (gst and gst.left):
        glast = (
            db.query(models.ChatMessage)
            .join(models.User, models.ChatMessage.user_id == models.User.id)
            .filter(models.ChatMessage.scope == GLOBAL_SCOPE,
                    models.ChatMessage.hidden.isnot(True), _visible_author)
            .order_by(models.ChatMessage.id.desc()).first()
        )
        gunread = 0
        if gst:
            gunread = (
                db.query(func.count(models.ChatMessage.id))
                .join(models.User, models.ChatMessage.user_id == models.User.id)
                .filter(models.ChatMessage.scope == GLOBAL_SCOPE,
                        models.ChatMessage.hidden.isnot(True),
                        models.ChatMessage.user_id != user.id, _visible_author,
                        models.ChatMessage.id > gst.last_read_id)
                .scalar()
            ) or 0
        out.insert(0, {
            "scope": GLOBAL_SCOPE, "kind": "global",
            "label": _scope_label_db(db, GLOBAL_SCOPE, user.id),
            "url": _scope_url(GLOBAL_SCOPE),
            "push": bool(gst and gst.push),
            "unread": int(gunread),
            "last_text": glast.text[:120] if glast else "",
            "last_photo": _hat_fotos(db, glast.id) if glast else False,
            "last_at": glast.created_at.isoformat() if glast and glast.created_at else None,
        })
    return out


def _bot_user(db: Session) -> models.User:
    """Der Bot-Account (KI-Assistent), der unter eigenem Namen antwortet.

    Auflösung über die E-Mail aus der Konfiguration — bewusst NICHT über eine
    hartkodierte ID, damit Dev/Prod und ein späterer Account-Wechsel gleich laufen.
    """
    from sqlalchemy import func as _f

    from ..config import get_settings

    email = (getattr(get_settings(), "bot_email", "") or "").strip()
    u = None
    if email:
        u = db.query(models.User).filter(_f.lower(models.User.email) == email.lower()).first()
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bot-Account konfiguriert")
    return u


def _kontakt_user(db: Session) -> models.User | None:
    """Wer Antworten an den Bot-Account bekommt: Jan. Per `KONTAKT_EMAIL` in server/.env, sonst
    der aelteste Admin, der nicht der Bot ist (keine Adresse im oeffentlichen Repo)."""
    import os

    from sqlalchemy import func as _f
    email = os.environ.get("KONTAKT_EMAIL", "").strip()
    if email:
        u = db.query(models.User).filter(_f.lower(models.User.email) == email.lower()).first()
        if u is not None:
            return u
    from ..config import get_settings
    bot_email = (getattr(get_settings(), "bot_email", "") or "").lower()
    return (db.query(models.User)
            .filter(models.User.is_admin.is_(True), _f.lower(models.User.email) != bot_email)
            .order_by(models.User.id.asc()).first())


def _weiter_an(db: Session, scope: str, user: models.User) -> models.User | None:
    """1:1-Chat MIT DEM BOT-ACCOUNT? Dann der Mensch, an den Antworten gehen sollen.

    Jan, 01.10.2026: „antworten an dich sollten einfach in meinem 1:1 chat landen, bzw. anstelle
    des input-feldes unten ein link sein 'Antworten bitte direkt an Jan' … dann ist jedem klar das
    hier kein ki-agent automatisch antwortet". Die Clients zeigen statt des Eingabefelds den Link
    (Feld `weiter_an` in /state); wer mit einer aelteren App trotzdem schreibt, dessen Nachricht
    landet per `post_message` direkt im 1:1 mit Jan. Fuer den Bot selbst gilt das nicht — er
    antwortet weiter in seinen Raeumen (scripts/bot-post.py).
    """
    parts = _dm_parts(scope)
    if parts is None:
        return None
    try:
        bot = _bot_user(db)
    except HTTPException:
        return None
    if bot.id not in parts or user.id == bot.id:
        return None
    k = _kontakt_user(db)
    if k is None or k.id == user.id or k.id == bot.id:
        return None
    return k


@router.get("/bot/rooms")
def bot_rooms(
    _admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Nur Admin: alle Räume, in denen der Bot geschrieben hat — Audit-Sicht.

    Absichtlich NUR die Räume des Bots: `_require_access` bleibt unangetastet, ein Admin
    bekommt hierüber keinen Zugang zu fremden DMs untereinander.
    """
    from sqlalchemy import func

    bot = _bot_user(db)
    rows = (
        db.query(models.ChatMessage.scope,
                 func.count(models.ChatMessage.id).label("n"),
                 func.max(models.ChatMessage.id).label("last_id"))
        .filter(models.ChatMessage.user_id == bot.id)
        .group_by(models.ChatMessage.scope)
        .all()
    )
    out = []
    for scope, n, last_id in rows:
        last = db.get(models.ChatMessage, last_id)
        # Gesamtzahl im Raum (beide Seiten), damit man Verhältnis Bot/Nutzer sieht.
        total = (
            db.query(func.count(models.ChatMessage.id))
            .filter(models.ChatMessage.scope == scope).scalar()
        ) or 0
        row = {
            "scope": scope,
            "kind": scope.split(":", 1)[0],
            "label": _scope_label_db(db, scope, bot.id),
            "url": _scope_url(scope),
            "bot_count": int(n),
            "total_count": int(total),
            "last_text": (last.text or "")[:120] if last else "",
            "last_at": last.created_at.isoformat() if last and last.created_at else None,
        }
        parts = _dm_parts(scope)
        if parts is not None:
            oid = parts[1] if bot.id == parts[0] else parts[0]
            ou = db.get(models.User, oid)
            row["other"] = {"id": oid,
                            "name": owner_label(ou.display_name, ou.id) if ou else None,
                            "avatar_url": ou.avatar_url if ou else None}
        out.append(row)
    out.sort(key=lambda r: r["last_at"] or "", reverse=True)
    return {"bot": {"id": bot.id, "name": owner_label(bot.display_name, bot.id)},
            "rooms": out}


@router.get("/bot/messages")
def bot_messages(
    scope: str = Query(...), limit: int = 200,
    _admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> list[dict]:
    """Nur Admin: der Verlauf EINES Bot-Raums, beide Seiten, rein lesend.

    Ein DM-Scope wird nur herausgegeben, wenn der Bot selbst daran beteiligt ist —
    sonst wäre das eine Hintertür in fremde Privatchats.
    """
    _check_scope(scope)
    scope = _canon_scope(db, scope)
    bot = _bot_user(db)
    parts = _dm_parts(scope)
    if parts is not None and bot.id not in parts:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Kein Bot-Chat")
    if parts is None:
        # Öffentlicher Raum: nur zeigen, wenn der Bot dort überhaupt geschrieben hat.
        wrote = (db.query(models.ChatMessage.id)
                 .filter(models.ChatMessage.scope == scope,
                         models.ChatMessage.user_id == bot.id).first())
        if wrote is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Kein Bot-Chat")
    lim = min(max(limit, 1), 500)
    rows = (
        db.query(models.ChatMessage, owner_label_sql(models.User), models.User.avatar_url)
        .join(models.User, models.ChatMessage.user_id == models.User.id)
        .filter(models.ChatMessage.scope == scope)
        .order_by(models.ChatMessage.id.desc()).limit(lim).all()
    )
    fotos = _photos_for(db, [m.id for m, _n, _a in rows])
    # Im 1:1-Chat: bis wohin der Nutzer gelesen hat — damit man vor einer Korrektur sieht, ob er die Nachricht schon kennt.
    gelesen_bis = None
    if parts is not None:
        oid = parts[1] if bot.id == parts[0] else parts[0]
        st = db.query(models.ChatRoomState).filter_by(user_id=oid, scope=scope).first()
        gelesen_bis = st.last_read_id if st else 0
    return [{"id": m.id, "user_id": m.user_id, "name": name, "avatar_url": avatar,
             "text": m.text, "hidden": bool(m.hidden), "is_bot": m.user_id == bot.id,
             "created_at": m.created_at.isoformat() if m.created_at else None,
             "photos": fotos.get(m.id, []),
             **({"read": m.id <= gelesen_bis} if gelesen_bis is not None and m.user_id == bot.id else {})}
            for m, name, avatar in reversed(rows)]


def _bot_nachricht(db: Session, message_id: int) -> models.ChatMessage:
    """Eine Nachricht DES BOTS — nur die darf ein Admin hierueber aendern, keine fremde."""
    m = db.get(models.ChatMessage, message_id)
    if m is None or m.user_id != _bot_user(db).id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Bot-Nachricht")
    return m


class BotEditIn(BaseModel):
    text: str


@router.patch("/bot/messages/{message_id}")
def bot_edit(
    message_id: int, body: BotEditIn,
    _admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Nur Admin: Text einer Bot-Nachricht korrigieren (Jan, 23.11.2026: schnelle Korrekturen aus dem Bot-Reiter).
    Ohne die 1-h-Grenze eigener Nachrichten — ob der Nutzer sie schon gelesen hat, zeigt `read` in /bot/messages."""
    m = _bot_nachricht(db, message_id)
    text = (body.text or "").strip()[:2000]
    if not text and not _hat_fotos(db, m.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Leerer Text")
    m.text = text
    db.commit()
    return {"ok": True, "id": m.id, "text": m.text}


@router.delete("/bot/messages/{message_id}")
def bot_delete(
    message_id: int,
    _admin: models.User = Depends(current_admin), db: Session = Depends(get_db),
) -> dict:
    """Nur Admin: eine Bot-Nachricht loeschen (samt Bildern)."""
    m = _bot_nachricht(db, message_id)
    urls = _fotos_weg(db, m.id)
    db.delete(m)
    db.commit()
    from ..media import delete_media
    for u in urls:
        delete_media(u)
    return {"ok": True, "id": message_id}


def _visible_author_fuer(user: models.User, gesperrt: set[int] | None = None):
    """Nachrichten ausgeblendeter Nutzer sind fuer alle unsichtbar — ausser fuer sie selbst.

    Dieselbe Regel wie in `liste()`; hier als Funktion, weil sie am 19.09.2026 in zwei
    Uebersichten gefehlt hat (`/active`, `/all-spots`). Ein `hidden`-Konto blieb dort im Zaehler
    und mit seinem Text in der Vorschau sichtbar, obwohl der Chatraum selbst nichts mehr zeigte.
    """
    from sqlalchemy import and_
    # 06.12.2026: mit `gesperrt` (blocks.ids_fuer) auch ohne Nachrichten gesperrter Konten — wie list_messages.
    return and_(or_(models.User.hidden.isnot(True), models.User.id == user.id),
                blocks.bedingung(models.ChatMessage.user_id, gesperrt or set()))


@router.get("/active")
def active_rooms(
    hours: int = 48, limit: int = 3,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Aktivste Chaträume der letzten `hours` Stunden — OHNE die eigenen (in denen
    der Nutzer Mitglied ist), nach Nachrichtenzahl sortiert (Entdeckung)."""
    from sqlalchemy import func

    since = datetime.now(timezone.utc) - timedelta(hours=min(max(hours, 1), 168))
    gesperrt = blocks.ids_fuer(db, user)   # 06.12.2026, s. _visible_author_fuer
    mine = {
        r[0] for r in db.query(models.ChatRoomState.scope)
        .filter(models.ChatRoomState.user_id == user.id,
                models.ChatRoomState.left.isnot(True)).all()
    }
    # Ausgeblendete VERFASSER zaehlen hier genauso wenig wie ausgeblendete Nachrichten. Ohne den
    # Join stand am 19.09.2026 der Text eines Play-Store-Testroboters als Vorschau eines
    # Spot-Chats und wurde in den Zaehler eingerechnet — die Liste selbst (`liste()`, oben)
    # filtert den Verfasser laengst, diese beiden Uebersichten nicht.
    rows = (
        db.query(models.ChatMessage.scope, func.count(models.ChatMessage.id).label("n"))
        .join(models.User, models.User.id == models.ChatMessage.user_id)
        .filter(models.ChatMessage.hidden.isnot(True), models.ChatMessage.created_at >= since,
                _visible_author_fuer(user, gesperrt))
        .group_by(models.ChatMessage.scope)
        .order_by(func.count(models.ChatMessage.id).desc())
        .all()
    )
    out = []
    for scope, n in rows:
        # Private DMs, Team-Chats + Session- + globaler Chat nie in der Spot-Entdeckung zeigen.
        if (scope in mine or scope.startswith("session:") or privater_raum(scope)
                or scope.startswith("global:")):
            continue
        last = (
            db.query(models.ChatMessage)
            .join(models.User, models.User.id == models.ChatMessage.user_id)
            .filter(models.ChatMessage.scope == scope, models.ChatMessage.hidden.isnot(True),
                    _visible_author_fuer(user, gesperrt))
            .order_by(models.ChatMessage.id.desc()).first()
        )
        out.append({
            "scope": scope, "label": _scope_label_db(db, scope, user.id), "url": _scope_url(scope),
            "messages": int(n),
            "last_text": last.text[:120] if last else "",
            "last_photo": _hat_fotos(db, last.id) if last else False,
            "last_at": last.created_at.isoformat() if last and last.created_at else None,
        })
        if len(out) >= min(max(limit, 1), 20):
            break
    return out


@router.get("/all-spots")
def all_spot_chats(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """ALLE Spot-Chats mit mind. einer sichtbaren Nachricht — für die Auswahl-Box, damit jeder
    in jeden Spot-Chat schauen kann. Neueste Aktivität zuerst."""
    from sqlalchemy import func

    rows = (
        db.query(models.ChatMessage.scope,
                 func.count(models.ChatMessage.id).label("n"),
                 func.max(models.ChatMessage.created_at).label("last"))
        .join(models.User, models.User.id == models.ChatMessage.user_id)
        .filter(models.ChatMessage.hidden.isnot(True), models.ChatMessage.scope.like("spot:%"),
                _visible_author_fuer(user, blocks.ids_fuer(db, user)))
        .group_by(models.ChatMessage.scope)
        .order_by(func.max(models.ChatMessage.created_at).desc())
        .all()
    )
    return [
        {"scope": s, "label": _scope_label_db(db, s, user.id), "url": _scope_url(s), "messages": int(n)}
        for s, n, _last in rows
    ]


# ----------------------------- 1:1-Direktnachrichten -----------------------------
ONLINE_FENSTER_S = 150   # online = Request in den letzten 2,5 min (Drosselung 60 s + Polling-Takt)


@router.get("/online")
def wer_ist_online(
    ids: str = Query("", description="kommagetrennte Nutzer-IDs, hoechstens 200"),
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Welche dieser Nutzer sind GERADE online? Fuer den gruenen Punkt am Profilbild.

    Jan, 01.10.2026: „ueberall wo das profilbild angezeigt wird", „egal ob app oder web". Die
    Clients sammeln die IDs der sichtbaren Profilbilder und fragen hoechstens minuetlich in EINEM
    Aufruf — so muss keine der vielen Listen-Antworten ein eigenes Feld bekommen.

    NICHT gemeldet wird, wer den Punkt im Profil abgeschaltet hat (`show_online`), wer unter 13 ist
    (`social_allowed`), versteckte Testkonten, Blockierte (in beide Richtungen) und der KI-Account:
    der „waere" sonst online, sobald ein Skript unter ihm postet — genau der Eindruck, den der
    Link „Antworten bitte direkt an Jan" vermeiden soll.
    """
    try:
        wunsch = {int(x) for x in ids.split(",") if x.strip()}
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "ids: Zahlen, kommagetrennt")
    wunsch = set(list(wunsch)[:200])
    if not wunsch:
        return {"online": []}
    grenze = datetime.now(timezone.utc) - timedelta(seconds=ONLINE_FENSTER_S)
    q = (db.query(models.User.id)
         .filter(models.User.id.in_(wunsch), models.User.online_at >= grenze,
                 models.User.show_online.isnot(False), models.User.social_allowed.isnot(False),
                 models.User.hidden.isnot(True), models.User.blocked.isnot(True)))
    try:
        q = q.filter(models.User.id != _bot_user(db).id)
    except HTTPException:
        pass
    kandidaten = [r[0] for r in q.all()]
    if kandidaten:
        from sqlalchemy import and_
        gesperrt = {r[0] for r in db.query(models.UserBlock.blocked_id).filter(
                        models.UserBlock.blocker_id == user.id, models.UserBlock.blocked_id.in_(kandidaten))}
        gesperrt |= {r[0] for r in db.query(models.UserBlock.blocker_id).filter(
                        models.UserBlock.blocked_id == user.id, models.UserBlock.blocker_id.in_(kandidaten))}
        kandidaten = [i for i in kandidaten if i not in gesperrt]
    return {"online": sorted(kandidaten)}


@router.get("/dm")
def dm_open(user_id: int = Query(...), user: models.User = Depends(current_user),
            db: Session = Depends(get_db)) -> dict:
    """Scope für den 1:1-Chat mit user_id (deterministisch dm:<min>-<max>) + Infos zum Gegenüber."""
    other = db.get(models.User, user_id)
    if other is None or other.id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger Empfänger")
    a, b = sorted([user.id, other.id])
    return {
        "scope": f"dm:{a}-{b}",
        "other": {"id": other.id, "name": other.display_name, "avatar_url": other.avatar_url},
        "blocked": _blocked_between(db, user.id, other.id),
    }


@router.get("/users")
def search_users(q: str = Query(..., min_length=1), user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> list[dict]:
    """Nutzersuche für den DM-Start — NUR nach öffentlichem Anzeigenamen. E-Mail o. Ä.
    werden bewusst NICHT zurückgegeben (bleiben geheim)."""
    from sqlalchemy import func
    # Ohne Akzente/Bindestriche, Wort fuer Wort (app/suche.py): „helene" findet „Hélène".
    bed = _such(q, [models.User.display_name])
    rows = (db.query(models.User)
            .filter(models.User.display_name.isnot(None),
                    bed if bed is not None else models.User.id == -1,
                    models.User.id != user.id,
                    models.User.hidden.isnot(True),
                    models.User.blocked.isnot(True))
            .order_by(models.User.display_name).limit(15).all())
    return [{"id": u.id, "display_name": u.display_name, "avatar_url": u.avatar_url} for u in rows]


class BlockIn(BaseModel):
    user_id: int


@router.post("/block")
def block_user(body: BlockIn, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    if body.user_id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nicht sich selbst blockieren")
    # Admins sind nicht blockierbar (06.12.2026, app/blocks.py) — sonst entzoege sich ein Nutzer der Moderation
    ziel = db.get(models.User, body.user_id)
    if ziel is not None and ziel.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins können nicht blockiert werden")
    if not db.query(models.UserBlock.id).filter_by(blocker_id=user.id, blocked_id=body.user_id).first():
        db.add(models.UserBlock(blocker_id=user.id, blocked_id=body.user_id))
        db.commit()
    return {"ok": True, "blocked": True}


@router.delete("/block/{user_id}")
def unblock_user(user_id: int, user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    db.query(models.UserBlock).filter_by(blocker_id=user.id, blocked_id=user_id).delete()
    db.commit()
    return {"ok": True, "blocked": False}


@router.get("/blocks")
def my_blocks(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Von mir blockierte Nutzer (für die UI-Anzeige/Entblocken)."""
    out = []
    for b in db.query(models.UserBlock).filter_by(blocker_id=user.id).all():
        u = db.get(models.User, b.blocked_id)
        out.append({"id": b.blocked_id, "display_name": u.display_name if u else None,
                    "avatar_url": u.avatar_url if u else None})
    return out
