"""Blockieren wirkt rueckwirkend (06.12.2026): „blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren".

Bis dahin verhinderte eine Sperre (`user_blocks`) nur NEUES zwischen zwei Konten (DMs, Kommentare, Freundschaft,
Uebertragung). Jetzt sieht ein Betrachter von jemandem, mit dem eine Sperre besteht — in BEIDE Richtungen, wie
ueberall sonst („Sperren in beide Richtungen") —, gar nichts mehr: keine Chat-Nachrichten (alle Raeume, auch alte),
keine Likes in den Zahlen, keine Sessions in Feeds/Listen, die Session selbst nicht (404).

Bewusst NICHT gefiltert: Bestenlisten, Rekorde, Ranglisten, Event-Wertungen (faire Wertung fuer alle) und die
Admin-Bereiche (/api/admin/…, eigene Abfragen ohne diesen Helfer). In den NORMALEN Ansichten gilt die Sperre auch fuer
Admins (Jan 06.12.2026: „admin-ausnahmen machen wir glaube nicht"). Dafuer sind Admins NICHT blockierbar (Jan: „wer kann
denn mich dann sperren? auch andere admins? dann vielleicht doch admins unblockierbar machen") — sonst koennte ein Nutzer
sich durch eine Sperre der Moderation entziehen. /api/chat/block lehnt Admins ab; alte Sperren gegen Admins zaehlen nicht.

Partner-Knoten-Fahrer sind lokal Gast-/Schattenkonten; der Filter per Nutzer-ID deckt sie mit ab.
"""
from __future__ import annotations

from sqlalchemy import func, or_, true
from sqlalchemy.orm import Session

from . import models


def ids_fuer(db: Session, viewer: models.User | int | None) -> set[int]:
    """Alle Nutzer-IDs, mit denen fuer `viewer` eine Sperre besteht (er hat sie blockiert ODER sie ihn).
    Eine kleine Abfrage ueber zwei indizierte Spalten. Gilt fuer alle, auch Admins (06.12.2026)."""
    if viewer is None:
        return set()
    if isinstance(viewer, models.User):
        vid = viewer.id
    else:
        vid = int(viewer)
    B = models.UserBlock
    out: set[int] = set()
    for a, b in db.query(B.blocker_id, B.blocked_id).filter(or_(B.blocker_id == vid, B.blocked_id == vid)).all():
        out.add(b if a == vid else a)
    out.discard(vid)
    if out:     # Sperren gegen Admins zaehlen nicht (Admins sind nicht blockierbar, s. oben)
        out -= {i for (i,) in db.query(models.User.id).filter(models.User.id.in_(out), models.User.is_admin.is_(True))}
    if out and db.query(models.User.is_admin).filter_by(id=vid).scalar():
        # ... und wer einen Admin „blockiert" hat (Altbestand), wird fuer den Admin dadurch nicht unsichtbar;
        # die eigenen Sperren des Admins gelten weiter
        out -= {a for (a,) in db.query(B.blocker_id).filter(B.blocked_id == vid, B.blocker_id.in_(out))}
        out |= {b for (b,) in db.query(B.blocked_id).filter(B.blocker_id == vid)} - {vid}
    return out


def bedingung(spalte, ids: set[int]):
    """SQL-Bedingung „Verfasser nicht gesperrt"; ohne Sperren `true()` (kein NOT IN)."""
    return spalte.notin_(ids) if ids else true()


def ohne(q, spalte, ids: set[int]):
    """`q` auf Zeilen eingrenzen, deren `spalte` (Nutzer-ID) nicht in `ids` liegt; ohne Sperren unveraendert."""
    return q.filter(spalte.notin_(ids)) if ids else q


def session_likes(db: Session, session_ids, viewer: models.User,
                  ids: set[int] | None = None) -> tuple[dict[int, int], set[int]]:
    """{session_id: Likes} + Menge der vom Betrachter gelikten — ohne Likes gesperrter Konten (06.12.2026)."""
    session_ids = list(session_ids)
    if not session_ids:
        return {}, set()
    if ids is None:
        ids = ids_fuer(db, viewer)
    L = models.SessionLike
    q = db.query(L.session_id, func.count()).filter(L.session_id.in_(session_ids))
    counts = dict(ohne(q, L.user_id, ids).group_by(L.session_id).all())
    mine = {sid for (sid,) in db.query(L.session_id)
            .filter(L.session_id.in_(session_ids), L.user_id == viewer.id).all()}
    return {k: int(v) for k, v in counts.items()}, mine
