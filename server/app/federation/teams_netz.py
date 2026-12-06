"""Teams anderer Instanzen in der Team-Rangliste globaler Events.

Bis 11.11.2026 zaehlten Partner-Fahrer in globalen Events nur einzeln; ihre Teams kannte der Gastgeber nicht. Jetzt
kommen die oeffentlichen Teams der Partner per Stufe 1 (art `team`, fed_fremd_team) und werden hier in die Zuordnung
„wer zaehlt fuer welches Team" (teams.team_zuordnung) eingehaengt — nach derselben Regel wie lokal: genau EIN Team je
Fahrer, das primaere, sonst das groesste, bei Gleichstand das frueher beigetretene (eine Event-Wahl gibt es fuer
Partner-Fahrer hier nicht; die trifft man bei seiner Heimat).

Schluessel: Partner-Fahrer ohne lokales Konto stehen in den Event-Zeilen mit `fed_key` = "fed:<partner_id>:<remote_id>"
(bestenlisten.team_gaeste_dazu); Gaeste mit Schatten-Konto mit ihrer lokalen ID — sind sie hier selbst in einem Team,
gilt das (bewusst beigetreten). Partner-Teams heissen in der Zuordnung "f<partner_id>-<team_id>", Slug leer (`extern`).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from . import kennung, konfig
from .modelle import FedFremdNutzer, FedFremdTeam, FedPartner


def schluessel(z: dict):
    """Schluessel einer Event-Zeile fuer Zuordnung/Wertung: lokale ID, sonst fed_key."""
    return z.get("user_id") if z.get("user_id") is not None else z.get("fed_key")


def _event_teams(db: Session, event_id: int | None) -> list[tuple[int, str, str, list[dict]]]:
    """(partner_id, Instanz, remote_id, Teams) der Teilnehmer mit Event-Daten dieses Events."""
    if event_id is None:
        return []
    from .event_daten import teilnehmer
    inst = {p.id: p.instanz for p in db.query(FedPartner).filter_by(aktiv=True)}
    return [(n.partner_id, inst.get(n.partner_id, ""), n.remote_id, n.teams) for n in teilnehmer(db, event_id) if n.teams]


def zuordnung_dazu(db: Session, z: dict, event_id: int | None = None) -> dict:
    if not konfig.aktiv():
        return z
    from .fedweit import zuordnung_filtern
    z = zuordnung_filtern(db, z, event_id)      # federationsweit: nur Teams mit angenommenen Team-Bedingungen (AUFTRAG-2 3.6)
    rows = (db.query(FedFremdTeam, FedPartner).join(FedPartner, FedPartner.id == FedFremdTeam.partner_id)
            .filter(FedPartner.aktiv.is_(True)).all())
    ev_teams = _event_teams(db, event_id)
    if not rows and not ev_teams:
        return z
    schatten = {(n.partner_id, n.remote_id): n.user_id for n in db.query(FedFremdNutzer).filter(FedFremdNutzer.user_id.isnot(None))}
    inst_id = {i: pid for pid, i in db.query(FedPartner.id, FedPartner.instanz)}
    kand: dict[str, list[tuple]] = {}
    groesse: dict[str, int] = {}
    for t, p in rows:
        d = json.loads(t.daten_json or "{}")
        tid = f"f{p.id}-{t.remote_id}"
        z["teams"][tid] = {"slug": "", "extern": True, "heimat": p.instanz, "name": d.get("name") or "?", "logo_url": d.get("logo"),
                           "farbe": d.get("farbe"), "land": d.get("land"), "banner_url": None, "banner_fokus": None}
        groesse[tid] = len(d.get("mitglieder") or [])
        for m in d.get("mitglieder") or []:
            mp = p.id
            if m.get("heimat"):                  # ueber das Netz beigetreten (teams_beitritt.py): Kennung bei SEINER Heimat
                if str(m["heimat"]).lower() == konfig.instanz():
                    lid = kennung.fahrer_lokal_id(str(m.get("id")))      # Protokoll 9: unsere Kennung -> Konto
                    if lid is None:
                        continue
                    key = str(lid)
                    seit = None
                    kand.setdefault(key, []).append((tid, False, seit))
                    continue
                mp = inst_id.get(str(m["heimat"]).lower())
                if mp is None:
                    continue
            uid = schatten.get((mp, str(m.get("id"))))
            key = str(uid) if uid else f"fed:{mp}:{m.get('id')}"
            seit = None
            try:
                seit = datetime.fromisoformat(m["seit"]) if m.get("seit") else None
            except ValueError:
                pass
            kand.setdefault(key, []).append((tid, bool(m.get("primaer")), seit))
    # Teams aus den Event-Daten (20.11.2026): kommen mit dem Fahrer ueber jede Stufe-2-Verbindung, nicht nur von direkten
    # Partnern. Gleiche Schluessel wie oben (f<partner>-<team>), damit beide Quellen zusammenfallen.
    for p_id, instanz, remote, teams in ev_teams:
        key = f"fed:{p_id}:{remote}"
        for d in teams:
            tid = f"f{p_id}-{d.get('id')}"
            z["teams"].setdefault(tid, {"slug": "", "extern": True, "heimat": instanz, "name": d.get("name") or "?",
                                        "logo_url": d.get("logo"), "farbe": d.get("farbe"), "land": d.get("land"),
                                        "banner_url": None, "banner_fokus": None})
            groesse[tid] = max(groesse.get(tid, 0), int(d.get("groesse") or 0))
            seit = None
            try:
                seit = datetime.fromisoformat(d["seit"]) if d.get("seit") else None
            except ValueError:
                pass
            if not any(k[0] == tid for k in kand.get(key, [])):
                kand.setdefault(key, []).append((tid, bool(d.get("primaer")), seit))
    fern = datetime.max.replace(tzinfo=timezone.utc)
    for key, liste in kand.items():
        if key in z["mitglieder"]:
            continue                                   # hier selbst Mitglied eines Teams: das gilt
        prim = [k[0] for k in liste if k[1]]
        z["mitglieder"][key] = [prim[0] if prim else min(liste, key=lambda k: (-groesse.get(k[0], 0), k[2] or fern, k[0]))[0]]
    return z


# ------------------------------------------------------------------ Team im Netz: Liste und Seite (27.11.2026)
def _netz_teams(db: Session):
    return (db.query(FedFremdTeam, FedPartner).join(FedPartner, FedPartner.id == FedFremdTeam.partner_id)
            .filter(FedPartner.aktiv.is_(True)).all())   # auch Relay-Herkuenfte: federationsweit


def liste(db: Session) -> list[dict]:
    """Partner-Teams mit `netz: true` (deren Leitung hat Fassung 2 angenommen). Instanz nur ueber die Plattform-
    Kennung, wenn deren Betreiber sie zeigen laesst (plattform.py) — sonst nichts."""
    if not konfig.aktiv():
        return []
    from .plattform import anzeige
    out = []
    for t, p in _netz_teams(db):
        d = json.loads(t.daten_json or "{}")
        if not d.get("netz"):
            continue
        out.append({"id": t.id, "name": d.get("name") or "?", "logo_url": d.get("logo"), "farbe": d.get("farbe"),
                    "land": d.get("land"), "mitglieder_anzahl": len(d.get("mitglieder") or []), "plattform": anzeige(p)})
    out.sort(key=lambda x: (-x["mitglieder_anzahl"], x["name"].lower()))
    return out


def seite(db: Session, fid: int) -> dict:
    """Teamseite eines Partner-Teams: Auftritt + Mitgliederliste. Mitglieder mit Stufe-1-Kopie (netzweit) verlinken auf
    ihre Foiler-Seite und tragen ihr lokal kopiertes Profilbild; die anderen nur mit Namen."""
    from fastapi import HTTPException
    from .plattform import anzeige
    t = db.get(FedFremdTeam, fid)
    p = db.get(FedPartner, t.partner_id) if t else None
    if t is None or p is None or not p.aktiv:
        raise HTTPException(404, "not found")
    d = json.loads(t.daten_json or "{}")
    if not d.get("netz"):
        raise HTTPException(404, "not found")
    from .. import models
    ich = konfig.instanz()
    inst_id = {i: pid for pid, i in db.query(FedPartner.id, FedPartner.instanz)}
    rang = {"leiter": 0, "moderator": 1}
    mitglieder = []
    for m in d.get("mitglieder") or []:
        h = str(m.get("heimat") or "").lower() or p.instanz     # ueber das Netz beigetreten: Heimat des Mitglieds
        e = {"name": m.get("name") or "?", "avatar_url": None, "fid": None, "uid": None,
             "rolle": m.get("rolle") or "mitglied", "seit": m.get("seit")}
        if h == ich:
            lid = kennung.fahrer_lokal_id(str(m.get("id") or ""))
            u = db.get(models.User, lid) if lid is not None else None
            if u is not None:
                e.update(name=u.display_name or e["name"], avatar_url=u.avatar_url, uid=u.id)
        elif h in inst_id:
            n = db.query(FedFremdNutzer).filter_by(partner_id=inst_id[h], remote_id=str(m.get("id"))).first()
            if n is not None:
                e.update(name=n.display_name or e["name"], avatar_url=n.avatar_url, fid=n.id)
        mitglieder.append(e)
    mitglieder.sort(key=lambda x: (rang.get(x["rolle"], 2), x["name"].lower()))
    return {"id": t.id, "name": d.get("name") or "?", "logo_url": d.get("logo"), "farbe": d.get("farbe"),
            "land": d.get("land"), "beschreibung": d.get("beschreibung") or "", "mitglieder": mitglieder,
            "plattform": anzeige(p), "beitritt": d.get("beitritt") or "zu"}
