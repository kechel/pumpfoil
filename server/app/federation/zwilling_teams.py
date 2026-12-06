"""Stufe 5: Teams + Team-Events im Zwillings-Spiegel und bei der Uebernahme (12.11.2026).

Baustein (3) der Reihenfolge vom 12.11. Faellt ein Knoten endgueltig aus, uebernimmt sein
Zwilling die Konten (zwilling.uebernehmen) — bis heute ohne Teams: Team-Seiten, Mitgliedschaften, Bestenlisten-
Definitionen und Team-Events (auch globale, samt eingefrorenen Ergebnissen) waeren verloren gewesen.

Spiegeln: jedes Team reist GENAU EINMAL mit, im Kontoblock seines Traegers (aktiver Leiter mit der kleinsten ID, sonst
das aelteste aktive Mitglied dieses Knotens). Personen stehen als Verweis {heimat, id}: eigene Nutzer mit der eigenen
Instanz, Gaeste anderer Instanzen mit deren Instanz + Fremd-ID — so findet der Zwilling sie bei sich wieder (eigene
uebernommene Konten, seine eigenen Nutzer, seine Gast-Konten). Bilder (Teambild, Wappen, Eventbilder) als Bytes.

Uebernehmen (nach den Konten): Teams anlegen (Adresse belegt -> Zusatz „-2"…), Mitglieder zuordnen (unbekannte
uebersprungen + gezaehlt), Team-Spots auf eigene Spots im Umkreis von 150 m, Tafeln, Events mit allen festgehaltenen
Staenden (Teilnehmer, Team-Zuordnung, Ergebnisse: Nutzer-, Team- und Session-IDs umgeschrieben), Team-Wahl je Event.
Einladungslinks werden NICHT uebernommen (Token verschluesselt mit dem Schluessel des Zwillings) — Leiter erzeugen neue.
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path

from sqlalchemy.orm import Session

from .. import models

TEAM_OHNE = ("id", "angelegt_von", "logo_url", "banner_url", "frei_logo_url", "frei_banner_url", "geloescht_von")
EVENT_OHNE = ("id", "team_id", "banner_url", "geloescht_von")


def _zeile(obj, ohne) -> dict:
    from .zwilling import _zeile as z
    return z(obj, ohne=ohne)


def _bild(url: str | None) -> dict | None:
    from .stufe4 import _media_bytes
    b = _media_bytes(url)
    return {"name": Path(url).name, "daten": base64.b64encode(b).decode()} if b else None


def _gaeste(db: Session) -> dict[int, tuple[str, str]]:
    from .modelle import FedFremdNutzer, FedPartner
    return {n.user_id: (p.instanz, n.remote_id) for n, p in db.query(FedFremdNutzer, FedPartner)
            .join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id).filter(FedFremdNutzer.user_id.isnot(None))}


def _ref(uid: int | None, gaeste: dict, ich: str) -> dict | None:
    if uid is None:
        return None
    g = gaeste.get(uid)
    return {"heimat": g[0], "id": g[1]} if g else {"heimat": ich, "id": str(uid)}


def traeger(db: Session, team_id: int, gaeste: dict) -> int | None:
    M = models.TeamMitglied
    ms = [m for m in db.query(M).filter_by(team_id=team_id, status="aktiv").order_by(M.id) if m.user_id not in gaeste]
    leiter = sorted(m.user_id for m in ms if m.rolle == "leiter")
    return leiter[0] if leiter else (ms[0].user_id if ms else None)


def _session_uuids(db: Session, *texte: str | None) -> dict[str, str]:
    ids: set[int] = set()

    def such(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "session_id" and isinstance(v, int):
                    ids.add(v)
                else:
                    such(v)
        elif isinstance(x, list):
            for v in x:
                such(v)
    for t in texte:
        if t:
            try:
                such(json.loads(t))
            except ValueError:
                pass
    if not ids:
        return {}
    return {str(i): u for i, u in db.query(models.Session.id, models.Session.session_uuid).filter(models.Session.id.in_(ids))}


def teams_block(db: Session, u) -> list[dict]:
    """Alle Teams, deren Traeger `u` ist — vollstaendig, fuer den Zwillings-Spiegel."""
    from . import konfig
    ich, gaeste = konfig.instanz(), _gaeste(db)
    out = []
    ids = [t for (t,) in db.query(models.TeamMitglied.team_id).filter_by(user_id=u.id, status="aktiv")]
    for t in db.query(models.Team).filter(models.Team.id.in_(ids or [-1]), models.Team.geloescht_am.is_(None)):
        if traeger(db, t.id, gaeste) != u.id:
            continue
        spots = []
        for ts in db.query(models.TeamSpot).filter_by(team_id=t.id):
            sp = db.get(models.Spot, ts.spot_id)
            if sp is not None and sp.lat is not None:
                spots.append({"id": ts.spot_id, "lat": sp.lat, "lon": sp.lon, "name": sp.name})
        events = []
        for e in db.query(models.TeamEvent).filter_by(team_id=t.id).order_by(models.TeamEvent.id):
            ev = _zeile(e, EVENT_OHNE)
            ev["_id"], ev["_banner"] = e.id, _bild(e.banner_url)
            ev["_wahl"] = [{"wer": _ref(w.user_id, gaeste, ich), "team": w.team_id}
                           for w in db.query(models.TeamEventTeamWahl).filter_by(event_id=e.id)]
            ev["_sessions"] = _session_uuids(db, e.ergebnis_json, e.summen_ergebnis_json)
            ev["_teams"] = {str(x.id): x.slug for x in db.query(models.Team).filter(models.Team.id.in_(
                _team_ids(e.team_zuordnung_json) | {w["team"] for w in ev["_wahl"]} or {-1}))}
            events.append(ev)
        out.append({
            "_id": t.id, "zeile": _zeile(t, TEAM_OHNE), "angelegt_von": _ref(t.angelegt_von, gaeste, ich),
            "bilder": {f: _bild(getattr(t, f)) for f in ("logo_url", "banner_url", "frei_logo_url", "frei_banner_url")},
            "mitglieder": [{**_zeile(m, ("id", "team_id", "user_id")), "wer": _ref(m.user_id, gaeste, ich)}
                           for m in db.query(models.TeamMitglied).filter_by(team_id=t.id)],
            "spots": spots,
            "tafeln": [_zeile(x, ("id", "team_id")) for x in db.query(models.TeamTafel).filter_by(team_id=t.id)],
            "events": events})
    return out


def _team_ids(zuordnung: str | None) -> set[int]:
    if not zuordnung:
        return set()
    try:
        z = json.loads(zuordnung)
    except ValueError:
        return set()
    out = {int(k) for k in (z.get("teams") or {}) if str(k).isdigit()}
    for liste in (z.get("mitglieder") or {}).values():
        out |= {int(x) for x in liste or [] if isinstance(x, int)}
    return out


# ------------------------------------------------------------------ Uebernehmen
class Zuordnung:
    """Verweise {heimat, id} des Zwillings -> Nutzer-IDs hier."""

    def __init__(self, db: Session, zwilling: str, idmap: dict[str, int]):
        from . import konfig
        from .modelle import FedFremdNutzer, FedPartner
        self.db, self.zwilling, self.idmap, self.ich = db, zwilling, idmap, konfig.instanz()
        self.gast = {(p.instanz, n.remote_id): n.user_id for n, p in db.query(FedFremdNutzer, FedPartner)
                     .join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id).filter(FedFremdNutzer.user_id.isnot(None))}
        self.fehlt = 0

    def nutzer(self, ref: dict | None) -> int | None:
        if not ref:
            return None
        h, i = ref.get("heimat"), str(ref.get("id"))
        if h == self.zwilling:
            uid = self.idmap.get(i)
        elif h == self.ich:
            uid = int(i) if i.isdigit() and self.db.get(models.User, int(i)) is not None else None
        else:
            uid = self.gast.get((h, i))
        if uid is None:
            self.fehlt += 1
        return uid

    def alt_uid(self, alt: str) -> int | None:
        """Nutzer-ID des Zwillings (in festgehaltenen Staenden) -> hier; Gaeste dort sind dort eigene IDs ohne Verweis,
        deshalb nur die uebernommenen Konten."""
        return self.idmap.get(str(alt))


def _spot_hier(db: Session, s: dict) -> int | None:
    best, bid = 150.0, None
    for sp in db.query(models.Spot).filter(models.Spot.lat.between(s["lat"] - 0.003, s["lat"] + 0.003),
                                           models.Spot.lon.between(s["lon"] - 0.005, s["lon"] + 0.005)):
        d = math.hypot((sp.lat - s["lat"]) * 111_320, (sp.lon - s["lon"]) * 111_320 * math.cos(math.radians(s["lat"])))
        if d < best:
            best, bid = d, sp.id
    return bid


def _bild_schreiben(b: dict | None) -> str | None:
    if not b:
        return None
    from ..media import save_image          # schon einmal geprueft/verkleinert: nur neu ablegen (Transparenz der Wappen bleibt)
    return save_image(base64.b64decode(b["daten"]), subdir="teams", max_dim=1600, transparenz=True)


def _setzen(obj, werte: dict) -> None:
    from .zwilling import _setzen as s
    s(obj, werte)


def _umschreiben(x, z: Zuordnung, teammap: dict[int, int], sessmap: dict[int, int | None]):
    """Festgehaltene Staende: user_id/session_id/team_id umschreiben (rekursiv)."""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if k in ("user_id", "vorher_user_id") and isinstance(v, int):
                out[k] = z.alt_uid(str(v))
            elif k == "session_id" and isinstance(v, int):
                out[k] = sessmap.get(v)
            elif k == "team_id" and isinstance(v, int):
                out[k] = teammap.get(v)
            else:
                out[k] = _umschreiben(v, z, teammap, sessmap)
        return out
    if isinstance(x, list):
        return [_umschreiben(v, z, teammap, sessmap) for v in x]
    return x


def _json_um(text: str | None, z, teammap, sessmap) -> str | None:
    if not text:
        return text
    try:
        return json.dumps(_umschreiben(json.loads(text), z, teammap, sessmap))
    except ValueError:
        return text


def uebernehmen(db: Session, zwilling: str, bloecke: list[list[dict]], idmap: dict[str, int]) -> dict:
    """bloecke = die `teams`-Listen aller uebernommenen Kontobloecke. Idempotent: ein Team mit demselben Namen und
    Anlagedatum gibt es schon -> nur zuordnen."""
    from datetime import datetime as _dt
    z = Zuordnung(db, zwilling, idmap)
    erg = {"teams": 0, "schon_da": 0, "mitglieder": 0, "spots": 0, "spots_ohne": 0, "events": 0, "adresse_neu": 0}
    teammap: dict[int, int] = {}
    alle = [t for b in bloecke for t in b or []]
    for t in alle:
        zl = t["zeile"]
        angelegt = _dt.fromisoformat(zl["angelegt_am"]) if zl.get("angelegt_am") else None
        da = db.query(models.Team).filter_by(name=zl["name"], angelegt_am=angelegt).first() if angelegt else None
        if da is not None:
            teammap[t["_id"]] = da.id
            erg["schon_da"] += 1
            continue
        team = models.Team()
        _setzen(team, zl)
        slug, i = zl["slug"], 2
        while db.query(models.Team.id).filter_by(slug=slug).first() or db.query(models.TeamSlugAlt.id).filter_by(slug=slug).first():
            slug, i = f"{zl['slug'][:36]}-{i}", i + 1
        if slug != zl["slug"]:
            erg["adresse_neu"] += 1
            if team.frei_slug == zl["slug"]:
                team.frei_slug = slug
        team.slug = slug
        team.angelegt_von = z.nutzer(t.get("angelegt_von"))
        for f, b in (t.get("bilder") or {}).items():
            setattr(team, f, _bild_schreiben(b))
        db.add(team)
        db.flush()
        teammap[t["_id"]] = team.id
        erg["teams"] += 1
        erg.setdefault("team_ids", []).append(team.id)
        for m in t.get("mitglieder") or []:
            uid = z.nutzer(m.get("wer"))
            if uid is None or db.query(models.TeamMitglied.id).filter_by(team_id=team.id, user_id=uid).first():
                continue
            mm = models.TeamMitglied(team_id=team.id, user_id=uid)
            _setzen(mm, {k: v for k, v in m.items() if k != "wer"})
            if mm.primaer and db.query(models.TeamMitglied.id).filter_by(user_id=uid, primaer=True).first():
                mm.primaer = False          # hoechstens ein primaeres Team je Nutzer (teams.primaer_setzen)
            db.add(mm)
            erg["mitglieder"] += 1
        for s in t.get("spots") or []:
            sid = _spot_hier(db, s)
            if sid is None:
                erg["spots_ohne"] += 1
                continue
            if not db.query(models.TeamSpot.id).filter_by(team_id=team.id, spot_id=sid).first():
                db.add(models.TeamSpot(team_id=team.id, spot_id=sid))
                erg["spots"] += 1
        for tf in t.get("tafeln") or []:
            x = models.TeamTafel(team_id=team.id)
            _setzen(x, tf)
            db.add(x)
    db.flush()
    # Events erst, wenn alle Teams eine neue ID haben (Zuordnungen verweisen auf andere Teams)
    for t in alle:
        tid = teammap.get(t["_id"])
        if tid is None:
            continue
        for ev in t.get("events") or []:
            beginn = _dt.fromisoformat(ev["start"]) if ev.get("start") else None
            if db.query(models.TeamEvent.id).filter_by(team_id=tid, titel=ev["titel"], start=beginn).first():
                continue
            sessmap = {int(k): sid for k, u in (ev.get("_sessions") or {}).items()
                       for sid in [db.query(models.Session.id).filter_by(session_uuid=u).scalar()]}
            e = models.TeamEvent(team_id=tid)
            _setzen(e, {k: v for k, v in ev.items() if not k.startswith("_")})
            e.banner_url = _bild_schreiben(ev.get("_banner"))
            spot_map = {s["id"]: _spot_hier(db, s) for t2 in alle for s in t2.get("spots") or []}
            if e.spots_json:
                try:
                    e.spots_json = json.dumps([spot_map[i] for i in json.loads(e.spots_json) if spot_map.get(i)]) or None
                except (ValueError, TypeError):
                    pass
            if e.teilnehmer_json:
                try:
                    e.teilnehmer_json = json.dumps([u for u in (z.alt_uid(str(i)) for i in json.loads(e.teilnehmer_json)) if u])
                except (ValueError, TypeError):
                    pass
            if e.team_zuordnung_json:
                try:
                    zz = json.loads(e.team_zuordnung_json)
                    zz["mitglieder"] = {str(nu): [teammap.get(x) for x in liste if teammap.get(x)]
                                        for alt, liste in (zz.get("mitglieder") or {}).items()
                                        for nu in [z.alt_uid(alt)] if nu}
                    zz["teams"] = {str(teammap[int(k)]): v for k, v in (zz.get("teams") or {}).items()
                                   if str(k).isdigit() and int(k) in teammap}
                    e.team_zuordnung_json = json.dumps(zz)
                except (ValueError, TypeError, AttributeError):
                    pass
            for f in ("ergebnis_json", "summen_ergebnis_json"):
                setattr(e, f, _json_um(getattr(e, f), z, teammap, sessmap))
            db.add(e)
            db.flush()
            erg["events"] += 1
            for w in ev.get("_wahl") or []:
                uid, nt = z.nutzer(w.get("wer")), teammap.get(w.get("team"))
                if uid and nt:
                    db.add(models.TeamEventTeamWahl(event_id=e.id, user_id=uid, team_id=nt))
    erg["nicht_zugeordnet"] = z.fehlt
    db.commit()
    return erg
