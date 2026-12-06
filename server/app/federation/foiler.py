"""Foiler-Seite eines Partner-Fahrers (SYNC-MATRIX Punkt 5, 11.11.2026).

Stufe 1: Name, Land, Profilbild, Supporter-Stufe (art `nutzer`, wie lokal neben dem Namen sichtbar) — daraus baut der
Partner eine Minimalseite. Stufe 2 (seit 01.12.2026: „Stufe 2 netzweit" des Fahrers + wirksame Stufe-2-Verbindung; vorher
Freigabe je Partner) bzw. bestaetigter Freund: die Seite kommt LIVE von der Heimat
(/fed/v1/foiler/<id>), nichts wird kopiert. Die Heimat rechnet sie mit der normalen Funktion (community.foiler_profil)
aus Sicht eines Unbekannten — also nur die Abschnitte, die der Fahrer fuer alle freigibt, nie Freundes-Teile (Gewicht)
— und nimmt alles Lokale heraus: Nutzer-/Session-/Spot-IDs werden zu session_uuid bzw. Namen, Bilder zu absoluten
Adressen (der Partner holt sie selbst, medien.py).
"""
from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from .modelle import FedFremdNutzer, FedFremdSession, FedPartner
from . import kennung


# ------------------------------------------------------------------ Heimat
def heimat_seite(db: Session, p: FedPartner, user_id: int, betrachter: str | None = None) -> dict:
    """`betrachter` = Nutzer-ID beim Partner. Ist er (sein Schatten hier) bestaetigter Freund, sieht er die GANZE Seite
    inkl. Gewicht, wie ein lokaler Freund (Jan 11.11.2026) — auch ohne Stufe-2-Freigabe, die Freundschaft ist die
    Zustimmung. Sonst nur mit Stufe 2 und nur die Abschnitte fuer alle."""
    from .. import freunde
    from ..api import community
    from .stufe1 import _abs
    freund = None
    if betrachter:
        n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=str(betrachter)).first()
        if n is not None and n.user_id and freunde.ist_freund(db, n.user_id, user_id):
            freund = db.get(models.User, n.user_id)
    # 01.12.2026 (Review B7 / audit-vorschau 9, audit-stufe234 L4): die Live-Seite haengt an „Stufe 2 netzweit"
    # (details_netz.zustimmung + Ja) und an einer WIRKSAMEN Stufe-2-Verbindung zu p — dieselbe Regel, nach der die
    # Stufe-2-Details hinausgehen. Die Freigabe je Partner (FedFreigabe stufe >= 2) gibt es seit 01.12.2026 nicht mehr;
    # mit ihr ging die Seite fuer „Stufe 2 netzweit" nie. Bestaetigte Freunde sehen sie weiter (Freundschaft ueber
    # Servergrenzen setzt seit Runde 1 auf beiden Seiten die Einwilligung voraus, freunde_netz).
    from . import details_netz
    from .jugend import hat_ja, ist_jung
    from .modelle import wirksame_stufe
    eigner = db.get(models.User, user_id)
    # Ohne Ja geht nichts hinaus, auch nicht an Freunde: nach einem Widerruf bleibt die Freundschaftszeile HIER stehen
    # (beim Partner geht sie als „weg", freunde_netz.weiterleiten), die Seite gibt es dann trotzdem nicht mehr.
    if not p.aktiv or eigner is None or not hat_ja(eigner):
        raise HTTPException(404, "not found")
    if ist_jung(eigner):
        raise HTTPException(404, "not found")          # AUFTRAG-5 E5: unter 16 verlaesst nichts den Knoten
    s2 = not p.nur_relay and wirksame_stufe(p) >= 2 and details_netz.zustimmung(eigner)
    if freund is None and not s2:
        raise HTTPException(404, "not found")
    gast = freund or models.User(id=0, is_admin=False, social_allowed=True, hidden=False, blocked=False)   # Unbekannter, nie gespeichert
    r = community.foiler_profil(user_id, user=gast, db=db, titel=False, als=None)
    _paare = db.query(models.Session.id, models.Session.session_uuid).filter(models.Session.user_id == user_id).all()
    uuid = {i: kennung.netz(i) for i, _u in _paare}
    _nach_uuid = {u: kennung.netz(i) for i, u in _paare}
    rek = ((r.get("rekorde") or {}).get("records") or {})
    out = {k: r.get(k) for k in ("name", "land", "supporter", "seit", "homespot", "uhren", "foils", "kanal", "zeigt")
           if r.get(k) is not None}
    if freund is not None:
        out["freund"] = True
        if r.get("gewicht_kg"):
            out["gewicht_kg"] = r["gewicht_kg"]          # nur fuer bestaetigte Freunde, wie lokal
    out["rekorde"] = {k: {"value": v.get("value"), "started_at": v.get("started_at"),
                          "session_uuid": uuid.get(v.get("session_id"))}
                      for k, v in rek.items() if isinstance(v, dict) and v.get("value") is not None}
    # Summen wie auf der lokalen Profilseite (Sessions, Laeufe, km, Zeit, Pumps) — dieselben 12 Monate, dieselbe Freigabe
    # („Rekorde zeigen"): foiler_profil liefert `rekorde` nur, wenn der Fahrer den Abschnitt zeigt (02.12.2026)
    st = r.get("rekorde") or {}
    out["summen"] = {k: st[k] for k in ("count", "runs_total", "foiling_km", "foiling_min", "pumps")
                     if isinstance(st.get(k), (int, float))}
    out["team_abzeichen"] = [{k: a.get(k) for k in ("rang", "event", "team", "farbe", "kennzahl", "sportart", "wert",
                                                    "datum", "global")} for a in r.get("team_abzeichen") or []]
    out["teams"] = [{"name": t.get("name"), "logo_url": _abs(t.get("logo_url")), "farbe": t.get("farbe"),
                     "land": t.get("land")} for t in r.get("teams") or []]
    out["medien"] = [{"kind": m["kind"], "url": _abs(m.get("url")) if m.get("url") else None,
                      "youtube_url": m.get("youtube_url"), "session_uuid": uuid.get(m.get("session_id")),
                      "started_at": m.get("started_at")} for m in (r.get("medien") or [])[:60]]
    out["spot_notizen"] = [n.get("name") for n in r.get("spot_notizen") or []]
    out["sessions"] = [uuid.get(o.get("id")) or _nach_uuid.get(o.get("session_uuid"))
                       for o in r.get("sessions") or [] if isinstance(o, dict)]
    out["sessions"] = [x for x in out["sessions"] if x]
    return _netz_privat_anwenden(out, eigner)


def _netz_privat_anwenden(out: dict, u) -> dict:
    """Netz-Privatsphaere (Fahrer UND Knoten, netzprivat.wirksam) auf die Live-Seite — auch fuer Freunde, „Ort aus gilt
    ueberall" (Jan 01.12.2026, Review B7 / audit-immer L5): Ort aus -> kein Heimspot, keine Spot-Beschreibungen (Spot-Namen);
    Startzeit aus -> Zeiten der Rekorde und Medien nur auf die volle Stunde (wie Stufe 1, stufe1.aktueller_stand)."""
    from datetime import datetime
    from .netzprivat import wirksam
    w = wirksam(u)
    if not w["ort"]:
        for k in ("homespot", "homespot_id"):
            out.pop(k, None)
        out["spot_notizen"] = []
        if isinstance(out.get("zeigt"), dict):
            out["zeigt"] = {**out["zeigt"], "homespot": False, "spots": False}

    def _stunde(t):
        if not t:
            return t
        try:
            return datetime.fromisoformat(str(t)).replace(minute=0, second=0, microsecond=0).isoformat()
        except ValueError:
            return None
    if not w["uhrzeit"]:
        for v in (out.get("rekorde") or {}).values():
            if isinstance(v, dict):
                v["started_at"] = _stunde(v.get("started_at"))
        for m in out.get("medien") or []:
            m["started_at"] = _stunde(m.get("started_at"))
    return out


# ------------------------------------------------------------------ Partner
def partner_seite(db: Session, user: models.User, fid: int) -> dict:
    """Seite fuer /federation/foiler/<fid> (fid = Zeile in fed_fremd_nutzer, die Instanz bleibt verborgen)."""
    from . import medien, signatur
    n = db.get(FedFremdNutzer, fid)
    p = db.get(FedPartner, n.partner_id) if n else None
    if n is None or p is None or not p.aktiv:
        raise HTTPException(404, "not found")
    # Relay-Herkunft: nichts bei ihr anfragen (Jan 13.11.) — aber die Stufe-1-Seite aus der lokalen Kopie zeigen
    # (federationsweit, 27.11.2026: vorher 404, obwohl Name, Land, Bild, Sessions und Plattform hier lagen)
    basis = {"name": n.display_name, "land": n.land, "avatar_url": n.avatar_url, "remote_id": n.remote_id,
             "supporter": {"stufe": n.supporter} if n.supporter else None,
             "stufe": 1}
    if user.is_admin:
        basis["heimat"] = p.instanz
    live = None
    if not p.nur_relay:
        # Security-Review 06.12.2026 (Jan 05.12.2026: „keine Kennung, keine ID … ohne Zustimmung"): die eigene Kennung als
        # `betrachter` nur von Fahrern, die ueber Servergrenzen interagieren duerfen (Ja, nicht unter 16, kein Testkonto) —
        # vorher erfuhr der Partner bei JEDEM Aufruf der Seite, welcher Fahrer sie ansah. Gebraucht wird sie nur fuer
        # Freunde, und Freundschaften ueber Servergrenzen setzen das Ja ohnehin voraus (freunde_netz).
        from .jugend import interaktion_erlaubt
        pf = f"/fed/v1/foiler/{n.remote_id}" + (f"?betrachter={kennung.fahrer(user.id)}" if interaktion_erlaubt(user) else "")
        try:
            r = signatur.anfrage(p, "GET", pf, None, timeout=10)
            live = r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001 — Heimat aus: Stufe-1-Seite
            live = None
    if live:
        basis.update(live)
        basis["stufe"] = 2
        basis["name"], basis["avatar_url"] = n.display_name or live.get("name"), n.avatar_url
        for m in basis.get("medien") or []:
            if m.get("url"):
                m["url"] = medien.lokal(db, m["url"])
        for t in basis.get("teams") or []:
            from .avatare import lokal
            t["logo_url"] = lokal(db, t.get("logo_url"), warten=False)      # R2-F10: Hintergrund
        bekannt = {u for (u,) in db.query(FedFremdSession.session_uuid).filter(
            FedFremdSession.partner_id == p.id, FedFremdSession.session_uuid.in_(
                [x for x in basis.get("sessions") or [] if x] or ["-"]))}
        basis["sessions"] = [x for x in basis.get("sessions") or [] if x in bekannt]
        basis["medien"] = [m for m in basis.get("medien") or [] if m.get("url") or m.get("youtube_url")]
    else:
        basis["sessions"] = [u for (u,) in db.query(FedFremdSession.session_uuid)
                             .filter_by(partner_id=p.id, remote_user_id=n.remote_id)
                             .order_by(FedFremdSession.started_at.desc()).limit(5)]
    basis["sessions"] = _kacheln(db, p.id, basis["sessions"])
    from .freunde_netz import stand_fuer
    basis.update(stand_fuer(db, user, n))      # Freundschaft + Live-Zustimmung aus meiner Sicht
    if p.nur_relay:
        basis["weitergereicht"] = True          # kein direkter Weg zur Heimat: keine Freundschaftsanfrage (freunde_netz)
    # Plattform der Heimat (plattform.py, 27.11.2026): nur wenn deren Betreiber sie zeigen laesst. Nach dem live-Update
    # gesetzt, damit die Heimat das Feld nicht selbst in ihre Seite schreiben kann.
    from .plattform import anzeige
    basis["plattform"] = anzeige(p)
    return basis


def _kacheln(db: Session, pid: int, uuids: list[str]) -> list[dict]:
    """Die letzten Sessions als dieselbe Karte wie lokal (bestenlisten.fremd_brief, Jan 02.12.2026: „warum sehen die
    latest 5 sessions auf einem node so langweilig aus") — Kennzahlen, Foil, Ausruestung, Titel aus Stufe 1, Spur und
    Foto aus Stufe 2."""
    from .bestenlisten import fremd_brief
    rows = {f.session_uuid: f for f in db.query(FedFremdSession).filter(
        FedFremdSession.partner_id == pid, FedFremdSession.session_uuid.in_(uuids or ["-"]))}
    p = db.get(FedPartner, pid)
    nutzer = {}
    out = []
    for u in uuids:
        f = rows.get(u)
        if f is None:
            continue
        d = json.loads(f.daten_json or "{}")
        if f.remote_user_id not in nutzer:
            nutzer[f.remote_user_id] = db.query(FedFremdNutzer).filter_by(partner_id=pid, remote_id=f.remote_user_id).first()
        brief, _ = fremd_brief(f, p, d, nutzer[f.remote_user_id], db)
        # alte Felder fuer aeltere Web-Fassungen im Cache (bis zum naechsten Laden)
        brief.update({"uuid": u, "start": brief["started_at"], "ort": d.get("ort"),
                      "foiling_distance_m": d.get("foiling_distance_m")})
        out.append(brief)
    return out
