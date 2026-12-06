"""Profilbilder der Partner-Fahrer LOKAL ausliefern.

Jan, 11.11.2026 (Backlog „Profilbilder"): Stufe 1 brachte nur einen LINK aufs Bild bei der Heimat. Der Browser lud es
dann von dort — das verriet die Instanz des Fahrers (sehen sollen das nur Admins) und ging nicht, wenn die Heimat aus
war. Jetzt holt der Partner das Bild selbst (beim Einspielen bzw. im Abgleich nachgezogen), legt es unter
media/fed-avatare/<hash>.webp ab und zeigt nur noch diese URL. Gehoert zu Stufe 1 (das Bild war dort schon sichtbar).

Nur Bilder von AKTIVEN Partnern und nur aus deren /media/-Pfad (kein offener Bild-Proxy). Geholt wird ueber die interne
Abruf-URL des Partners, falls gesetzt. Klappt das Holen nicht, gibt es kein Bild (Initialen) statt eines Fremd-Links.
"""
from __future__ import annotations

import hashlib
import json
import io
import logging

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from .modelle import FedFremdNutzer, FedPartner

log = logging.getLogger(__name__)
ORDNER = "fed-avatare"
MAX_BYTES = 3 * 1024 * 1024
KANTE = 256


def _partner_fuer(db: Session, url: str) -> tuple[FedPartner, str] | None:
    for p in db.query(FedPartner).filter_by(aktiv=True):
        for basis in filter(None, (p.basis_url, p.abruf_url)):
            b = basis.rstrip("/")
            if url.startswith(b + "/media/"):
                pfad = url[len(b):]
                # R2-F15: nur echte /media/-Pfade — "/media/../x", %2e, Query/Fragment fuehrten zu GETs auf beliebige
                # Pfade des Partners (z. B. Admin-Routen mit unseren Kopfzeilen-losen Anfragen)
                import posixpath
                from urllib.parse import unquote
                if ("%" in pfad or "?" in pfad or "#" in pfad or "\\" in pfad
                        or posixpath.normpath(unquote(pfad)) != pfad or not pfad.startswith("/media/")):
                    return None
                return p, pfad
    return None


MAX_PIXEL = 40_000_000
NEGATIV_S = 900
_FEHLGESCHLAGEN: dict[str, float] = {}     # URL -> Zeit des letzten Versuchs (je Prozess)


def datei_name(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32] + ".webp"


_WARTESCHLANGE: "queue.Queue | None" = None
_OFFEN: set = set()


def _arbeiter() -> None:
    from ..db import SessionLocal
    while True:
        url, ordner, kante, max_bytes = _WARTESCHLANGE.get()
        try:
            with SessionLocal() as s:
                lokal(s, url, ordner, kante, max_bytes, warten=True)
        except Exception:  # noqa: BLE001
            log.info("Federation: Bild %s im Hintergrund nicht geholt", url, exc_info=True)
        finally:
            _OFFEN.discard(url)
            _WARTESCHLANGE.task_done()


def _einreihen(url: str, ordner: str, kante: int, max_bytes: int) -> None:
    global _WARTESCHLANGE
    import queue
    import threading
    if url in _OFFEN or len(_OFFEN) > 2000:
        return
    if _WARTESCHLANGE is None:
        _WARTESCHLANGE = queue.Queue()
        threading.Thread(target=_arbeiter, daemon=True, name="fed-bilder").start()
    _OFFEN.add(url)
    _WARTESCHLANGE.put((url, ordner, kante, max_bytes))


def lokal(db: Session, url: str | None, ordner: str = ORDNER, kante: int = KANTE, max_bytes: int = MAX_BYTES,
          warten: bool = True) -> str | None:
    """`warten=False` (R2-F10, beim ANZEIGEN): liegt das Bild noch nicht lokal, im Hintergrund holen und jetzt None
    (Platzhalter) liefern — vorher wartete die Anfrage bis zu 20 x 5 s auf einen langsamen Partner."""
    """Fremde Bild-URL -> lokale /media/<ordner>/…-URL (holt und speichert einmal). Lokale URLs bleiben.
    Auch fuer Session-Fotos ab Stufe 2 (medien.py: ordner fed-fotos, kante 1600)."""
    if not url:
        return None
    if url.startswith("/media/"):
        return url
    treffer = _partner_fuer(db, url)
    if treffer is None:
        return None                                   # kein Partner-Medium: nicht anzeigen
    p, pfad = treffer
    name = datei_name(url)
    ziel = get_settings().media_dir / ordner / name
    if ziel.is_file():
        return f"/media/{ordner}/{name}"
    import time
    if time.time() - _FEHLGESCHLAGEN.get(url, 0) < NEGATIV_S:
        return None                                   # R2-F10: kuerzlich gescheitert — nicht bei jeder Anzeige 5 s warten
    if not warten:
        _einreihen(url, ordner, kante, max_bytes)
        return None
    _FEHLGESCHLAGEN[url] = time.time()                # gilt bis zum Erfolg (dann unten wieder entfernt)
    if len(_FEHLGESCHLAGEN) > 5000:
        _FEHLGESCHLAGEN.clear()
    try:
        r = httpx.get((p.abruf_url or p.basis_url).rstrip("/") + pfad, timeout=5, follow_redirects=False)
        if r.status_code != 200 or len(r.content) > max_bytes:
            return None
        from PIL import Image
        bild = Image.open(io.BytesIO(r.content))
        if bild.size[0] * bild.size[1] > MAX_PIXEL:      # R2-F9: Dekompressionsbombe (Kopf gelesen, noch nicht entpackt)
            return None
        bild.thumbnail((kante, kante))
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_suffix(".tmp")
        bild.convert("RGBA" if bild.mode in ("RGBA", "LA", "P") else "RGB").save(tmp, "WEBP", quality=85)
        tmp.replace(ziel)
        _FEHLGESCHLAGEN.pop(url, None)
        return f"/media/{ordner}/{name}"
    except Exception as exc:  # noqa: BLE001 — kein Bild ist besser als ein Fremd-Link
        log.info("Federation: Profilbild %s nicht geholt: %s", url, exc)
        return None


def nachziehen(db: Session, max_n: int = 50) -> int:
    """Altbestand: fremde Fahrer, die noch einen Fremd-Link als Bild haben, auf lokale Bilder umstellen (und deren
    Gast-/Schatten-Konten mit). Wiederholbar; im Abgleich-Lauf."""
    from .. import models
    n = 0
    for f in db.query(FedFremdNutzer).filter(FedFremdNutzer.avatar_url.like("http%")).limit(max_n):
        neu = lokal(db, f.avatar_url)
        f.avatar_url = neu
        if f.user_id:
            u = db.get(models.User, f.user_id)
            if u is not None and (u.avatar_url or "").startswith("http"):
                u.avatar_url = neu
        n += 1
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    for u in db.query(models.User).filter(models.User.id.in_(gaeste or {-1}), models.User.avatar_url.like("http%")).limit(max_n):
        u.avatar_url = lokal(db, u.avatar_url)
        n += 1
    # Altbestand: Schatten-Konten, deren Bild beim Anlegen fehlte oder seither gewechselt hat (bis 11.11.2026 wurde es
    # nur beim Anlegen gesetzt) — Bild aus fed_fremd_nutzer uebernehmen.
    for f in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.isnot(None), FedFremdNutzer.avatar_url.like("/media/%")):
        u = db.get(models.User, f.user_id)
        if u is not None and u.avatar_url != f.avatar_url:
            u.avatar_url = f.avatar_url
            n += 1
    n += team_logos_nachziehen(db)
    if n:
        db.commit()
    return n


def team_logos(db: Session) -> dict[int, str]:
    """FedFremdTeam.id -> lokaler Logo-Pfad (/media/fed-…), wie er in daten_json steht."""
    from .modelle import FedFremdTeam
    out: dict[int, str] = {}
    for t in db.query(FedFremdTeam):
        try:
            logo = (json.loads(t.daten_json or "{}") or {}).get("logo")
        except ValueError:
            continue
        if isinstance(logo, str) and logo.startswith("/media/fed-"):
            out[t.id] = logo
    return out


def team_logos_nachziehen(db: Session) -> int:
    """01.12.2026 (Jan: node3 zeigte das Logo der „Node5 Racers" nicht): aufraeumen() kannte die Team-Logos nicht und
    loeschte die lokale Kopie nach einem Tag; im Team stand aber schon der lokale Pfad, also holte sie niemand neu.
    Fehlt die Datei, die Original-Adresse aus dem signierten Beleg nehmen und neu holen."""
    from .modelle import FedFremdTeam
    n = 0
    for tid, pfad in team_logos(db).items():
        if (get_settings().media_dir / pfad[len("/media/"):]).is_file():
            continue
        t = db.get(FedFremdTeam, tid)
        try:
            d = json.loads(t.daten_json or "{}")
            quelle = json.loads((d.get("beleg") or {}).get("inhalt") or "{}").get("logo")
        except (ValueError, AttributeError):
            continue
        neu = lokal(db, quelle) if isinstance(quelle, str) and quelle.startswith("http") else None
        if neu and neu != pfad:
            d["logo"] = neu
            t.daten_json = json.dumps(d)
            n += 1
        elif neu:
            n += 1                                     # gleicher Name, Datei jetzt wieder da
    return n


BEHALTEN_S = 24 * 3600     # nicht referenzierte Kopien (beim Anzeigen geholt) leben hoechstens so lange


def referenzen(db: Session) -> set[str]:
    """Dateinamen lokaler Kopien (fed-avatare, fed-events, fed-plattform), auf die noch etwas zeigt."""
    from sqlalchemy import or_
    from .. import models
    from .modelle import FedFremdSpotNotiz
    ref: set[str] = set()
    for (u,) in db.query(FedFremdNutzer.avatar_url).filter(FedFremdNutzer.avatar_url.like("/media/fed-%")):
        ref.add(u.rsplit("/", 1)[-1])
    for (u,) in db.query(FedFremdSpotNotiz.avatar_url).filter(FedFremdSpotNotiz.avatar_url.like("/media/fed-%")):
        ref.add(u.rsplit("/", 1)[-1])
    for (u,) in db.query(models.User.avatar_url).filter(or_(models.User.avatar_url.like("/media/fed-avatare/%"))):
        ref.add(u.rsplit("/", 1)[-1])
    from .plattform import referenzen as _plattform_ref
    ref |= _plattform_ref(db)
    ref |= {pfad.rsplit("/", 1)[-1] for pfad in team_logos(db).values()}   # 01.12.2026: Team-Logos fehlten hier
    return ref


def aufraeumen(db: Session) -> int:
    """Lokale Kopien (fed-avatare, fed-events) loeschen, auf die nichts mehr zeigt und die aelter als BEHALTEN_S sind
    (Jan 11.11.2026: „werden updates/aenderungen/loeschen … durchgehend beachtet?" — bis dahin blieben die Dateien
    geloeschter Konten, alter Profilbilder und Event-Banner liegen). Beim Anzeigen geholte Bilder (Kommentare, Events)
    stehen in keiner Tabelle: sie werden nach einem Tag geloescht und beim naechsten Anzeigen neu geholt — ist das
    Original bei der Heimat weg, kommt es nicht wieder."""
    import time
    from .plattform import ORDNER as PLATTFORM
    ref = referenzen(db)
    grenze = time.time() - BEHALTEN_S
    n = 0
    for ordner in (ORDNER, "fed-events", PLATTFORM):
        d = get_settings().media_dir / ordner
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if f.is_file() and f.name not in ref and f.stat().st_mtime < grenze:
                f.unlink(missing_ok=True)
                n += 1
    if n:
        log.info("Federation: %d lokale Bildkopien ohne Bezug geloescht", n)
    return n
