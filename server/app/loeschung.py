"""Ein Nutzerkonto restlos loeschen — DSGVO.

WARUM ES DIESES MODUL GIBT (19.09.2026): `DELETE /api/auth/me` raeumte genau acht Tabellen ab,
waehrend **44 Fremdschluessel** auf `users` zeigen. Jede Loeschung eines Kontos, das je einen
Chatraum geoeffnet, ein Geraet verknuepft oder eine Rueckmeldung geschrieben hatte, endete
deshalb in einem `ForeignKeyViolation` und HTTP 500 — der Nutzer blieb in der Datenbank.

Schlimmer: `_purge_session` loescht die Rohdaten-Verzeichnisse MITTEN in der Transaktion. Beim
Rollback kamen die Zeilen zurueck, die Dateien nicht. Genau so geschehen bei Fahrer A am 18.09. (Fall 2026-09-19-l)
10:07: 142 Sessions verloren ihre GPS-Spuren, die Datenbankzeilen blieben stehen, das Konto
existiert weiter — und der Mensch dachte, er sei geloescht.

ZWEI REGELN, die daraus folgen:

1. **Erst die Datenbank, dann die Dateien.** Dateipfade werden gesammelt und ERST NACH einem
   erfolgreichen Commit entfernt. Schlaegt etwas fehl, ist nichts verloren.
2. **Die Aufraeumliste wird nicht gepflegt, sondern abgeleitet.** Eine von Hand gefuehrte Liste
   veraltet mit der naechsten neuen Tabelle — genau das ist hier passiert. Stattdessen laeuft der
   Code ueber die Metadaten aller Modelle und raeumt jeden Verweis auf `users.id` selbst ab:
   Spalte NOT NULL -> Zeile loeschen, Spalte nullable -> auf NULL setzen (so bleiben etwa
   Rekord-Historien erhalten, nur ohne Personenbezug).
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

from . import models, storage
from .media import delete_media


def _verweise_auf_users() -> list[tuple[object, object]]:
    """Alle (Tabelle, Spalte), die auf `users.id` zeigen — aus den Modellen abgeleitet.

    Dadurch faellt eine kuenftige Tabelle nicht mehr durchs Raster: sie wird automatisch
    mit abgeraeumt, sobald sie einen Fremdschluessel auf `users` hat.
    """
    raus = []
    for tabelle in models.Base.metadata.sorted_tables:
        if tabelle.name == "users":
            continue
        for spalte in tabelle.columns:
            for fk in spalte.foreign_keys:
                if fk.column.table.name == "users":
                    raus.append((tabelle, spalte))
    return raus


def _verweise_auf_sessions() -> list[tuple[object, object]]:
    """Alle (Tabelle, Spalte), die auf `sessions.id` zeigen — wie `_verweise_auf_users` abgeleitet."""
    raus = []
    for tabelle in models.Base.metadata.sorted_tables:
        if tabelle.name == "sessions":
            continue
        for spalte in tabelle.columns:
            for fk in spalte.foreign_keys:
                if fk.column.table.name == "sessions":
                    raus.append((tabelle, spalte))
    return raus


def _abhaengige_weg(db: Session, tabelle, bedingung) -> None:
    """Zeilen anderer Tabellen, die per Fremdschluessel auf die (gleich geloeschten) Zeilen von
    `tabelle` zeigen, die `bedingung` erfuellen: nullbar -> leeren, sonst loeschen."""
    pk = list(tabelle.primary_key.columns)
    if len(pk) != 1:
        return
    ids = select(pk[0]).where(bedingung)
    for andere in models.Base.metadata.sorted_tables:
        if andere is tabelle:
            continue
        for spalte in andere.columns:
            for fk in spalte.foreign_keys:
                if fk.column.table is tabelle:
                    if spalte.nullable:
                        db.execute(update(andere).where(spalte.in_(ids)).values({spalte.name: None}))
                    else:
                        db.execute(delete(andere).where(spalte.in_(ids)))


def session_verweise_weg(db: Session, session_id: int) -> None:
    """Alles, was auf EINE Session zeigt, abraeumen (nullbare Verweise leeren, sonst Zeile loeschen).

    Anlass 22.10.2026: `Session.chunks` ist eine Beziehung OHNE Kaskade. `db.delete(session)` setzte
    deshalb `ingest_chunks.session_id` auf NULL -> NotNullViolation. Jede Loeschung eines Kontos (bzw.
    harte Admin-Loeschung) mit einer per Uhr hochgeladenen Session scheiterte daran; die Tests legten
    nie Bloecke an. Vorher wurden hier nur 5 von 14 Verweis-Tabellen aufgezaehlt.
    Fotos (Dateien) raeumt der Aufrufer vorher selbst ab.
    """
    for tabelle, spalte in _verweise_auf_sessions():
        if spalte.nullable:
            db.execute(update(tabelle).where(spalte == session_id).values({spalte.name: None}))
        else:
            _abhaengige_weg(db, tabelle, spalte == session_id)      # z. B. Herzen an Kunstbildern dieser Session (22.12.2026)
            db.execute(delete(tabelle).where(spalte == session_id))
    # Kommentare (Chat-Raum `session:<id>`, app/kommentare.py) haengen nicht per Fremdschluessel an der Session und
    # fielen sonst als Waisen liegen. Ihre Bilder (Kommentar-Fotos sind nur Admins erlaubt) bleiben als Datei liegen.
    from . import kommentare
    kommentare.raum_loeschen(db, kommentare.scope(session_id))


def ordner_weg(d: Path) -> None:
    """Session-Ordner loeschen und nachsehen, ob er wirklich weg ist: laeuft in dem Augenblick der Packlauf (rohpaket.py), legt der sein
    roh.zip hinein und rmtree scheitert still (Security-Review 22.12.2026)."""
    import time
    for _ in range(5):
        shutil.rmtree(d, ignore_errors=True)
        if not d.exists():
            return
        time.sleep(1)
    log.error("Kontoloeschung: Ordner liess sich nicht loeschen: %s", d)


# Zwischenstaende je Session (`<ordner>/<session_id>.json`), nachrechenbar — gehoeren trotzdem mit geloescht
SESSION_CACHES = ("wind", "manoever", "paddel", "welle_pumpen", "welle_ozean")


def beiwerk_weg(uid: int, session_ids: list[int]) -> int:
    """Dateien ausserhalb der Session-Ordner, die zu diesem Konto gehoeren (Security-Review 22.12.2026): nicht lesbare Importe
    (storage.quarantaene_ablegen), geparkte Garmin-Dateien (api/garmin.eingang_parken) und Zwischenstaende je Session."""
    import json

    from .config import get_settings
    basis, n = get_settings().data_dir, 0
    for zettel in (basis / storage.QUARANTAENE).glob("*.json"):
        try:
            if json.loads(zettel.read_text()).get("user_id") != uid:
                continue
        except (OSError, ValueError, AttributeError):
            continue
        for f in (zettel.with_suffix(".bin"), zettel):
            f.unlink(missing_ok=True)
        n += 1
    from .api.garmin import EINGANG
    eingang = basis / EINGANG / str(int(uid))
    if eingang.exists():
        ordner_weg(eingang)
        n += 1
    for name in SESSION_CACHES:
        for sid in session_ids:
            f = basis / name / f"{int(sid)}.json"
            if f.exists():
                f.unlink(missing_ok=True)
                n += 1
    return n


def konto_loeschen(db: Session, user: models.User) -> dict:
    """Konto + alle Daten entfernen. Gibt eine kleine Bilanz zurueck (fuers Protokoll).

    Der Aufrufer committet NICHT selbst — das passiert hier, und erst danach fallen die Dateien.
    """
    uid = user.id
    dateien: list[Path] = []
    einzeldateien: list[Path] = []
    medien: list[str] = []
    session_ids: list[int] = []

    # 1) Sessions samt Anhaengseln. Verzeichnisse nur EINSAMMELN, nicht loeschen.
    for s in db.query(models.Session).filter_by(user_id=uid).all():
        sid = s.id
        session_ids.append(sid)
        db.query(models.AnalysisResult).filter_by(session_id=sid).delete()
        db.query(models.Label).filter_by(session_id=sid).delete()
        db.query(models.SessionLike).filter_by(session_id=sid).delete()
        db.query(models.SessionVote).filter_by(session_id=sid).delete()
        db.query(models.SessionVideo).filter_by(session_id=sid).delete()
        db.query(models.SessionBewertung).filter_by(session_id=sid).delete()
        for p in db.query(models.SessionPhoto).filter_by(session_id=sid).all():
            medien.append(p.url)
            db.delete(p)
        try:
            d = storage.session_dir(s.session_uuid)
            if d.exists():
                dateien.append(d)
        except ValueError:
            pass
        session_verweise_weg(db, sid)
        db.expire(s)   # die (jetzt leeren) Beziehungen nicht aus dem Cache nachziehen
        db.delete(s)

    # 2) Eigene Spot-Beschreibungen mit ihren Bildern (eigener Weg wegen der Dateien).
    from .api.spotnotes import _note_weg
    for n in db.query(models.SpotNote).filter_by(user_id=uid).all():
        _note_weg(db, n)

    # 2b) Eigene Chat-Bilder (Tabelle chat_photos): Dateien einsammeln, Zeilen VOR den Nachrichten
    # entfernen — die generische Runde unten kennt die Reihenfolge der Tabellen nicht.
    for p in db.query(models.ChatPhoto).filter_by(user_id=uid).all():
        medien.append(p.url)
        db.delete(p)

    # 2b') Anhaenge der eigenen Feedback-Meldungen (Screenshots/Logs unter data_dir/feedback/): die Zeilen raeumt die
    # generische Runde unten ab, die DATEIEN kannte bisher niemand — sie blieben nach der Kontoloeschung liegen. Seit
    # Feedback-Loeschen nur noch ausblendet (17.12.2026), ist das hier der einzige Weg, auf dem sie verschwinden.
    from .config import get_settings
    fb_ordner = get_settings().data_dir / "feedback"
    fb_ids = [i for (i,) in db.query(models.Feedback.id).filter_by(user_id=uid).all()]
    anh = db.query(models.FeedbackAttachment).filter(
        (models.FeedbackAttachment.user_id == uid) | models.FeedbackAttachment.feedback_id.in_(fb_ids or [0])).all()
    for a in anh:
        einzeldateien.append(fb_ordner / a.stored)
        db.delete(a)

    if user.avatar_url:
        medien.append(user.avatar_url)

    # 2c) Geleitete Teams uebergeben (oder, ohne weitere Mitglieder, loeschen) — docs/TEAMS.md.
    from .teams import vor_konto_loeschen
    medien += vor_konto_loeschen(db, uid)
    # 2d) Garmin verlangt, dass wir uns dort abmelden, wenn jemand bei uns sein Konto loescht (app/api/garmin.py).
    #     Wirft nie — die Loeschung haengt nicht davon ab, ob Garmin gerade erreichbar ist.
    from .api.garmin import registrierung_loeschen
    for gl in db.query(models.GarminLink).filter_by(user_id=uid).all():
        registrierung_loeschen(db, gl)
    db.flush()

    # 3) Alles Uebrige, abgeleitet statt aufgezaehlt.
    geleert: dict[str, int] = {}
    for tabelle, spalte in _verweise_auf_users():
        if spalte.nullable:
            r = db.execute(update(tabelle).where(spalte == uid).values({spalte.name: None}))
        else:
            # Erst, was auf die gleich geloeschten Zeilen zeigt (eine Ebene tiefer). Anlass 22.10.2026:
            # device_contacts -> device_tokens (seit ed6483cf, 14.10.) liess jede Loeschung eines
            # Kontos mit gekoppelter Uhr an einer ForeignKeyViolation scheitern.
            _abhaengige_weg(db, tabelle, spalte == uid)
            r = db.execute(delete(tabelle).where(spalte == uid))
        if r.rowcount:
            geleert[f"{tabelle.name}.{spalte.name}"] = int(r.rowcount)

    db.delete(user)
    db.commit()

    # 4) ERST JETZT die Dateien — nach diesem Punkt kann nichts mehr zurueckgerollt werden.
    for d in dateien:
        ordner_weg(d)
    beiwerk_weg(uid, session_ids)
    for m in medien:
        delete_media(m)
    for f in einzeldateien:
        if f.parent == fb_ordner:      # nur Dateien direkt im Feedback-Ordner (stored ist ein Dateiname, kein Pfad)
            f.unlink(missing_ok=True)
    return {"sessions": len(dateien), "medien": len(medien), "tabellen": geleert}
