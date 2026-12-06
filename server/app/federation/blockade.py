"""Blockierte und entfernte Partner (AUFTRAG-5 E3 — Jan 14.11.2026, Entscheidung 3 „beides").

  * Ein blockierter („Daten von diesem Knoten blockieren") oder aus der Liste genommener Partner darf bei uns weiter
    NUR Loeschmarken abholen (`/fed/v1/changes` liefert ihm nur `loeschung_*` und die an ihn gerichteten Eintraege
    dieses Moduls) — damit kommen spaetere Loeschungen auch dort an (DSGVO „Loeschung ist absolut").
  * Beim Blockieren geht EINMAL `loeschung_alles` (an ihn gerichtet, mit Beleg) raus: er loescht alles, was er von uns
    hat. Wir loeschen ebenso alles, was wir von ihm haben (statt es nur auszublenden).
  * Wird die Blockierung aufgehoben, geht `neu_holen` raus: er liest unser Log von vorn (es ist verdichtet = aktueller
    Stand) — und wir seines (Cursor 0).

Seit 01.12.2026 (Review B13 / audit-immer L6, Jan: Daten des blockierten Knotens hier wirklich loeschen) gehen auch:
  * Gast-/Schattenkonten seiner Fahrer (fed_fremd_nutzer mit user_id) ueber die normale Kontoloeschung (loeschung.py:
    Kommentare und Likes an unseren Sessions, Freundschaften, Team-Mitgliedschaften, Bilder …) samt den ganzen
    Direktnachrichten-Raeumen mit ihnen (auch die Nachrichten unserer Nutzer darin) und der Live-Zustimmung je Freund
    (fed_freund_live, freund_id ohne Fremdschluessel);
  * Freundes-Live von dort (fed_freund_live_ein), Freundschafts-/Live-Stand (fed_freund_aus), wartende DM-Kopien und
    Like-Staende an ihn (fed_chat_aus, fed_chat_like_aus), Gast-Vermerke unserer Fahrer dort (fed_gast_bei);
  * Zwischenlager seiner Uhren (fed_zwischenlager samt Ordner);
  * lokale Bildkopien (Profilbilder, Spot-Notiz-Bilder, Team-Logos, Session-Fotos), auf die danach nichts mehr zeigt —
    sofort; nur beim Anzeigen geholte (Kommentare, Live-Foiler-Seite) stehen nirgends und gehen mit dem taeglichen
    Aufraeumen (avatare.aufraeumen, hoechstens BEHALTEN_S).
Dasselbe gilt fuer die Sperrliste der signierten Serverliste (serverliste.anwenden).

VORSICHT ZWILLINGE / STUFE 5 (dokumentiert 01.12.2026): geloescht wird NUR, was an GENAU diesem Partner-Eintrag haengt
(partner_id) — ein Vertreter/Zwilling (vertritt_id) oder ein anderer Partner-Eintrag behaelt seine Daten. Ein Konto wird
nur geloescht, wenn es ein reines Gast-Konto ist (Platzhalter-Mail @GAST_DOMAIN) und an keinem anderen Partner haengt;
ein uebernommenes Konto (Umzug/Notfall, stufe4.uebernehmen, zwilling.uebernehmen: eigene E-Mail, Verbindung geloest)
bleibt immer. Die Hot-Swap-Kopie des Originals (hotswap.py, eigener Cluster/Ordner) wird nicht angefasst; Stufe 5
endet mit der Blockade ohnehin (hotswap.wirksam verlangt aktiv). Den eigenen Betreiber-Zwilling also nur blockieren,
wenn er wirklich weg soll.
"""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from . import konfig
from .modelle import FedAenderung, FedPartner

log = logging.getLogger(__name__)
ARTEN = ("loeschung_alles", "neu_holen")


def fremdes_loeschen(db: Session, p: FedPartner) -> dict[str, int]:
    """Alles, was wir von Partner p empfangen haben, loeschen (nicht ausblenden). Wiederholbar."""
    from . import stufe3, stufe4
    from .modelle import (FedFremdEvent, FedFremdEventPaket, FedFremdName, FedFremdNutzer, FedFremdSession, FedFremdSpot,
                          FedFremdSpotNotiz, FedFremdTeam, FedFremdTeamEvent, FedFremdTeilnahme, FedSicherungEin,
                          FedSpiegelEin, FedSpiegelKonto)
    from .reihenfolge import FedBelegStand
    n: dict[str, int] = {}
    bilder = _bildkopien(db, p)                  # vor dem Loeschen einsammeln (danach weiss niemand mehr, wem sie gehoerten)
    n.update(_gaeste_loeschen(db, p))
    n.update(_nebenbei_loeschen(db, p))
    for name, M in (("sessions", FedFremdSession), ("namen", FedFremdName), ("spots", FedFremdSpot), ("teams", FedFremdTeam),
                    ("notizen", FedFremdSpotNotiz), ("teilnahmen", FedFremdTeilnahme), ("events", FedFremdEvent),
                    ("team_events", FedFremdTeamEvent)):
        n[name] = db.query(M).filter_by(partner_id=p.id).delete(synchronize_session=False)
    n["nutzer"] = (db.query(FedFremdNutzer).filter(FedFremdNutzer.partner_id == p.id, FedFremdNutzer.user_id.is_(None))
                   .delete(synchronize_session=False))
    n["pakete"] = db.query(FedFremdEventPaket).filter_by(gastgeber=p.instanz).delete(synchronize_session=False)
    for M, ordner in ((FedSicherungEin, stufe3._ordner), (FedSpiegelEin, stufe4._ordner)):
        users = {e.remote_user for e in db.query(M).filter_by(partner_id=p.id)}
        n[M.__tablename__] = db.query(M).filter_by(partner_id=p.id).delete(synchronize_session=False)
        for u in users:
            if str(u).isdigit():
                shutil.rmtree(ordner(p.id, str(u)), ignore_errors=True)
    db.query(FedSpiegelKonto).filter_by(partner_id=p.id).delete(synchronize_session=False)
    # 01.12.2026 (Review A10): verpackte Sicherungsschluessel + Notfall-Hashes seiner Fahrer gehoeren auch dazu
    from .modelle import FedSicherungSchluessel
    n["schluessel"] = db.query(FedSicherungSchluessel).filter_by(partner_id=p.id).delete(synchronize_session=False)
    # R2-F26 (22.11.2026): Stand BEHALTEN (nur Kennung + Zeit, keine Inhalte) — vorher geloescht, dann nahm ein spaeterer
    # Neuabgleich auch uralte Belege wieder an. Gleich alte gelten beim Neuabgleich einmal wieder (gleich_ok).
    db.query(FedBelegStand).filter_by(herkunft=p.instanz).update({"gleich_ok": True}, synchronize_session=False)
    try:
        from .. import teams as T
        T._cache.clear()
    except Exception:  # noqa: BLE001
        pass
    db.flush()
    n["bildkopien"] = _bilder_weg(db, bilder)
    log.info("Federation: alles von %s geloescht: %s", p.instanz, {k: v for k, v in n.items() if v})
    return n


def hat_reste(db: Session, p: FedPartner) -> bool:
    """Liegt von p noch etwas hier (fuer den Altbestand der Sperrliste, serverliste.anwenden)?"""
    from .modelle import FedFremdNutzer, FedFremdSession, FedFreundLiveEin, FedZwischenlager
    return any(db.query(M.id).filter_by(partner_id=p.id).first() is not None
               for M in (FedFremdNutzer, FedFremdSession, FedFreundLiveEin, FedZwischenlager))


def _gaeste_loeschen(db: Session, p: FedPartner) -> dict[str, int]:
    """Gast-/Schattenkonten von p samt DM-Raeumen loeschen (Review B13). Konten nur, wenn reine Gaeste (s. Modulkopf)."""
    from .. import kommentare, models
    from ..loeschung import konto_loeschen
    from ..media import delete_media
    from .anmeldung import GAST_DOMAIN
    from .modelle import FedFreundLive, FedFremdNutzer
    zeilen = db.query(FedFremdNutzer).filter(FedFremdNutzer.partner_id == p.id, FedFremdNutzer.user_id.isnot(None)).all()
    konten, behalten, medien, raeume = [], 0, [], 0
    for z in zeilen:
        uid = z.user_id
        u = db.get(models.User, uid)
        anderswo = db.query(FedFremdNutzer.id).filter(FedFremdNutzer.user_id == uid,
                                                      FedFremdNutzer.partner_id != p.id).first() is not None
        if u is None or anderswo or not (u.email or "").lower().endswith("@" + GAST_DOMAIN):
            behalten += 1 if u is not None else 0
            continue
        konten.append(u)
    for u in konten:
        g = u.id
        scopes = {sc for (sc,) in db.query(models.ChatMessage.scope).filter(
            models.ChatMessage.scope.like("dm:%"),
            (models.ChatMessage.scope.like(f"dm:{g}-%")) | (models.ChatMessage.scope.like(f"dm:%-{g}"))).distinct()}
        for sc in scopes:
            if g in {int(x) for x in sc[3:].split("-") if x.isdigit()}:
                medien += kommentare.raum_loeschen(db, sc)
                raeume += 1
        db.query(FedFreundLive).filter(FedFreundLive.freund_id == g).delete(synchronize_session=False)
    db.flush()
    n_konten = 0
    for u in konten:
        db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id == u.id, FedFremdNutzer.partner_id == p.id).delete(
            synchronize_session=False)
        db.flush()
        konto_loeschen(db, u)            # committet selbst (auch die DM-Raeume oben), Dateien danach
        n_konten += 1
    for m in medien:                     # erst nach dem Commit (loeschung.py, Regel 1)
        delete_media(m)
    return {"gast_konten": n_konten, "gast_konten_behalten": behalten, "dm_raeume": raeume}


def _nebenbei_loeschen(db: Session, p: FedPartner) -> dict[str, int]:
    from ..config import get_settings
    from .modelle import (FedChatAus, FedChatLikeAus, FedFreundAus, FedFreundLiveEin, FedFremdNutzer, FedGastBei,
                          FedZwischenlager)
    n = {"freund_live_ein": db.query(FedFreundLiveEin).filter_by(partner_id=p.id).delete(synchronize_session=False),
         "freund_stand": db.query(FedFreundAus).filter(FedFreundAus.schluessel.like(f"{p.id}:%")
                                                       | (FedFreundAus.schluessel == f"live:{p.id}"))
         .delete(synchronize_session=False),
         "chat_aus": db.query(FedChatAus).filter_by(partner_id=p.id).delete(synchronize_session=False),
         "chat_like_aus": db.query(FedChatLikeAus).filter_by(partner_id=p.id).delete(synchronize_session=False),
         "gast_bei": db.query(FedGastBei).filter_by(partner_id=p.id).delete(synchronize_session=False),
         "zwischenlager": db.query(FedZwischenlager).filter_by(partner_id=p.id).delete(synchronize_session=False)}
    shutil.rmtree(get_settings().data_dir / "fed-zwischenlager" / str(int(p.id)), ignore_errors=True)
    # uebrig gebliebene Verbindungszeilen (behaltene Konten: nur die Verbindung zu p geht, das Konto bleibt)
    n["nutzer_verbindungen"] = (db.query(FedFremdNutzer).filter(FedFremdNutzer.partner_id == p.id,
                                                               FedFremdNutzer.user_id.isnot(None))
                                .delete(synchronize_session=False))
    return n


def _bildkopien(db: Session, p: FedPartner) -> tuple[set[str], set[str]]:
    """(Dateinamen in fed-avatare/fed-events, Dateinamen in fed-fotos), die zu p gehoeren."""
    from . import avatare
    from .modelle import FedFremdNutzer, FedFremdSession, FedFremdSpotNotiz, FedFremdTeam
    av: set[str] = set()
    for M in (FedFremdNutzer, FedFremdSpotNotiz):
        for (u,) in db.query(M.avatar_url).filter(M.partner_id == p.id, M.avatar_url.like("/media/fed-%")):
            av.add(u.rsplit("/", 1)[-1])
    for (dj,) in db.query(FedFremdTeam.daten_json).filter(FedFremdTeam.partner_id == p.id):
        try:
            logo = (json.loads(dj or "{}") or {}).get("logo")
        except ValueError:
            continue
        if isinstance(logo, str) and logo.startswith("/media/fed-"):
            av.add(logo.rsplit("/", 1)[-1])
    fotos: set[str] = set()
    for (dj,) in db.query(FedFremdSession.details_json).filter(FedFremdSession.partner_id == p.id,
                                                                FedFremdSession.details_json.isnot(None)):
        try:
            for u in json.loads(dj).get("fotos") or []:
                if isinstance(u, str):
                    fotos.add(avatare.datei_name(u))
        except (ValueError, AttributeError):
            continue
    return av, fotos


def _bilder_weg(db: Session, bilder: tuple[set[str], set[str]]) -> int:
    """Kopien von p loeschen, auf die nach dem Loeschen nichts mehr zeigt (Unlink trennt nur den Hardlink zum Backup)."""
    from ..config import get_settings
    from . import avatare, medien
    av, fotos = bilder
    n = 0
    if av:
        ref = avatare.referenzen(db)
        for name in av - ref:
            for ordner in (avatare.ORDNER, "fed-events"):
                f = get_settings().media_dir / ordner / name
                if f.is_file():
                    f.unlink(missing_ok=True)
                    n += 1
    if fotos:
        ref = medien._referenziert(db)
        for name in fotos - ref:
            f = get_settings().media_dir / medien.ORDNER / name
            if f.is_file():
                f.unlink(missing_ok=True)
                n += 1
    return n


def _gerichtet(db: Session, p: FedPartner, art: str) -> None:
    from .stufe1 import beleg_art
    k = konfig.instanz()
    db.add(FedAenderung(art=art, schluessel=k, stufe=2, partner_id=p.id,
                        daten_json=json.dumps({"beleg": beleg_art(art, k, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds")})})))


def blockiert(db: Session, p: FedPartner) -> None:
    """Gerade blockiert bzw. aus der Liste genommen (Aufrufer committet)."""
    _gerichtet(db, p, "loeschung_alles")
    fremdes_loeschen(db, p)


def freigegeben(db: Session, p: FedPartner) -> None:
    """Blockierung aufgehoben: er soll unser Log von vorn lesen; wir lesen seines von vorn (Aufrufer committet)."""
    _gerichtet(db, p, "neu_holen")
    p.cursor = 0


def einspielen(db: Session, p: FedPartner, art: str, k: str, d: dict | None) -> None:
    """Empfaenger: nur mit gueltigem Beleg des Absenders, nur fuer ihn selbst."""
    from .stufe1 import beleg_pruefen
    b = beleg_pruefen((d or {}).get("beleg"), p.schluessel)
    if b is None or b.get("heimat") != p.instanz or b.get("art") != art or k != p.instanz or b.get("schluessel") != k:
        log.warning("Federation: %s von %s ohne gueltigen Beleg — ignoriert", art, p.instanz)
        return
    if art == "loeschung_alles":
        fremdes_loeschen(db, p)
    elif art == "neu_holen":
        from .reihenfolge import FedBelegStand    # R2-F26: Stand behalten, gleich alte Fassungen einmal wieder zulassen
        db.query(FedBelegStand).filter_by(herkunft=p.instanz).update({"gleich_ok": True}, synchronize_session=False)
        p._neu_ab_null = True         # abgleich setzt den Cursor nach der Seite auf 0 (sonst ueberschreibt `bis`)


def nur_loeschungen(art: str) -> bool:
    return art.startswith("loeschung_") or art in ARTEN
