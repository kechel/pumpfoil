"""REST: Stufe 1 und 2 vollstaendig fuer Anbieter-Fahrer (01.12.2026).

Jan, 01.12.2026: „die rest-api muss lvl1 und lvl2 vollstaendig abdecken". Grundlage: Audit
dem Review vom 01.12.2026 (REST, Luecken Stufe 1/2). Was ein Fahrer im Web fuer Stufe 1 und 2
einstellen kann bzw. sieht, kann ein Anbieter-Knoten, der nur per REST angebunden ist, hier ebenso:

  Zustimmung      GET /texte (die Texte selbst), GET /fahrer/{id}/zustimmung (Stand inkl. Fassungen, Sperren, Auto-Events),
                  PUT /fahrer/{id}/stufe (0 nicht teilnehmen | 1 | 2 in einem Schritt, wie die Wahl im Web),
                  GET/PUT /fahrer/{id}/netz-privat (ort, uhrzeit, puls; Knoten-Sperren; beim_ja wie der Dialog)
  Events          GET /events, GET /events/{gastgeber}/{id} (Ergebnis), GET /fahrer/{id}/events[/{gastgeber}/{id}]
                  (Teilnahme inkl. automatischer, Bausteine mit Text), PUT /fahrer/{id}/events/{gastgeber}/{id}
                  (beitreten mit Bedingungs-Hash, absagen — auch die automatische Teilnahme mit Stufe 2)
  Sessions        PATCH /sessions/{id} (Bildunterschrift, Foil, Brett, Stab, Mast, Shim, Ausruestung inkl. „rumpf",
                  Sportart, Ort-Sichtbarkeit), GET /foils (Katalog)
  Als Fahrer      /fahrer/{id}/einstellungen, /avatar, /bretter, /stabs, /ausruestung (Web-Routen, Proxy wie Teams)
  Ansichten       /fahrer/{id}/feed, /spots, /spot-karte, /performance, /foiler/{uid}, /netz/foiler/{fid},
                  /netz/sessions/{uuid}, /netz/spot — was ein Web-Fahrer von Partner-Inhalten sieht (Proxy)
  Plattformen     GET /netz/plattformen (Plattform-Kennung samt Schaufenster werbung/werbung_breit je Knoten)

Grundsatz (Memory federation-rest-gleicher-betreiber): REST gehoert datenrechtlich dem Betreiber des Knotens und sieht
alle lokalen Fahrer. Die Proxy-Aufrufe laufen ALS der Fahrer durch dieselben Routen wie das Web (rest_teams._intern),
damit jede Regel unveraendert gilt; die Zustimmungen schreiben direkt, mit Weg `rest`, Anbieter und Zeitpunkt.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .rest import FedRestAnbieter, _eigene_session, _fahrer, _fahrer_out, _mit_etag, anbieter
from .rest_teams import _intern, _query

router = APIRouter(tags=["federation-rest"])
_UUID = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")
_GASTGEBER = re.compile(r"^[a-z0-9.-]{1,120}$")


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _zeitpunkt(v) -> str | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).isoformat()
    except ValueError:
        raise HTTPException(400, "zeitpunkt: ISO-8601")


# ------------------------------------------------------------------------------------------------- Texte (L7/D17)
def _spr(sprache: str | None, accept_language: str | None) -> str:
    """Sprache der Texte (06.12.2026: alle App-Sprachen): ?sprache= vor Accept-Language, ohne beides Deutsch (wie bisher).
    Unbekannte Sprachen -> Englisch; fehlende Uebersetzungen fallen je Text auf Englisch bzw. Deutsch zurueck (texte.kette)."""
    from . import texte as T
    return sprache or T.aus_kopf(accept_language) or "de"


@router.get("/texte")
def texte(sprache: str | None = None, accept_language: str | None = Header(default=None),
          a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Die Zustimmungstexte selbst (nicht nur die Fassungen), wortgleich wie im Web, mit dem Namen dieses Knotens.
    `sprache=alle`: alle vorhandenen Sprachen auf einmal. Massgeblich ist der deutsche Text (`massgeblich`); andere
    Sprachen als de/en tragen `uebersetzung: true` und einen Hinweis — die Textfassungen gelten fuer Deutsch/Englisch."""
    from . import konfig, netzprivat
    from . import texte as T
    return T.alle(konfig.instanz(), _spr(sprache, accept_language), netzprivat.knoten(db))


# --------------------------------------------------------------------------------------- Zustimmungsstand (L16)
def _register_stand(db: Session, uid: int, art: str) -> dict | None:
    from .register import letzter
    r = letzter(db, uid, art)
    if r is None:
        return None
    return {"wert": r.wert, "zeit": r.zeit.isoformat() if r.zeit else None, "textfassung": r.textfassung, "weg": r.weg}


def zustimmung_stand(db: Session, u: models.User) -> dict:
    from . import details_netz, fedweit, jugend, netzprivat, relay2
    from .register import FASSUNGEN, neu_ja_sperre
    z1, z2 = relay2.zustimmung(u) is True, details_netz.zustimmung(u)

    def art(name: str, an: bool) -> dict:
        reg = _register_stand(db, u.id, name)
        sperre = neu_ja_sperre(db, u.id, name)
        return {"an": an, "aktuelle_fassung": FASSUNGEN[name], "register": reg,
                # zugestimmt unter einer aelteren Fassung -> dem Fahrer den neuen Text zeigen und neu melden
                "neu_bestaetigen": bool(an and reg and reg["wert"] == "erteilt" and reg["textfassung"] != FASSUNGEN[name]),
                "erneut_ab": sperre.isoformat(timespec="seconds") if sperre else None}

    kn = netzprivat.knoten(db)
    auto = [t for t in fedweit.aktive_eigene_teilnahmen(db, u.id) if fedweit._war_auto(db, u.id, *t)]
    return {
        "stufe": (2 if z2 else 1) if z1 else 0,
        "netzweit": art("netzweit", z1),
        "details_netzweit": art("details_netzweit", bool(z2 and z1)),
        "netz_privat": {"fahrer": netzprivat.fahrer(u), "knoten": kn, "wirksam": netzprivat.wirksam(u, kn),
                        "aktuelle_fassung": FASSUNGEN["netz"],
                        "register": {f: _register_stand(db, u.id, f"netz:{f}") for f in (*netzprivat.FELDER, "fahrtbild")}},
        "altersgruppe": u.age_bracket, "unter_16": jugend.ist_jung(u),
        "events": {"aktiv": len(fedweit.aktive_eigene_teilnahmen(db, u.id)), "automatisch": len(auto),
                   "automatisch_neue": bool(z1 and z2)},
    }


@router.get("/fahrer/{externe_id}/zustimmung")
def zustimmung_lesen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Stand wie in Einstellungen › Federation › Zustimmung: Stufe, je Art Fassung/Zeit/Weg, 1-h-Sperre, Netz-
    Privatsphaere (Fahrer, Knoten, wirksam), Altersangabe, aktive und automatische Event-Teilnahmen."""
    _f, u = _fahrer(db, a, externe_id)
    return zustimmung_stand(db, u)


class StufeIn(BaseModel):
    stufe: int = Field(ge=0, le=2)        # 0 = nicht teilnehmen, 1 = Basisdaten netzweit, 2 = inkl. Track/Laeufe/Events
    zeitpunkt: datetime | None = None
    # gezeigte Fassungen je Art ({"netzweit": "netzweit-7", "details_netzweit": …, "netz": …}); jede genannte muss aktuell sein
    textfassungen: dict[str, str] | None = None
    netz_privat: dict[str, bool] | None = None     # Wahl „Im Netz zeigen" beim Ja (ort, uhrzeit, puls, fahrtbild)


@router.put("/fahrer/{externe_id}/stufe")
def stufe_setzen(externe_id: str, body: StufeIn, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Die Wahl wie im Web in einem Schritt: 0 = nicht teilnehmen (Widerruf mit allen Folgen), 1 = nur Basisdaten (Stufe 2
    zurueck, falls an), 2 = inkl. Track, Laeufen und automatischer Teilnahme an federationsweiten Events. Intern dieselben
    Schritte wie POST /einwilligung (Register, Jugend- und 1-h-Sperre, Netz-Privatsphaere beim ersten Ja)."""
    from . import details_netz, netzprivat, relay2
    from .rest import einwilligung_anwenden, textfassung_pruefen
    f, u = _fahrer(db, a, externe_id)
    for art, fassung in (body.textfassungen or {}).items():
        if art not in ("netzweit", "details_netzweit", "netz"):
            raise HTTPException(400, "textfassungen: netzweit | details_netzweit | netz")
        textfassung_pruefen(art, fassung)
    z1, z2 = relay2.zustimmung(u) is True, details_netz.zustimmung(u)
    np_ = body.netz_privat

    def nur_felder() -> None:             # schon dabei: nur die geaenderten Felder (gesperrte bleiben aus, wie im Web)
        if np_ is not None:
            db.refresh(u)
            netzprivat.fahrer_setzen(db, u, np_, beim_ja=False, weg="rest",
                                     details={"anbieter": a.name,
                                              "zeitpunkt_anbieter": body.zeitpunkt.isoformat() if body.zeitpunkt else None})
    if body.stufe == 0:
        if z1:
            einwilligung_anwenden(db, a, u, "netzweit", False, body.zeitpunkt)
    elif body.stufe == 1:
        if not z1:
            einwilligung_anwenden(db, a, u, "netzweit", True, body.zeitpunkt, np_)
        else:
            if z2:
                einwilligung_anwenden(db, a, u, "details_netzweit", False, body.zeitpunkt)
            nur_felder()
    elif not (z1 and z2):
        einwilligung_anwenden(db, a, u, "details_netzweit", True, body.zeitpunkt, np_)
    else:
        nur_felder()
    db.refresh(u)
    return {**_fahrer_out(db, f, u), "zustimmung": zustimmung_stand(db, u)}


# ------------------------------------------------------------------------------------------ Netz-Privatsphaere (L6)
class NetzPrivatIn(BaseModel):
    ort: bool | None = None
    uhrzeit: bool | None = None
    puls: bool | None = None
    fahrtbild: bool | None = None          # Bild der Fahrtform im Netz (03.12.2026, formbild.py)
    beim_ja: bool = False                  # wie der Zustimmungsdialog: jedes Feld ausdruecklich ins Register
    zeitpunkt: datetime | None = None
    textfassung: str | None = Field(default=None, max_length=80)    # Fassung „netz-…"


def _netz_privat_out(db: Session, u: models.User) -> dict:
    from . import netzprivat
    kn = netzprivat.knoten(db)
    from . import formbild
    return {**netzprivat.fahrer(u), "knoten": kn, "wirksam": netzprivat.wirksam(u, kn), "fahrtbild": formbild.stand(db, u)}


@router.get("/fahrer/{externe_id}/netz-privat")
def netz_privat_lesen(externe_id: str, a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Wahl des Fahrers je Feld + `knoten` (vom Betreiber gesperrte Felder sind fuer ihn nicht aenderbar) + `wirksam`."""
    _f, u = _fahrer(db, a, externe_id)
    return _netz_privat_out(db, u)


@router.put("/fahrer/{externe_id}/netz-privat")
def netz_privat_setzen(externe_id: str, body: NetzPrivatIn, a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> dict:
    """Wie PUT /api/fed/netz-privat im Web (gemeinsame Funktion netzprivat.fahrer_setzen): gesperrte Felder bleiben
    unveraendert; ein gesperrtes Feld ausdruecklich einschalten -> 409 `knoten_gesperrt:<feld>`. Unter 16: 403."""
    from . import netzprivat
    from .rest import textfassung_pruefen
    _f, u = _fahrer(db, a, externe_id)
    textfassung_pruefen("netz", body.textfassung)
    kn = netzprivat.knoten(db)
    werte = {k: v for k, v in (("ort", body.ort), ("uhrzeit", body.uhrzeit), ("puls", body.puls),
                               ("fahrtbild", body.fahrtbild)) if v is not None}
    gesperrt = [k for k, v in werte.items() if v and k in kn and not kn[k]]
    if gesperrt:
        raise HTTPException(409, "knoten_gesperrt:" + ",".join(gesperrt))
    details = {"anbieter": a.name, "zeitpunkt_anbieter": body.zeitpunkt.isoformat() if body.zeitpunkt else None}
    netzprivat.fahrer_setzen(db, u, werte, beim_ja=body.beim_ja, weg="rest", details=details)
    db.refresh(u)
    return _netz_privat_out(db, u)


# ----------------------------------------------------------------------------------------------- Events (L4/L5)
def _status_partner(k: dict, jetzt: datetime) -> str:
    """Status einer Partner-Kachel neu einordnen (die Kachel traegt den Stand beim Gastgeber zur Zeit des Abrufs)."""
    try:
        start = datetime.fromisoformat(str(k.get("start")).replace("Z", "+00:00"))
        ende = datetime.fromisoformat(str(k.get("ende")).replace("Z", "+00:00"))
    except ValueError:
        return k.get("status") or "beendet"
    if jetzt < start:
        return "kommend"
    if jetzt < ende:
        return "laeuft"
    return k.get("status") if k.get("status") in ("auswertung", "beendet") else "auswertung"


_STATUS = {"laufend": ("laeuft",), "kommend": ("kommend",), "beendet": ("auswertung", "beendet"),
           "alle": ("laeuft", "kommend", "auswertung", "beendet")}


@router.get("/events")
def events_liste(response: Response, status: str = "alle", limit: int = Query(50, ge=1, le=200),
                 offset: int = Query(0, ge=0), if_none_match: str | None = Header(None),
                 a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)):
    """Globale Events, wie sie ein Web-Fahrer in der Event-Uebersicht sieht: die dieses Knotens (offizielles Team bzw.
    angenommene Vorschlaege) und die der Partner (ohne die vom Admin ausgeblendeten). `fed_weit` = federationsweit (Teilnahme
    je Fahrer: PUT /fahrer/{id}/events/…); sonst zaehlt ein globales Event nur die Fahrer seines Knotens.
    `status` = laufend | kommend | beendet | alle. Reihenfolge: laufende, kommende (nach Start), beendete (zuletzt
    beendete zuerst)."""
    from .. import teams as T
    from ..api.teams import _event_kurz
    from . import events as fev, konfig
    if status not in _STATUS:
        raise HTTPException(400, "status: laufend | kommend | beendet | alle")
    erlaubt, jetzt, ich = _STATUS[status], T._jetzt(), konfig.instanz()
    E, Tm = models.TeamEvent, models.Team
    q = (db.query(E, Tm).join(Tm, Tm.id == E.team_id)
         .filter(E.geloescht_am.is_(None), Tm.geloescht_am.is_(None), E.global_event.is_(True)))
    if status == "laufend":
        q = q.filter(E.start <= jetzt, E.ende > jetzt)
    elif status == "kommend":
        q = q.filter(E.start > jetzt)
    elif status == "beendet":
        q = q.filter(E.ende <= jetzt)
    out = []
    for e, t in q.order_by(E.ende.desc()).limit(offset + limit + 50).all():
        k = _event_kurz(db, e, t, False, jetzt)
        if k["status"] in erlaubt:
            out.append({**k, "gastgeber": ich, "event_id": e.id, "team_slug": t.slug})
    try:
        for k in fev.kacheln_global(db):
            st = _status_partner(k, jetzt)
            if st in erlaubt:
                out.append({**k, "status": st, "gastgeber": k.get("heimat"), "event_id": int(k.get("id") or 0),
                            "fed_weit": bool(k.get("fed_weit"))})
    except Exception:  # noqa: BLE001 — die Liste darf an Partner-Kacheln nie scheitern
        db.rollback()
    rang = {"laeuft": 0, "kommend": 1, "auswertung": 2, "beendet": 2}
    out.sort(key=lambda k: (rang.get(k["status"], 3),
                            fev._ts(k.get("start")) if k["status"] in ("laeuft", "kommend") else -fev._ts(k.get("ende"))))
    return _mit_etag({"status": status, "events": out[offset:offset + limit], "mehr": len(out) > offset + limit},
                     if_none_match, response)


@router.get("/events/{gastgeber}/{event_id}")
def event_ergebnis(gastgeber: str, event_id: int, response: Response, mix: bool = False, sprint: bool = False,
                   if_none_match: str | None = Header(None), a: FedRestAnbieter = Depends(anbieter),
                   db: Session = Depends(get_db)):
    """Ein globales Event mit Bestenlisten/Ergebnis — eigenes wie auf der Event-Seite (angemeldeter Betrachter, „Uhrzeit
    verbergen" angewandt), fremdes wie /federation/event/<gastgeber>/<id>. ETag wie bei den Bestenlisten."""
    import copy
    from .. import teams as T, zeitverbergen
    from . import events as fev, konfig
    g = gastgeber.lower()
    if not _GASTGEBER.match(g):
        raise HTTPException(400, "gastgeber")
    if g == konfig.instanz():
        e = db.get(models.TeamEvent, event_id)
        t = db.get(models.Team, e.team_id) if e else None
        if e is None or t is None or e.geloescht_am is not None or t.geloescht_am is not None or not T.ist_global(e):
            raise HTTPException(404, "Event unbekannt")
        if T.event_einfrieren(db, e):
            db.commit()
        out = T.event_out(db, t, e, betrachter=None, mix=mix, sprint=sprint)
        if zeitverbergen.nutzer_ids(db):
            out = zeitverbergen.baum_anwenden(db, copy.deepcopy(out), None)
        out = {**out, "gastgeber": g, "team_slug": t.slug}
    else:
        out = fev.detail(db, 0, g, event_id)
        if out is None:
            raise HTTPException(404, "Event unbekannt")
        out = {**out, "gastgeber": g}
    out = json.loads(json.dumps(out, default=str))
    return _mit_etag(out, if_none_match, response, ohne=("stand",))


def _stand_mit_texten(db: Session, u: models.User, g: str, eid: int, sprache: str) -> dict:
    from . import fedweit
    from . import texte as TX
    st = fedweit.stand(db, u, g, eid)
    if st.get("bausteine"):
        st["bausteine"] = TX.mit_texten(st["bausteine"], sprache)
    return st


def _kandidaten(db: Session, uid: int) -> list[tuple[str, int]]:
    """Federationsweite Events, die fuer einen Fahrer gerade zaehlen: laufende/kommende und bis 14 Tage nach dem Ende,
    dazu alle, bei denen er eine Teilnahme-Geschichte hat."""
    from .. import teams as T
    from . import fedweit, konfig
    from .modelle import FedEventEinstellung, FedEventTeilnahme, FedFremdEventPaket
    grenze, ich, out = _jetzt() - timedelta(days=14), konfig.instanz(), []
    for st in db.query(FedEventEinstellung).filter(FedEventEinstellung.fed_weit.is_(True)):
        e = db.get(models.TeamEvent, st.event_id)
        if (e is not None and e.geloescht_am is None and getattr(e, "global_event", False) and T._aware(e.ende) > grenze
                and (e.team_id == T.offizielles_team_id(db) or T.ist_promoted(e))):
            out.append((ich, e.id))
    for p in db.query(FedFremdEventPaket):
        d = fedweit.paket_lesen(json.loads(p.paket_json))
        try:
            ende = datetime.fromisoformat(str((d or {}).get("ende")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if d and (d.get("einstellungen") or {}).get("fed_weit") and ende > grenze:
            out.append((p.gastgeber, int(p.event_id)))
    for g, eid in db.query(FedEventTeilnahme.gastgeber, FedEventTeilnahme.event_id).filter_by(user_id=uid).distinct():
        out.append((g, int(eid)))
    return list(dict.fromkeys(out))


@router.get("/fahrer/{externe_id}/events")
def fahrer_events(externe_id: str, sprache: str | None = None, accept_language: str | None = Header(default=None),
                  a: FedRestAnbieter = Depends(anbieter),
                  db: Session = Depends(get_db)) -> dict:
    """Teilnahme des Fahrers an federationsweiten Events: je Event der Stand wie im Web-Dialog (teilnahme an/ab/null,
    automatisch = gilt fuer ihn die Automatik mit Stufe 2, auto_eingetragen, neu_bestaetigen, endgueltig, reichweite …)
    mit den Teilnahmebedingungen als Bausteinen samt Text."""
    _f, u = _fahrer(db, a, externe_id)
    out = []
    for g, eid in _kandidaten(db, u.id):
        st = _stand_mit_texten(db, u, g, eid, _spr(sprache, accept_language))
        if st.get("fed_weit"):
            out.append(st)
    out.sort(key=lambda s: str(s.get("start") or ""))
    return {"events": out}


@router.get("/fahrer/{externe_id}/events/{gastgeber}/{event_id}")
def fahrer_event(externe_id: str, gastgeber: str, event_id: int, sprache: str | None = None,
                 accept_language: str | None = Header(default=None),
                 a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    _f, u = _fahrer(db, a, externe_id)
    return _stand_mit_texten(db, u, gastgeber.lower(), event_id, _spr(sprache, accept_language))


class TeilnahmeIn(BaseModel):
    an: bool
    hash: str | None = Field(default=None, max_length=100)          # Bedingungs-Hash, den der Fahrer gesehen hat
    textfassung: str | None = Field(default=None, max_length=80)    # „event-bausteine"
    zeitpunkt: datetime | None = None
    netzweit: bool = False                 # der Klick erteilt zugleich „netzweit" (wie im Web, ein Satz daneben)
    textfassung_netzweit: str | None = Field(default=None, max_length=80)


@router.put("/fahrer/{externe_id}/events/{gastgeber}/{event_id}")
def fahrer_event_setzen(externe_id: str, gastgeber: str, event_id: int, body: TeilnahmeIn, sprache: str | None = None,
                        accept_language: str | None = Header(default=None),
                        a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Mitmachen ({"an": true, "hash": …}) bzw. absagen ({"an": false}) bis zum endgueltigen Ergebnis — auch die
    automatische Teilnahme mit Stufe 2 (die Absage haftet: danach traegt die Automatik ihn fuer dieses Event nicht mehr
    ein). Wie im Web: 409 ja_noetig (ohne „netzweit"; mit `netzweit: true` wird es miterteilt), netzweit_noetig,
    bedingungen_geaendert (Hash veraltet -> neu zeigen), fed_event_endgueltig; 403 unter 16. Register Weg `rest`."""
    from . import abgleich, ausgabe, fedweit, konfig
    from .rest import textfassung_pruefen
    _f, u = _fahrer(db, a, externe_id)
    g = gastgeber.lower()
    if body.an and not body.hash:
        raise HTTPException(400, "hash fehlt: die Bedingungen zeigen (GET …/events/{gastgeber}/{id} -> hash) und mitschicken")
    textfassung_pruefen("event", body.textfassung)
    if body.netzweit:
        textfassung_pruefen("netzweit", body.textfassung_netzweit)
    extra = {"anbieter": a.name, "zeitpunkt_anbieter": body.zeitpunkt.isoformat() if body.zeitpunkt else None}
    fedweit.setzen(db, u, g, event_id, body.an, body.hash, mit_netzweit=body.netzweit, weg="rest", extra=extra)
    if g != konfig.instanz() and ausgabe.aktualisieren(db):
        abgleich.anstossen(db)
    db.refresh(u)
    return _stand_mit_texten(db, u, g, event_id, _spr(sprache, accept_language))


# ------------------------------------------------------------------------------------------- Sessions (L1–L3)
class SessionAendernIn(BaseModel):
    """Nur mitgeschickte Felder werden geaendert (wie PATCH /api/sessions/{id}/meta im Web); null = zurueck auf den
    Standard des Fahrers (Foil, Brett, Stab, Mast, Shim, Gewicht), "" leert caption/youtube_url."""
    caption: str | None = None
    foil_id: int | None = None
    board_id: int | None = None
    stab_id: int | None = None
    mast_len_cm: int | None = None
    shim_deg: float | None = None
    ausruestung_ids: list[int] | None = None
    rider_weight_kg: int | None = None
    ort_sichtbarkeit: str | None = None
    youtube_url: str | None = None
    placement: str | None = None
    sport: str | None = None
    data_quality: str | None = None
    quelle: str | None = None          # Herkunft (App/Plattform), Stufe 1 — nennung.py (03.12.2026)
    geraet: str | None = None          # Geraet, Stufe 1 — je hoechstens 40 Zeichen, ohne Links
    gps: bool | None = None            # false = nichts von der Spur ins Netz (auch kein Bild der Fahrtform), null = Vorgabe
    pumps_laut_anbieter: list[dict] | None = None   # [{start_s, ende_s, pumps}] — eure Pump-Zahlen je Runde (fremdpumps.py)


_META = ("caption", "foil_id", "board_id", "stab_id", "mast_len_cm", "shim_deg", "ausruestung_ids", "rider_weight_kg",
         "ort_sichtbarkeit", "youtube_url", "placement")


@router.patch("/sessions/{sid}")
@router.put("/sessions/{sid}")
def session_aendern(sid: int, body: SessionAendernIn, background_tasks: BackgroundTasks,
                    a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> dict:
    """Bildunterschrift (max. 30 Zeichen), Foil (Katalog-ID aus GET /foils), Brett/Stab/Ausruestung (IDs des Fahrers aus
    /fahrer/{id}/bretter|stabs|ausruestung, Typ `rumpf` = Rumpf & Heck), Mast, Shim, Sportart — dieselben Funktionen und
    Regeln wie im Web (api/sessions.set_meta bzw. set_classification). Foil, Bildunterschrift und Sportart reisen in
    Stufe 1 mit, die Ausruestung in den Stufe-2-Details."""
    from ..api import sessions as S
    from ..schemas import SessionMetaIn
    from .rest import FedRestSession, _session_out
    s = _eigene_session(db, a, sid)
    u = db.get(models.User, s.user_id)
    gesetzt = body.model_fields_set
    from . import nennung
    for k in ("quelle", "geraet"):              # erst pruefen, dann irgendetwas aendern
        if k in gesetzt:
            try:
                nennung.pruefen(getattr(body, k), k)
            except ValueError as exc:
                raise HTTPException(422, str(exc))
    fremd = None
    if "pumps_laut_anbieter" in gesetzt:
        from . import fremdpumps
        try:
            fremd = fremdpumps.runden_pruefen(body.pumps_laut_anbieter) if body.pumps_laut_anbieter else []
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    meta = {k: getattr(body, k) for k in _META if k in gesetzt}
    if meta:
        S.set_meta(s.id, SessionMetaIn(**meta), user=u, db=db)
    if "sport" in gesetzt or "data_quality" in gesetzt:
        S.set_classification(s.id, S.ClassifyIn(sport=body.sport, data_quality=body.data_quality), user=u, db=db,
                             background_tasks=background_tasks)
    if fremd is not None:
        from . import fremdpumps
        fremdpumps.setzen(db, s.id, a.name, fremd)
        db.commit()
    nenn = {k: getattr(body, k) for k in ("quelle", "geraet", "gps") if k in gesetzt}
    if nenn:
        nennung.setzen(db, s.id, **nenn)
        db.commit()
    db.expire_all()
    s = db.get(models.Session, sid)
    fid = db.query(FedRestSession.fremd_id).filter_by(anbieter_id=a.id, session_id=s.id).scalar()
    return _session_out(db, s, fid)


@router.api_route("/fahrer/{externe_id}/fahrtbild", methods=["GET", "PUT"])
async def fahrer_fahrtbild(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                           db: Session = Depends(get_db)) -> dict:
    """Bild der Fahrtform im Netz fuer DIESEN Fahrer (einmalig, wie im Profil): {"an": true|false|null} — null = Vorgabe
    des Knotens. Antwort {an (wirksam), eigen, vorgabe}. Je Session geht zusaetzlich gps=false (Upload/PATCH)."""
    from . import formbild
    _f, u = _fahrer(db, a, externe_id)
    if request.method == "PUT":
        body = await request.json()
        an = body.get("an") if isinstance(body, dict) else None
        if an is not None and not isinstance(an, bool):
            raise HTTPException(422, "an: true, false oder null")
        return formbild.fahrer_setzen(db, u, an, weg="rest", details={"anbieter": a.name})
    return formbild.stand(db, u)


@router.get("/foils")
def foils(q: str | None = None, brand: str | None = None, ids: str | None = None,
          a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> list[dict]:
    """Foil-Katalog wie im Web (Suche wortweise, `ids` = Komma-Liste). Die `id` geht als `foil_id` an PATCH /sessions/{id}
    bzw. als Standard in /fahrer/{id}/einstellungen."""
    from ..api.foils import list_foils
    return list_foils(q=q, brand=brand, ids=ids, _user=None, db=db)


# --------------------------------------------------------------------------- Als Fahrer: Einstellungen, Ausruestung
async def _als(request: Request, a: FedRestAnbieter, db: Session, externe_id: str, ziel: str) -> Response:
    _f, u = _fahrer(db, a, externe_id)
    return await _intern(request, u, ziel + _query(request))


@router.api_route("/fahrer/{externe_id}/einstellungen", methods=["GET", "PUT"])
async def einstellungen(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                        db: Session = Depends(get_db)) -> Response:
    """Einstellungen des Fahrers wie im Web (/api/settings): Standard-Foil/-Brett/-Stab/-Mast, Equipment je Sportart,
    Standard-Sportart, Land, „Ort verbergen" (hide_location), „Uhrzeit verbergen" (hide_time), Gewicht, Foiler-Seite …
    PUT schickt nur die zu aendernden Schluessel (wie das Web)."""
    return await _als(request, a, db, externe_id, "/api/settings")


@router.api_route("/fahrer/{externe_id}/avatar", methods=["POST", "DELETE"])
async def avatar(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                 db: Session = Depends(get_db)) -> Response:
    """POST: Profilbild (multipart, Feld `file`) — reist in Stufe 1 als `avatar` mit. DELETE: Profilbild entfernen
    (06.12.2026, wie im Web; Partner-Wunsch und Jan: „profilbilder muss man loeschen koennen"), wiederholbar; im Netz
    faellt `avatar` beim naechsten Takt weg."""
    return await _als(request, a, db, externe_id, "/api/auth/me/avatar")


@router.api_route("/fahrer/{externe_id}/bretter", methods=["GET", "POST"])
async def bretter(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                  db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, "/api/boards")


@router.api_route("/fahrer/{externe_id}/bretter/{bid}", methods=["PUT", "DELETE"])
async def brett(externe_id: str, bid: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, f"/api/boards/{bid}")


@router.api_route("/fahrer/{externe_id}/stabs", methods=["GET", "POST"])
async def stabs(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, "/api/stabs")


@router.delete("/fahrer/{externe_id}/stabs/{stab_id}")
async def stab(externe_id: str, stab_id: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
               db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, f"/api/stabs/{stab_id}")


@router.api_route("/fahrer/{externe_id}/ausruestung", methods=["GET", "POST"])
async def ausruestung(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                      db: Session = Depends(get_db)) -> Response:
    """Weitere Ausruestung (Wing, Kite, Parawing, Segel, Paddel, Rumpf & Heck = `rumpf`, Sonstiges)."""
    return await _als(request, a, db, externe_id, "/api/ausruestung")


@router.api_route("/fahrer/{externe_id}/ausruestung/{aid}", methods=["PUT", "DELETE"])
async def ausruestung_eins(externe_id: str, aid: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                           db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, f"/api/ausruestung/{aid}")


# ------------------------------------------------------------------------- Ansichten eines Web-Fahrers (L10)
@router.get("/fahrer/{externe_id}/feed")
async def feed(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
               db: Session = Depends(get_db)) -> Response:
    """Feed wie im Web (/api/community/sessions-grouped: Tages-Gruppen, mit den Stufe-1-Sessions der Partner;
    Parameter offset, limit, sport, …)."""
    return await _als(request, a, db, externe_id, "/api/community/sessions-grouped")


@router.get("/fahrer/{externe_id}/spots")
async def spots(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                db: Session = Depends(get_db)) -> Response:
    return await _als(request, a, db, externe_id, "/api/community/spots")


@router.get("/fahrer/{externe_id}/spot-karte")
async def spot_karte(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                     db: Session = Depends(get_db)) -> Response:
    """Spot-Karte wie im Web (mit den Spots der Partner)."""
    return await _als(request, a, db, externe_id, "/api/community/spot-map")


@router.get("/fahrer/{externe_id}/performance")
async def performance(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                      db: Session = Depends(get_db)) -> Response:
    """Performance-Board (Tagesplaetze im ganzen Netz) — wie im Web nur mit „netzweit"."""
    return await _als(request, a, db, externe_id, "/api/community/performance")


@router.get("/fahrer/{externe_id}/foiler/{uid}")
async def foiler_lokal(externe_id: str, uid: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    """Foiler-Seite eines Fahrers dieses Knotens, so wie sie dieser Fahrer sieht."""
    return await _als(request, a, db, externe_id, f"/api/community/foiler/{uid}")


@router.get("/fahrer/{externe_id}/netz/foiler/{fid}")
async def foiler_partner(externe_id: str, fid: int, request: Request, a: FedRestAnbieter = Depends(anbieter),
                         db: Session = Depends(get_db)) -> Response:
    """Foiler-Seite eines Partner-Fahrers (fid aus Feed/Bestenlisten): Stufe 1 aus der Kopie, ab Stufe 2 von der Heimat,
    mit `plattform` (Plattform-Kennung seines Knotens)."""
    return await _als(request, a, db, externe_id, f"/api/fed/foiler/{fid}")


@router.get("/fahrer/{externe_id}/netz/sessions/{session_uuid}")
async def session_partner(externe_id: str, session_uuid: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                          db: Session = Depends(get_db)) -> Response:
    """Session eines Partner-Fahrers wie /federation/session/<uuid>: Kennzahlen (Stufe 1), Details (Stufe 2, soweit hier),
    Fahrer; ist sie lokal: nur `lokal_id`."""
    if not _UUID.match(session_uuid):
        raise HTTPException(400, "session_uuid")
    return await _als(request, a, db, externe_id, f"/api/fed/session/{session_uuid}")


@router.get("/fahrer/{externe_id}/netz/spot")
async def spot_partner(externe_id: str, request: Request, a: FedRestAnbieter = Depends(anbieter),
                       db: Session = Depends(get_db)) -> Response:
    """Partner-Spot ohne eigenen Spot in der Naehe (`name`): Lage + Beschreibungen."""
    return await _als(request, a, db, externe_id, "/api/fed/spot")


# --------------------------------------------------------------------------------------- Plattform-Kennung (L11)
def _abs(basis: str, v):
    if isinstance(v, dict):
        v = v.get("pfad")
    if not isinstance(v, str) or not v:
        return None
    return v if v.startswith("http") else basis.rstrip("/") + v


@router.get("/netz/plattformen")
def plattformen(a: FedRestAnbieter = Depends(anbieter), db: Session = Depends(get_db)) -> list[dict]:
    """Plattform-Kennung je Knoten (dieser + alle bekannten, auch nur weitergereichte): Bezeichnung, Link, Logo, Icon und
    das Schaufenster (werbung = hochkant, werbung_breit = quer, werbung_alt) — fuer die Anzeige „ueber <Plattform>" zu
    `heimat` in Bestenlisten/Events. Bilder als absolute URLs DIESES Knotens (lokale, gepruefte Kopien)."""
    from . import konfig, plattform
    from .modelle import FedPartner
    basis = konfig.basis_url()
    out = []
    eig = plattform.eigene(db)
    if eig:
        out.append({"instanz": konfig.instanz(), "eigener": True,
                    **{k: (_abs(basis, eig.get(k)) if k in plattform.KANTEN else eig.get(k)) for k in plattform.FELDER}})
    for p in db.query(FedPartner).filter(FedPartner.aktiv.is_(True)).order_by(FedPartner.instanz):
        d = plattform.anzeige(p)
        if d:
            out.append({"instanz": p.instanz, "eigener": False,
                        **{k: (_abs(basis, d.get(k)) if k in plattform.KANTEN else d.get(k)) for k in plattform.FELDER}})
    return out
