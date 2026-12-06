"""Freunde ueber Instanzen (Jan 11.11.2026 entschieden).

ENTSCHEIDUNG (Jan): bauen; „gerade am Pumpen" MIT Spot geht an einen Freund auf einer anderen Instanz nur, wenn der
Fahrer „Stufe 2 netzweit" gewaehlt hat (bis 01.12.2026: diesem Partner mindestens Stufe 2 gibt), die Verbindung wirksam
Stufe 2 hat UND er ausdruecklich zugestimmt hat (fed_freund_live); Netz-Privatsphaere gilt (Startzeit aus -> kein
Live-Eintrag, Ort aus -> ohne Spot, 01.12.2026). Die ganze
Foiler-Seite inkl. Gewicht sieht ein bestaetigter Fremd-Freund live von der Heimat (foiler.py), nichts wird kopiert.

FREUNDSCHAFT: wie die DMs ueber Schatten-Konten (anmeldung.schatten_konto). Beide Seiten fuehren die normale Zeile in
`friendships` zwischen ihrem Nutzer und dem Schatten des anderen. Der Abgleich vergleicht je Paar einen kanonischen
Stand „<status>|<instanz>:<id des Anfragenden>" (auf beiden Seiten gleich) mit dem zuletzt gesendeten
(fed_freund_aus) und schickt Aenderungen signiert an POST /fed/v1/freund; verschwundene Zeilen gehen als „weg".
Der Empfaenger laesst nur Uebergaenge zu, die SEIN Gegenueber (der Nutzer des Partners) selbst machen duerfte —
anfragen, annehmen/ablehnen einer Anfrage UNSERES Nutzers, zurueckziehen, beenden — und merkt sich den Stand, damit
nichts zurueckschwingt.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import models
from . import anmeldung, kennung, konfig, signatur
from .modelle import FedFreundAus, FedFreundLive, FedFreundLiveEin, FedFremdNutzer, FedPartner, wirksame_stufe

log = logging.getLogger(__name__)
LIVE_GUELTIG = timedelta(minutes=10)
LIVE_ERNEUERN_S = 300


def _schatten(db: Session) -> dict[int, FedFremdNutzer]:
    return {n.user_id: n for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.isnot(None))}


def _glob(uid: int, schatten: dict, partner: dict) -> str:
    n = schatten.get(uid)
    if n is not None:
        p = partner.get(n.partner_id)
        return f"{p.instanz if p else '?'}:{n.remote_id}"
    return f"{konfig.instanz()}:{kennung.fahrer(uid)}"      # Protokoll 9


def _stand(z: models.Friendship | None, schatten: dict, partner: dict) -> str:
    return "weg" if z is None else f"{z.status}|{_glob(z.requester_id, schatten, partner)}"


# ------------------------------------------------------------------ ausgehend
def weiterleiten(db: Session) -> int:
    if not konfig.aktiv():
        return 0
    schatten = _schatten(db)
    if not schatten:
        return 0
    partner = {p.id: p for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False)}
    # 01.12.2026 (Review A13): unter 16 verlaesst nichts den Server (jugend.py) — auch keine Freundschaft samt Name und
    # Bild. Solche Paare fehlen im Soll; eine frueher gesendete Freundschaft geht unten einmal als „weg" raus (OHNE
    # Name/Bild), damit die Kopie beim Partner verschwindet. Lokal bleibt die Zeile, sie zeigt ja nur hier.
    # Erweitert 01.12.2026 (Jan): auch ohne „Ja" keine Freundschaft ueber Servergrenzen — raus_ids = unter 16 + ohne Ja.
    # Folge (Entscheidung A13, festgehalten 01.12.2026): zieht ein Fahrer seine Einwilligung zurueck, fehlen seine Paare im
    # Soll und gehen beim Partner als „weg" — die Freundschaft verschwindet dort. Gewollt, nichts weiter zu tun; lokal
    # bleibt die Zeile (zeigt nur hier). Erteilt er das Ja wieder, kommt sie dort nicht von selbst zurueck (der Partner
    # nimmt „accepted" ohne bestehende Zeile nicht an) — dann neu anfragen.
    from . import jugend
    jung = jugend.raus_ids(db)
    F = models.Friendship
    zeilen = (db.query(F).filter(or_(F.user_lo.in_(list(schatten)), F.user_hi.in_(list(schatten)))).all())
    soll: dict[str, tuple[FedPartner, int, str, str]] = {}
    for z in zeilen:
        a, b = z.user_lo, z.user_hi
        if (a in schatten) == (b in schatten):
            continue                       # zwei Fremde oder zwei Eigene: nicht unsere Sache
        lokal, s = (b, a) if a in schatten else (a, b)
        n = schatten[s]
        p = partner.get(n.partner_id)
        if p is None or lokal in jung:
            continue
        soll[f"{p.id}:{lokal}:{n.remote_id}"] = (p, lokal, n.remote_id, _stand(z, schatten, partner))
    gemerkt = {f.schluessel: f for f in db.query(FedFreundAus).filter(FedFreundAus.schluessel.notlike("live:%"))}
    for k, f in gemerkt.items():           # verschwundene Zeilen -> „weg"
        if k not in soll and f.stand != "weg":
            pid, lokal, remote = k.split(":", 2)
            p = partner.get(int(pid))
            if p is not None:
                soll[k] = (p, int(lokal), remote, "weg")
    n_ok = 0
    for k, (p, lokal, remote, stand) in soll.items():
        f = gemerkt.get(k)
        if f is not None and f.stand == stand:
            continue
        if f is None and stand == "weg":
            continue
        u = db.get(models.User, lokal) if lokal not in jung else None     # A13: unter 16 ohne Name/Bild
        body = {"von": {"instanz": konfig.instanz(), "id": kennung.fahrer(lokal)}, "an": {"id": remote}, "stand": stand,
                "eigener": {"name": u.display_name if u else None, "avatar": u.avatar_url if u else None}}
        try:
            r = signatur.anfrage(p, "POST", "/fed/v1/freund", json.dumps(body).encode(), timeout=15)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code not in (200, 409):       # 409: dort nicht zulaessig — nicht endlos wiederholen
            continue
        if f is None:
            db.add(FedFreundAus(schluessel=k, stand=stand))
        else:
            f.stand = stand
        db.commit()
        n_ok += 1
    return n_ok + live_senden(db, schatten, partner)


# ------------------------------------------------------------------ eingehend
def empfangen(db: Session, p: FedPartner, d: dict) -> dict:
    from .. import freunde
    von, an = d.get("von") or {}, d.get("an") or {}
    if von.get("instanz") != p.instanz:
        raise HTTPException(403, "Ein Partner darf nur fuer seine eigenen Nutzer sprechen")
    lokal = db.get(models.User, kennung.fahrer_lokal_id(an.get("id")) or 0)
    if lokal is None or not freunde.darf_freunde_haben(lokal) or anmeldung.ist_gast(db, lokal):
        raise HTTPException(404, "unbekannt")
    # 01.12.2026 (Review A13): darf_freunde_haben ist nur social_allowed — 13–15-Jaehrige mit Social-Freigabe sind aber
    # „unter 16" (jugend.py). Keine Freundschaft mit anderen Servern annehmen; nur das Beenden („weg") geht noch durch,
    # das gibt nichts heraus und raeumt Altbestand ab.
    from .jugend import interaktion_erlaubt
    if not interaktion_erlaubt(lokal) and str(d.get("stand") or "") != "weg":
        raise HTTPException(404, "unbekannt")     # erweitert 01.12.2026: auch eigene Fahrer ohne „Ja" nicht
    eig = d.get("eigener") or {}
    s = anmeldung.schatten_konto(db, p, str(von.get("id")), eig.get("name"), None, eig.get("avatar"))
    db.flush()
    if s.blocked or freunde.gesperrt(db, lokal.id, s.id):
        raise HTTPException(403, "gesperrt")
    stand = str(d.get("stand") or "")
    z = freunde.zeile(db, lokal.id, s.id)
    vorher = z.status if z else None
    jetzt = datetime.now(timezone.utc)
    if stand == "weg":
        if z is not None and not (z.status == "declined" and z.requester_id == lokal.id):
            db.delete(z)
    else:
        status, _, wer = stand.partition("|")
        if wer == f"{p.instanz}:{von.get('id')}":
            anfragender = s.id
        elif wer in (f"{konfig.instanz()}:{kennung.fahrer(lokal.id)}", f"{konfig.instanz()}:{lokal.id}"):   # P9 + alt
            anfragender = lokal.id
        else:
            raise HTTPException(400, "stand")
        erlaubt = (
            (status == "pending" and anfragender == s.id
             and (z is None or z.status in ("declined", "withdrawn") or (z.status == "pending" and z.requester_id == s.id)))
            or (status in ("accepted", "declined") and anfragender == lokal.id and z is not None
                and z.status in ("pending", status) and z.requester_id == lokal.id)
            or (status == "accepted" and z is not None and z.status == "accepted")
            or (status == "withdrawn" and anfragender == s.id)
        )
        if not erlaubt:
            raise HTTPException(409, "Uebergang nicht zulaessig")
        if z is None:
            lo, hi = sorted((lokal.id, s.id))
            z = models.Friendship(user_lo=lo, user_hi=hi, requester_id=anfragender, status=status, created_at=jetzt)
            db.add(z)
        else:
            z.requester_id, z.status = anfragender, status
        if status in ("accepted", "declined"):
            z.responded_at = z.responded_at if vorher == status else jetzt
    k = f"{p.id}:{lokal.id}:{von.get('id')}"
    f = db.get(FedFreundAus, k)
    if f is None:
        db.add(FedFreundAus(schluessel=k, stand=stand))
    else:
        f.stand = stand                      # nicht zuruecksenden
    db.commit()
    if stand.startswith("pending|") and vorher != "pending":
        freunde.push(db, lokal.id, "anfrage", "/friends", n=s.display_name or "?")
    elif stand.startswith("accepted|") and vorher == "pending":
        freunde.push(db, lokal.id, "angenommen", "/friends", n=s.display_name or "?")
    return {"ok": True}


# ------------------------------------------------------------------ Live-Spot (nur Stufe >= 2 + Zustimmung)
def live_senden(db: Session, schatten: dict, partner: dict) -> int:
    from .. import freunde
    from ..api.devices import _aktive_nutzer
    zust = db.query(FedFreundLive).all()
    if not zust:
        return 0
    aktive = _aktive_nutzer(db)
    # 01.12.2026 (Review B7 / audit-immer L5): Voraussetzung ist „Stufe 2 netzweit" (details_netz.nutzer_ids: Ja + Details
    # netzweit, nie unter 16) statt der abgeschafften Freigabe je Partner (FedFreigabe stufe >= 2 — mit ihr ging der
    # Live-Spot seit 01.12. nie). Dazu wie bisher die wirksame Stufe 2 zu p und die Zustimmung je Freund (fed_freund_live).
    # Netz-Privatsphaere (Fahrer UND Knoten): Startzeit aus -> gar kein Live-Eintrag (er verraet die genaue Zeit),
    # Ort aus -> Eintrag ohne Spot und ohne Lage.
    from . import details_netz
    from .netzprivat import knoten, wirksam
    kn = knoten(db)
    s2_nutzer = details_netz.nutzer_ids(db)
    spots = None
    je_partner: dict[int, list[dict]] = {pid: [] for pid in partner}
    je_nutzer: dict[int, list[str]] = {}
    for z in zust:
        n = schatten.get(z.freund_id)
        if n is None or n.partner_id not in partner or z.user_id not in aktive:
            continue
        # AUFTRAG-1 S6: wirksame Stufe (was wir geben UND der Partner annimmt), nicht nur unser stufe_max
        if z.user_id not in s2_nutzer or wirksame_stufe(partner[n.partner_id]) < 2:
            continue
        if not freunde.ist_freund(db, z.user_id, z.freund_id):
            continue
        je_nutzer.setdefault(z.user_id, []).append(f"{n.partner_id}:{n.remote_id}")
    for uid, ziele in je_nutzer.items():
        u = db.get(models.User, uid)
        if not freunde.darf_freunde_haben(u):
            continue
        w = wirksam(u, kn)
        if not w["uhrzeit"]:
            continue
        spot = None
        if w["ort"]:
            if spots is None:
                spots = {sp.id: sp for sp in db.query(models.Spot).filter(models.Spot.merged_into.is_(None),
                                                                         models.Spot.lat.isnot(None))}
            sid = freunde._spot_fuer_freunde(db, u, spots)
            spot = ({"name": spots[sid].name, "lat": round(spots[sid].lat, 4), "lon": round(spots[sid].lon, 4)}
                    if sid is not None else None)
        for ziel in ziele:
            pid, remote = ziel.split(":", 1)
            fk = kennung.fahrer(uid)
            eintrag = next((e for e in je_partner[int(pid)] if e["nutzer"] == fk), None)
            if eintrag is None:
                je_partner[int(pid)].append({"nutzer": fk, "name": u.display_name, "spot": spot, "freunde": [remote]})
            else:
                eintrag["freunde"].append(remote)
    import hashlib
    n_ok = 0
    for pid, liste in je_partner.items():
        k = f"live:{pid}"
        stand = hashlib.sha256(json.dumps(liste, sort_keys=True).encode()).hexdigest()[:40] + f"|{int(time.time() // LIVE_ERNEUERN_S)}"
        f = db.get(FedFreundAus, k)
        if (f is None and not liste) or (f is not None and f.stand == stand) or \
                (f is not None and not liste and f.stand.startswith(hashlib.sha256(b"[]").hexdigest()[:40])):
            continue
        try:
            r = signatur.anfrage(partner[pid], "POST", "/fed/v1/freunde-live", json.dumps({"aktiv": liste}).encode(), timeout=10)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code != 200:
            continue
        if f is None:
            db.add(FedFreundAus(schluessel=k, stand=stand))
        else:
            f.stand = stand
        db.commit()
        n_ok += 1
    return n_ok


def live_empfangen(db: Session, p: FedPartner, d: dict) -> dict:
    """Wer von den Nutzern von p gerade pumpt — nur fuer ihre bestaetigten Freunde hier."""
    from .. import freunde
    jetzt = datetime.now(timezone.utc)
    alt = {(e.remote_user, e.freund_id): e for e in db.query(FedFreundLiveEin).filter_by(partner_id=p.id)}
    if (p.stufe_max or 1) < 2:
        # AUFTRAG-1 S6: Live-Spot gibt es nur ab Stufe 2 — nimmt der Empfaenger von p weniger an, speichert er nichts
        # (und raeumt Altes weg)
        for e in alt.values():
            db.delete(e)
        db.commit()
        return {"ok": True, "verworfen": len(d.get("aktiv") or [])}
    neu = set()
    for a in (d.get("aktiv") or [])[:500]:
        remote = str(a.get("nutzer") or "")
        n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=remote).first()
        if n is None or not n.user_id:
            continue
        sp = a.get("spot") if isinstance(a.get("spot"), dict) else None
        for f in a.get("freunde") or []:
            fid = kennung.fahrer_lokal_id(str(f))       # Protokoll 9: eigene Kennung
            if fid is None:
                continue
            if not freunde.ist_freund(db, fid, n.user_id):
                continue                         # nur bestaetigte Freunde hier bekommen es
            e = alt.get((remote, fid))
            erstmals = e is None or (jetzt - (e.at if e.at.tzinfo else e.at.replace(tzinfo=timezone.utc))) > timedelta(minutes=30)
            if e is None:
                e = FedFreundLiveEin(partner_id=p.id, remote_user=remote, freund_id=fid)
                db.add(e)
            e.spot = (str(sp.get("name") or "")[:120] or None) if sp else None
            e.lat, e.lon = (float(sp["lat"]), float(sp["lon"])) if sp and sp.get("lat") is not None else (None, None)
            e.at = jetzt
            neu.add((remote, fid))
            gem = e.gemeldet_at if (e.gemeldet_at is None or e.gemeldet_at.tzinfo) else e.gemeldet_at.replace(tzinfo=timezone.utc)
            if erstmals and (gem is None or jetzt - gem > freunde.MELDE_PAUSE):
                e.gemeldet_at = jetzt
                name = n.display_name or "?"
                if e.spot:
                    freunde.push(db, fid, "pumpt", "/friends", n=name, s=e.spot)
                else:
                    freunde.push(db, fid, "pumpt_ohne", "/friends", n=name)
    for k, e in alt.items():
        if k not in neu:
            db.delete(e)
    db.commit()
    return {"ok": True}


def aktive_dazu(db: Session, ich: int) -> list[dict]:
    """Fremd-Freunde, die gerade pumpen (fuer freunde.aktive_freunde) — Spot: naechster eigener Spot < 150 m."""
    if not konfig.aktiv():
        return []
    from ..spots import abstand_m
    grenze = datetime.now(timezone.utc) - LIVE_GUELTIG
    out = []
    for e in db.query(FedFreundLiveEin).filter(FedFreundLiveEin.freund_id == ich, FedFreundLiveEin.at >= grenze):
        n = db.query(FedFremdNutzer).filter_by(partner_id=e.partner_id, remote_id=e.remote_user).first()
        if n is None or not n.user_id:
            continue
        sid = None
        if e.lat is not None:
            nah = min(((abstand_m(e.lat, e.lon, sp.lat, sp.lon), sp.id) for sp in db.query(models.Spot)
                       .filter(models.Spot.merged_into.is_(None), models.Spot.lat.between(e.lat - 0.01, e.lat + 0.01),
                               models.Spot.lon.between(e.lon - 0.02, e.lon + 0.02))), default=None)
            sid = nah[1] if nah and nah[0] <= 150 else None
        out.append({"user_id": n.user_id, "name": n.display_name, "avatar_url": n.avatar_url,
                    "spot_id": sid, "spot": e.spot})
    return out


# ------------------------------------------------------------------ Partner-Seite: eigener Nutzer handelt
def handeln(db: Session, user: models.User, fid: int, aktion: str) -> dict:
    """Freundschaft mit einem Partner-Fahrer (fed_fremd_nutzer.id) — ueber die normalen Endpunkte mit seinem Schatten."""
    from .. import freunde
    from ..api import friends
    n = db.get(FedFremdNutzer, fid)
    p = db.get(FedPartner, n.partner_id) if n else None
    if n is None or p is None or not p.aktiv:
        raise HTTPException(404, "unbekannt")
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Freunde nur ueber das eigene Konto")
    if aktion in ("anfragen", "annehmen"):
        # 01.12.2026 (Review A13): unter 16 keine Freundschaft mit Fahrern anderer Server; Ablehnen/Beenden bleibt
        from .jugend import interaktion_sperre
        interaktion_sperre(user)                # erweitert 01.12.2026: auch ohne „Ja" nicht
    s = anmeldung.schatten_konto(db, p, n.remote_id, n.display_name, n.land, n.avatar_url)
    db.commit()
    fn = {"anfragen": friends.anfragen, "annehmen": friends.annehmen, "ablehnen": friends.ablehnen,
          "beenden": friends.beenden}.get(aktion)
    if fn is None:
        raise HTTPException(404, "aktion")
    fn(s.id, user=user, db=db)
    if aktion == "beenden":
        db.query(FedFreundLive).filter_by(user_id=user.id, freund_id=s.id).delete()
        db.commit()
    import threading
    threading.Thread(target=_jetzt_weiter, daemon=True).start()
    return stand_fuer(db, user, n)


def stand_fuer(db: Session, user: models.User, n: FedFremdNutzer) -> dict:
    from .. import freunde
    if not n.user_id:
        return {"freundschaft": None, "live": False}
    return {"freundschaft": freunde.beziehung(db, user.id, n.user_id),
            "live": db.query(FedFreundLive.id).filter_by(user_id=user.id, freund_id=n.user_id).first() is not None}


def live_setzen(db: Session, user: models.User, fid: int, an: bool) -> dict:
    """Zustimmung: dieser Fremd-Freund darf meinen Live-Spot sehen (zusaetzlich noetig: Stufe >= 2 an seinen Partner)."""
    n = db.get(FedFremdNutzer, fid)
    if n is None or not n.user_id:
        raise HTTPException(404, "unbekannt")
    if an:
        from .jugend import interaktion_sperre
        interaktion_sperre(user)                # Review A13 (01.12.2026): Live-Spot ueber Servergrenzen nur mit „Ja"
    row = db.query(FedFreundLive).filter_by(user_id=user.id, freund_id=n.user_id).first()
    if an and row is None:
        db.add(FedFreundLive(user_id=user.id, freund_id=n.user_id))
    elif not an and row is not None:
        db.delete(row)
    p = db.get(FedPartner, n.partner_id)
    from .register import eintragen                     # AUFTRAG-4: Nachweis
    eintragen(db, user.id, f"live:{p.instanz if p else n.partner_id}:{n.remote_id}", "erteilt" if an else "widerrufen")
    db.commit()
    return stand_fuer(db, user, n)


def _jetzt_weiter() -> None:
    import os
    if os.environ.get("FED_DM_SOFORT", "1") == "0":
        return
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        weiterleiten(db)
    except Exception:  # noqa: BLE001
        log.exception("Federation: Freunde sofort weiterleiten")
    finally:
        db.close()
