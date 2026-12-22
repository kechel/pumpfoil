"""Endpunkte der Federation.

Instanz zu Instanz (signiert, s. signatur.py):
  GET  /fed/v1/info                  oeffentlich: Name, Schluessel, Vertragsversion (zum Eintragen beim Partner)
  GET  /fed/v1/changes?since=&limit= Aenderungs-Log Stufe 1 ab Cursor
  POST /fed/v1/anstoss               „bei mir gibt es Neues" -> Abgleich mit dem Absender im Hintergrund

Nutzer und Admin:
  GET  /api/fed/heimaten             Partner, ueber die man sich hier anmelden kann (Login-Seite)
  GET  /api/fed/anmelden/start       Anmeldung ueber die Heimat beginnen (s. anmeldung.py)
  GET  /api/fed/anmelden/info        Heimat-Seite: wer fragt an
  POST /api/fed/anmelden/bestaetigen Heimat-Seite: Zustimmung -> signierte Bestaetigung
  GET  /api/fed/anmelden/rueckkehr   Partner-Seite: Bestaetigung pruefen, Gast-Konto, Token
  GET  /api/fed/ich                  bin ich Gast, und wo ist meine Heimat
  GET  /api/fed/bestenliste          globale Bestenliste: eigene + Partner-Sessions
  GET  /api/fed/status               Admin: Instanz, Schluessel, Partner, Zaehler
  POST /api/fed/abgleich             Admin: jetzt abgleichen

Alles antwortet 404, solange FED_INSTANZ nicht gesetzt ist.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Body, Cookie, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from .. import zeitverbergen  # noqa: E402  R2-F3
from .. import models
from ..api import community
from ..api.deps import current_admin, current_user
from ..db import SessionLocal, get_db
from . import durchsatz  # noqa: E402  Mesh-Durchsatz (19.11.2026)
from . import abgleich, anmeldung, aufnahme, ausgabe, ausweich, chat, konfig, konform, signatur, stufe3, stufe4, sync, zwilling
from ..ratelimit import rate_limit
from .modelle import avv_ok, wirksame_stufe  # noqa: E402
from .modelle import (FedAenderung, FedFreigabe, FedFremdNutzer, FedFremdSession, FedNutzerSchluessel, FedPartner,
                      FedSicherungEin, FedSicherungSchluessel, FedUmzug)

VERSION = 1


def _an():
    if not konfig.aktiv():
        raise HTTPException(404, "Not Found")
    from .modelle import schema_nachziehen
    schema_nachziehen()


fed_router = APIRouter(prefix="/fed/v1", tags=["federation"], dependencies=[Depends(_an)])
router = APIRouter(prefix="/api/fed", tags=["federation"], dependencies=[Depends(_an)])


# ------------------------------------------------------------------ Instanz zu Instanz
@fed_router.get("/info")
def info() -> dict:
    return {"instanz": konfig.instanz(), "basis_url": konfig.basis_url(), "schluessel": konfig.oeffentlich_b64(),
            "version": VERSION, "stufen": [1, 2, 3, 4, 5],
            # Protokollversion (signatur.PROTOKOLL): nur Anzeige/Konformitaet — seit 06.12.2026 gibt es keine
            # Rueckfallwege mehr fuer aeltere Versionen (Nonce, Fed-An und Antwort-Signatur immer).
            "protokoll": signatur.PROTOKOLL,
            # Gemeinsame Auswertung (27.11.2026): Profil + Bausteinversionen + Fingerabdruck — Partner vergleichen ihn.
            "auswertung": _auswertung(),
            # Plattform-Kennung (plattform.py, 27.11.2026): nur der Stand; Inhalt signiert ueber /fed/v1/plattform
            "plattform": _plattform_stand(),
            # Betreiber-Manifest (manifest.py, Review C1 02.12.2026): sha256 des signierten Inhalts oder null
            "manifest": _manifest_stand()}


def _manifest_stand() -> str | None:
    from . import manifest
    try:
        with SessionLocal() as db:
            return manifest.stand(db)
    except Exception:  # noqa: BLE001 — /info darf nie am Manifest scheitern
        import logging
        logging.getLogger(__name__).exception("Federation: Manifest-Stand")
        return None


@fed_router.get("/manifest")
def manifest_aus(db: Session = Depends(get_db)) -> Response:
    """Betreiber-Manifest (Review C1/C17): OEFFENTLICH, mit dem Knotenschluessel signiert {inhalt, sig}. Pruefen gegen den
    Schluessel aus der signierten Serverliste bzw. den eingetragenen — nie gegen den im Inhalt genannten allein."""
    from . import manifest
    m = manifest.eigenes(db)
    if m is None:
        raise HTTPException(404, "kein Manifest")
    return Response(content=json.dumps(m, ensure_ascii=False), media_type="application/json")


def _plattform_stand() -> str | None:
    from . import plattform
    try:
        with SessionLocal() as db:
            return plattform.stand(db)
    except Exception:  # noqa: BLE001 — /info darf nie an der Kennung scheitern
        import logging
        logging.getLogger(__name__).exception("Federation: Plattform-Stand")
        return None


@fed_router.get("/plattform")
async def plattform_aus(request: Request, db: Session = Depends(get_db)) -> Response:
    """Plattform-Kennung fuer Partner: Bezeichnung, Link, Pfad + SHA-256 von Logo und Icon. Antwort signiert."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import plattform
    d, b = await run_in_threadpool(plattform.mit_beleg, db)     # Beleg: Partner reichen die Kennung damit weiter
    body = json.dumps({"instanz": konfig.instanz(), "plattform": d, "beleg": b}, ensure_ascii=False).encode()
    durchsatz.zaehlen(p.instanz, "raus", eintraege=1)
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


def _auswertung() -> dict:
    from . import netzprofil
    return netzprofil.stand()


def _partner_gueltig(fp: str | None) -> bool | None:
    """Gilt der gemeldete Stand eines Partners? Mit angekuendigten Fassungen: gegen deren Gueltigkeit; sonst: gleich wie hier."""
    from . import netzprofil
    if not fp:
        return None
    g = netzprofil.gueltige()
    return (fp in g) if g is not None else fp == netzprofil.code_fingerabdruck()


@router.get("/admin/auswertung")
def admin_auswertung(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Gemeinsame Auswertung dieses Knotens: Profil, Fingerabdruck, wie viele eigene Sessions schon damit gerechnet sind,
    aktuelle/naechste Fassung aus der Serverliste (netzprofil.py, 27.11.2026)."""
    from ..analysis import stichtage
    from . import nachrechnen, netzprofil
    return {**netzprofil.stand(db), "fassungen": netzprofil.fassungen(), "nachrechnen": nachrechnen.status(db),
            # Reiter „Auswertung" (02.12.2026, Jan: Historie, Stichtage, Optionen, Erklaerung fuer Betreiber)
            "historie": netzprofil.historie(), "stichtage": stichtage.liste(), "events": _laufende_events_stand(db),
            # je Sportart (Rechenweg, 03.12.2026): Beschreibung, Stand, Bausteine mit Changelog
            "rechenwege_anzeige": netzprofil.rechenwege_anzeige(),
            "auch_laufende": [f.get("fassung") for f in netzprofil.fassungen()
                              if f.get("auch_laufende_events") and netzprofil.fps_der_fassung(f) & netzprofil.auch_laufende_fps()]}


@router.put("/admin/nachrechnen/einstellung")
def admin_nachrechnen_einstellung(body: dict = Body(...), admin: models.User = Depends(current_admin),
                                  db: Session = Depends(get_db)) -> dict:
    """Regler im Fed-Admin (02.12.2026): CPU-/RAM-Grenze fuers automatische Nachrechnen dieses Knotens, sofort wirksam
    (der naechste Takt liest sie). CPU hoechstens FED_NACHRECHNEN_CPU_MAX."""
    from . import nachrechnen
    try:
        cpu, ram = int(body.get("cpu_pct")), int(body.get("ram_pct"))
    except (TypeError, ValueError):
        raise HTTPException(400, "cpu_pct und ram_pct (Prozent) erwartet")
    e = nachrechnen.einstellung_setzen(cpu, ram)
    return {"einstellung": e, "system": {**nachrechnen.system(db), "prozesse": nachrechnen.prozesse()}}


def _laufende_events_stand(db: Session) -> list[dict]:
    """Laufende Events: sie rechnen mit dem Stand zum Beginn — ausser eine geltende Fassung stellt laufende Events
    ausdruecklich mit um (`auch_laufende_events`). Einen Knopf je Event gibt es seit 03.12.2026 nicht mehr."""
    from datetime import datetime, timedelta, timezone
    from . import fedweit
    ich, out, gesehen = konfig.instanz(), [], set()
    try:
        for g, eid, d in fedweit._laufende_pakete(db):
            out.append({"event_id": eid, "gastgeber": g, "titel": d.get("titel"), "start": d.get("start"),
                        "ende": d.get("ende"), "fed_weit": True, "eigen": g == ich})
            if g == ich:
                gesehen.add(eid)
    except Exception:                       # noqa: BLE001
        db.rollback()
    jetzt = datetime.now(timezone.utc)
    E = models.TeamEvent
    for e in db.query(E).filter(E.global_event.is_(True), E.geloescht_am.is_(None), E.eingefroren_am.is_(None),
                                E.start <= jetzt, E.ende >= jetzt - timedelta(days=2)):
        if e.id in gesehen:
            continue
        out.append({"event_id": e.id, "gastgeber": ich, "titel": e.titel, "start": e.start.isoformat(),
                    "ende": e.ende.isoformat(), "fed_weit": False, "eigen": True})
    return out


@fed_router.get("/bestaende")
async def bestaende(request: Request, db: Session = Depends(get_db)) -> Response:
    """R2-F26: Verzeichnis der gueltigen Bestandslisten (eigene + weitergereichte), je Heimat die Erstell-Zeit."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import bestand
    d = await run_in_threadpool(bestand.verzeichnis, db, p.instanz)
    body = json.dumps(d).encode()
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


@fed_router.get("/bestand/{herkunft}")
async def bestand_liste(herkunft: str, request: Request, db: Session = Depends(get_db)) -> Response:
    """R2-F26: die signierte Bestandsliste einer Heimat (unveraendert, so wie sie signiert wurde)."""
    await signatur.pruefe_anfrage(request, db)
    from . import bestand

    def _lesen():
        if herkunft.lower() == konfig.instanz():
            bestand.eigene(db)
        z = db.get(bestand.FedBestand, herkunft.lower())
        return z.beleg_json if z is not None else None
    roh = await run_in_threadpool(_lesen)
    if roh is None:
        raise HTTPException(404, "keine Liste")
    body = roh.encode()
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


@fed_router.get("/pakete")
def pakete_aus() -> dict:
    """Freigegebene Knoten-Pakete (27.11.2026) — OEFFENTLICH, ohne Anmeldung: nur die signierte Paketliste {inhalt, sigs}
    (Datei, SHA-256, Groesse, Commit, Datum, Download). Seit 02.12.2026 signiert ein Arbeitsschluessel aus der
    Wurzel-signierten Serverliste (/fed/v1/serverliste); bis zum Livegang auch die alte Wurzel-Paketliste {inhalt, sig}.
    Pruefen gegen die SELBST hinterlegten Wurzelschluessel, nie gegen mitgelieferte: scripts/federation/paket-pruefen.py."""
    from . import serverliste
    return {"instanz": konfig.instanz(), "pakete": serverliste.pakete()}


@fed_router.get("/fassungen")
def fassungen_aus() -> dict:
    """Fassungen der gemeinsamen Auswertung (02.12.2026) — OEFFENTLICH: das vom Arbeitsschluessel signierte Dokument
    {inhalt, sigs} (art fassungen) oder null. Wer es prueft, braucht die Wurzel-signierte Serverliste (/fed/v1/serverliste)
    fuer die Arbeitsschluessel."""
    from . import serverliste
    return {"instanz": konfig.instanz(), "fassungen": serverliste.dokument_paket("fassungen")}


@fed_router.get("/serverliste")
def serverliste_aus() -> Response:
    """Baustein 7: die hoechste gueltige signierte Serverliste dieses Knotens (oeffentlich; die Signatur entscheidet)."""
    from . import serverliste
    p = serverliste.paket()
    if p is None:
        raise HTTPException(404, "keine Serverliste")
    return Response(content=json.dumps(p), media_type="application/json")


@fed_router.get("/changes")
async def changes(request: Request, since: int = 0, limit: int = 500, ab: str | None = None,
                  db: Session = Depends(get_db)) -> dict:
    p = await signatur.pruefe_anfrage(request, db, loeschungen=True)
    nur_l = bool(getattr(p, "_nur_loeschungen", False))
    # Stichtag (stichtag.py): der Empfaenger nennt seinen Tag fuer uns in der (signierten) Anfrage -> sofort wirksam,
    # ohne auf /fed/v1/netz zu warten. Wirksam bleibt das SPAETERE der beiden Daten.
    from . import stichtag
    sein_ab = stichtag.als_tag(ab)
    if sein_ab is not None and stichtag.als_tag(p.ab_gegen) != sein_ab:
        p.ab_gegen = sein_ab
        stichtag.pruefen(db, p)
        db.commit()
    bed = stichtag.feed_bedingung(p, sein_ab)
    # Quittung: alles bis `since` hat der Partner (Loeschmarken-Nachweis) — R2-F16: hoechstens bis zu dem, was wir ihm
    # wirklich schon ausgeliefert haben (vorher rueckte die Angabe des Partners die Quittung beliebig weit vor)
    q = min(since, p.geliefert_bis or 0)
    if q > (p.abgeholt_bis or 0):
        ausgabe.quittung_merken(db, p, int(p.abgeholt_bis or 0), q)   # Zeitpunkt je Loeschmarke (11.12.2026)
        p.abgeholt_bis = q
        db.commit()
    # Schwere DB-Arbeit NIE im Event-Loop (10.11.2026: sonst stehen alle Anfragen, der Verbindungspool laeuft voll).
    await run_in_threadpool(ausgabe.aktualisieren, db)
    d = await run_in_threadpool(ausgabe.feed, db, since, limit, p.id, nur_l, bed)
    durchsatz.zaehlen(p.instanz, "raus", eintraege=len(d.get("eintraege") or []))
    if int(d.get("bis") or 0) > (p.geliefert_bis or 0):
        p.geliefert_bis = int(d["bis"])
        db.commit()
    d = {**d, "protokoll": signatur.PROTOKOLL, "format": konform.FORMAT_VERSION}   # Konformitaet: Pflichtfelder der Huelle
    if nur_l:                                   # AUFTRAG-5 E3: er erfaehrt trotzdem (signiert), dass er blockiert/entfernt ist
        d["absage"] = signatur.absage("entfernt" if p.nur_relay else "blockiert", p.instanz)
    body = json.dumps(d, default=str, ensure_ascii=False).encode()
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


def _abgleich_im_hintergrund(partner_id: int) -> None:
    db = SessionLocal()
    try:
        p = db.get(FedPartner, partner_id)
        if p and p.aktiv:
            abgleich.partner_abgleichen(db, p)
    finally:
        db.close()


@fed_router.get("/live")
async def live(request: Request, db: Session = Depends(get_db)) -> dict:
    """Wie viele EIGENE Nutzer pumpen gerade (ohne die Partner, sonst zaehlt jeder alles doppelt), dazu die Zahl der
    eigenen Konten fuer den Banner (ohne Gast-/Schatten-Konten anderer Instanzen). Nur Zahlen.
    01.12.2026 (Grundsatz drei Wahlen): beides nur ueber Fahrer mit Einwilligung, nie unter 16 (zahlen.netz_ids) — vorher
    alle eigenen Konten. Der eigene Banner rechnet lokal weiter mit allen (zahlen._lokale_summen)."""
    await signatur.pruefe_anfrage(request, db)
    from ..api.devices import _aktive_nutzer
    from .bestenlisten import eigene_gruene_spots
    from .zahlen import netz_ids

    def _zahlen():
        ids = netz_ids(db)
        return {"anzahl": len(_aktive_nutzer(db) & ids), "foiler": len(ids), "gruen": eigene_gruene_spots(db)}
    return await run_in_threadpool(_zahlen)


@fed_router.get("/relay")
async def relay_aus(request: Request, since: int = 0, limit: int = 500, db: Session = Depends(get_db)) -> Response:
    """Relay-Stufe 2: Stufe-1-Eintraege der Nutzer mit Zustimmung (eigene + weitergereichte), je mit Heimat-Beleg."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import relay2
    d = await run_in_threadpool(relay2.ausgabe, db, since, limit, p.instanz)
    durchsatz.zaehlen(p.instanz, "raus", eintraege=len(d.get("eintraege") or []))
    d = {**d, "protokoll": signatur.PROTOKOLL, "format": konform.FORMAT_VERSION}
    body = json.dumps(d, default=str, ensure_ascii=False).encode()
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


@fed_router.get("/zahlen")
async def zahlen_aus(request: Request, db: Session = Depends(get_db)) -> dict:
    """Relay-Stufe 1: unsere signierten Summen + die gueltigen der anderen Knoten (zahlen.py) — nur Zahlen."""
    await signatur.pruefe_anfrage(request, db)
    from . import zahlen
    return await run_in_threadpool(zahlen.ausgabe, db)


@fed_router.get("/events")
async def events_aus(request: Request, db: Session = Depends(get_db)) -> dict:
    """Globale Events DIESER Instanz (offizielles Team) samt netzweit gerechneten Bestenlisten, fuer die Partner."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import events as fev
    eigene = await run_in_threadpool(_events_aus_rechnen, db)
    # ?ohne=a,b: Gastgeber, die der Anfragende direkt holt; ?nur_eigene=1: er holt Weitergereichtes schon beim Zwilling
    ohne = {x.strip().lower() for x in (request.query_params.get("ohne") or "").split(",") if x.strip()}
    nur_eigene = request.query_params.get("nur_eigene") == "1"
    out = await run_in_threadpool(fev.relay_dazu, db, fev.signieren(fev.nur_fuer(eigene, p.instanz)), p, ohne, nur_eigene)
    return fev.nur_s2_fed_weit(out, p)


def _events_aus_rechnen(db: Session) -> dict:
    from . import events as fev
    return fev.events_aus_rechnen(db)


# Stufe 5 ist seit 01.12.2026 ein Hot Swap (hotswap.py: WAL + Dateien ueber HTTPS an den Ersatz desselben Betreibers):
# kein Spiegel von Auftritt oder Partnerliste, keine Zwilling-Ankuendigung. Die Absage-Routen fuer aeltere Knoten
# (PUT /auftritt, POST /zwilling/partner|ankuendigung -> 404) sind seit 06.12.2026 entfallen (keine Route = 404/405).
def _hotswap():
    from . import hotswap
    return hotswap


# ------------------------------------------------------------------ Stufe 5 Hot Swap (hotswap.py, 01.12.2026)
# Nur fuer den wirksamen Ersatz (gleicher Betreiber, Rollen original <-> ersatz beidseitig eingetragen).
async def _hotswap_ersatz(request: Request, db: Session) -> FedPartner:
    fest = _hotswap().ersatz_aus_env()               # reiner Ersatzserver, kein Partner (22.12.2026)
    if fest is not None and (request.headers.get("fed-instanz") or "").lower() == fest.instanz:
        return await signatur.pruefe_anfrage(request, db, fest=fest)
    p = await signatur.pruefe_anfrage(request, db)
    if _hotswap().wirksam(p) != "original":
        raise HTTPException(403, "kein wirksamer Ersatz dieses Servers")
    return p


@fed_router.get("/hotswap/stand")
async def hotswap_stand(request: Request, db: Session = Depends(get_db)) -> Response:
    p = await _hotswap_ersatz(request, db)
    # Review A11 (01.12.2026): Kennung je Ersatz (neue Grundkopie nach Unterbrechung) und signierte Antwort — der Ersatz
    # merkt sich daran, dass das Original eben noch lief (Uebernahme sonst nur mit Bestaetigung „abgeschaltet")
    body = json.dumps(await run_in_threadpool(_hotswap().stand_original, p.instanz)).encode()
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


@fed_router.get("/hotswap/basis")
async def hotswap_basis(request: Request, ab: int = 0, n: int = 8 * 1024 * 1024, db: Session = Depends(get_db)) -> Response:
    await _hotswap_ersatz(request, db)
    try:
        roh = await run_in_threadpool(_hotswap().basis_stueck, ab, n)
    except FileNotFoundError:
        raise HTTPException(404, "keine Grundkopie")
    return Response(content=roh, media_type="application/octet-stream")


@fed_router.get("/hotswap/wal/{name}")
async def hotswap_wal(name: str, request: Request, db: Session = Depends(get_db)):
    await _hotswap_ersatz(request, db)
    f = _hotswap().wal_pfad(name)
    if f is None:
        raise HTTPException(404, "WAL nicht (mehr) da")
    from fastapi.responses import FileResponse
    return FileResponse(f, media_type="application/octet-stream")


@fed_router.post("/hotswap/quittung")
async def hotswap_quittung(request: Request, db: Session = Depends(get_db)) -> dict:
    p = await _hotswap_ersatz(request, db)
    d = json.loads(await request.body() or b"{}")
    return await run_in_threadpool(_hotswap().quittung, d, p.instanz)     # je Ersatz getrennt (Review A11 a)


@fed_router.post("/hotswap/basis-anfordern")
async def hotswap_basis_anfordern(request: Request, db: Session = Depends(get_db)) -> dict:
    await _hotswap_ersatz(request, db)
    await run_in_threadpool(_hotswap().basis_anfordern)
    return {"ok": True}


@fed_router.get("/hotswap/dateien")
async def hotswap_dateien(request: Request, seit: float = -1, nach: str = "", n: int = 5000, schnell: int = 0,
                          db: Session = Depends(get_db)) -> dict:
    await _hotswap_ersatz(request, db)
    return await run_in_threadpool(_hotswap().dateien, seit, nach, n, bool(schnell))


@fed_router.get("/hotswap/pfade")
async def hotswap_pfade(request: Request, nach: str = "", db: Session = Depends(get_db)) -> dict:
    await _hotswap_ersatz(request, db)
    return await run_in_threadpool(_hotswap().alle_pfade, nach)


@fed_router.get("/hotswap/datei")
async def hotswap_datei(request: Request, pfad: str, db: Session = Depends(get_db)):
    await _hotswap_ersatz(request, db)
    t = _hotswap()._sicher(pfad)
    if t is None or not t[1].is_file():
        raise HTTPException(404, "Datei unbekannt")
    from fastapi.responses import FileResponse
    return FileResponse(t[1], media_type="application/octet-stream")


@fed_router.post("/hotswap/identitaet")
async def hotswap_identitaet(request: Request, db: Session = Depends(get_db)) -> dict:
    await _hotswap_ersatz(request, db)
    d = json.loads(await request.body() or b"{}")
    pub = str(d.get("pub") or "")
    if not pub:
        raise HTTPException(400, "pub fehlt")
    return await run_in_threadpool(_hotswap().identitaet, pub)


@router.get("/hotswap/status")
def hotswap_status(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    h = _hotswap()
    o = h.original_partner(db)
    return {"ersatz_von": o.instanz if o else None, "ersatz": h.status_ersatz() if o else None,
            "original_fuer": [p.instanz for p in h.ersatz_partner(db)],
            "original": h.stand_original() if h.ersatz_partner(db) else None}


@router.post("/hotswap/uebernehmen")
def hotswap_uebernehmen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Ernstfall: dieser Ersatz wird zum Original. `bestaetigung` muss den Instanznamen des Originals wiederholen.
    Review A11 e (01.12.2026): war das Original in den letzten 10 Minuten signiert erreichbar, zusaetzlich
    `original_abgeschaltet: true` (sonst 409 mit `detail` beginnend „noch_erreichbar:")."""
    inst = str(body.get("instanz") or "").lower()
    if not inst or str(body.get("bestaetigung") or "").strip().lower() != inst:
        raise HTTPException(400, "Bestaetigung: Instanzname des Originals eintippen")
    h = _hotswap()
    try:
        return h.uebernehmen(db, inst, original_abgeschaltet=body.get("original_abgeschaltet") is True, admin_id=admin.id)
    except h.NochErreichbar as exc:
        raise HTTPException(409, f"noch_erreichbar: {exc}")
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@router.post("/hotswap/fortsetzen")
def hotswap_fortsetzen(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Review A11 c: beim Original pausierte Rolle (Spool-Obergrenze) wieder aufnehmen — wirkt im naechsten Takt; jeder
    Ersatz holt danach eine neue Grundkopie."""
    h = _hotswap()
    if not h.ersatz_partner(db):
        raise HTTPException(409, "Dieser Server ist fuer niemanden das Original")
    h.fortsetzen()
    from .modelle import partner_log
    for p in h.ersatz_partner(db):
        partner_log(db, p.instanz, admin.id, {"hotswap_fortsetzen": (None, "Rolle nach Pause fortgesetzt")})
    db.commit()
    return {"ok": True, "hinweis": "beim naechsten Abgleich (hoechstens 1 Minute)"}


@fed_router.post("/freund")
async def freund_ein(request: Request, db: Session = Depends(get_db)) -> dict:
    """Freundschafts-Stand zwischen einem Fahrer des Partners und einem Nutzer HIER (freunde_netz.py)."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import freunde_netz
    try:
        d = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(400, "kein JSON")
    return await run_in_threadpool(freunde_netz.empfangen, db, p, d)


@fed_router.post("/freunde-live")
async def freunde_live_ein(request: Request, db: Session = Depends(get_db)) -> dict:
    """Wer von den Fahrern des Partners gerade pumpt (nur fuer bestaetigte Freunde hier, mit Zustimmung + Stufe 2)."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import freunde_netz
    try:
        d = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(400, "kein JSON")
    return await run_in_threadpool(freunde_netz.live_empfangen, db, p, d)


NETZ_TIEFE = 6        # wie weit das Netzbild reicht (wie beim Weiterreichen von Events)


def netz_kanten(direkt) -> list[dict]:
    """Netzbild jenseits der direkten Partner (19.11.2026, Jan: node5 haengt doch an node4 — „auch in dem mesh-diagramm"):
    aus den gemerkten /fed/v1/netz-Antworten unserer Partner (fed_partner.netz_json) die Kanten, die WIR weitergeben:
    jeder Partner mit seinen Partnern (tiefe 1) und den ihm bekannten Kanten (tiefe + 1), hoechstens NETZ_TIEFE.
    Nur Verbindungen, keine Daten; geht nur an signierte Partner wie die Partnerliste selbst."""
    from . import serverliste
    beste: dict[tuple[str, str], int] = {}
    for p in direkt:
        try:
            nz = json.loads(p.netz_json) if p.netz_json else {}
        except ValueError:
            continue
        kandidaten = [(p.instanz, str(q.get("instanz") or "").lower(), 1) for q in nz.get("partner") or []]
        kandidaten += [(str(k.get("a") or "").lower(), str(k.get("b") or "").lower(), int(k.get("tiefe") or 1) + 1)
                       for k in nz.get("kanten") or []]
        for a, b, tiefe in kandidaten:
            if not a or not b or a == b or tiefe > NETZ_TIEFE or serverliste.gesperrt(a) or serverliste.gesperrt(b):
                continue
            k = tuple(sorted((a, b)))
            if tiefe < beste.get(k, 99):
                beste[k] = tiefe
    return [{"a": a, "b": b, "tiefe": t} for (a, b), t in sorted(beste.items())]


@fed_router.get("/netz")
async def netz_aus(request: Request, db: Session = Depends(get_db)) -> Response:
    """Fuer das Mesh-Diagramm des anfragenden Partners: unsere aktiven Partner und welche Stufe WIR ihnen geben.
    Nur signiert (wer mit wem verbunden ist, geht nur an Partner). Antwort signiert: der Partner leitet daraus ab, bis
    zu welcher Stufe wir seine Daten annehmen (abgleich._gegen_holen, Lauf 4)."""
    frager = await signatur.pruefe_anfrage(request, db)

    def _rechnen() -> bytes:          # DB im Threadpool (Lauf 10)
        direkt = db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).all()
        # Stichtag (stichtag.py): nur im Eintrag des Anfragenden — welcher Tag fuer wen gilt, geht andere nichts an.
        return json.dumps({"instanz": konfig.instanz(),
                           "partner": [{"instanz": p.instanz, "stufe": p.stufe_max, "stufe5": bool(p.eigener_betreiber),
                                        **({"ab": p.ausliefern_ab.isoformat() if p.ausliefern_ab else None,
                                            "rolle5": p.rolle5 if p.eigener_betreiber else None,
                                            # Schalter „Interaktionen" fuer den Anfragenden (03.12.2026): seine Chat-Suche
                                            # zeigt unsere Fahrer nur, wenn auch wir Chats mit ihm erlauben
                                            "interaktionen": p.interaktionen is not False}
                                           if p.id == frager.id else {})}
                                       for p in direkt],
                           "kanten": netz_kanten(direkt)}).encode()
    body = await run_in_threadpool(_rechnen)
    return Response(content=body, media_type="application/json", headers=signatur.antwort_signieren(request, body))


@fed_router.get("/heatmap")
async def heatmap_aus(request: Request, herkunft: str | None = None, db: Session = Depends(get_db)) -> Response:
    """Heatmap-Zellen NUR der eigenen Sessions (Stufe 1, heatmap_netz.py) als npz, mit Beleg im Kopf
    `Fed-Heatmap-Beleg`. `herkunft=<instanz>`: eine weitergereichte Datei samt Beleg ihrer Heimat (27.11.2026)."""
    await signatur.pruefe_anfrage(request, db)
    from . import relay2
    from .heatmap_netz import _beleg_lesen, bestand_fuer, eigen_datei
    if herkunft and herkunft.lower() != konfig.instanz():
        if not relay2.relay_an(db):
            raise HTTPException(404, "kein Relay")
        e = (await run_in_threadpool(bestand_fuer, db)).get(herkunft.lower())
        if e is None:
            raise HTTPException(404, "unbekannt")
        f = e[1]
    else:
        f = eigen_datei()
        from .netzprivat import knoten
        if not knoten(db)["ort"]:
            # Knoten-Sperre „Ort" (01.12.2026, Review B3): nie die alte Datei mit Zellen ausliefern, bis zum naechsten
            # taeglichen Rechnen — sofort eine leere, signierte (ersetzt die Kopie bei Partnern und Weiterreichern)
            from .heatmap_netz import eigene_leeren
            await run_in_threadpool(eigene_leeren)
    if not f.is_file():
        raise HTTPException(404, "noch nicht gerechnet")
    b = _beleg_lesen(f)
    return Response(f.read_bytes(), media_type="application/octet-stream",
                    headers={"Fed-Heatmap-Beleg": json.dumps(b)} if b else None)


@fed_router.get("/heatmaps")
async def heatmaps_verzeichnis(request: Request, db: Session = Depends(get_db)) -> dict:
    """Verzeichnis der Heatmaps mit Beleg, die wir ausliefern: {herkunft: stand} (eigene; mit Relay auch die anderer)."""
    await signatur.pruefe_anfrage(request, db)
    from . import relay2
    from .heatmap_netz import bestand_fuer
    best = await run_in_threadpool(bestand_fuer, db)
    if not relay2.relay_an(db):
        best = {k: v for k, v in best.items() if k == konfig.instanz()}
    return {"heatmaps": {k: v[0] for k, v in best.items()}}


@fed_router.get("/foiler/{fahrer}")
async def foiler_aus(fahrer: str, request: Request, betrachter: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Foiler-Seite eines eigenen Fahrers, live fuer den Partner — wenn der Fahrer „Stufe 2 netzweit" hat und die
    Verbindung wirksam Stufe 2 ist, oder fuer einen bestaetigten Freund (`betrachter`); immer nur mit Ja, nie unter 16
    (foiler.heimat_seite; Freigaben je Partner gibt es seit 01.12.2026 nicht mehr)."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import foiler, kennung
    user_id = kennung.fahrer_lokal_id(fahrer)            # Protokoll 9: nur die Fahrer-Kennung, nie die Konto-Nummer
    if user_id is None:
        raise HTTPException(404, "not found")
    return await run_in_threadpool(foiler.heimat_seite, db, p, user_id, betrachter)


@fed_router.post("/spotnotiz/{schluessel}/{aktion}")
async def spotnotiz_ein(schluessel: str, aktion: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Like/Meldung eines Partner-Fahrers an einer Spot-Beschreibung HIER (sozial.notiz_ausfuehren)."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import sozial
    try:
        d = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(400, "kein JSON")
    return await run_in_threadpool(sozial.notiz_ausfuehren, db, p, schluessel, aktion, d)


@fed_router.get("/team-events")
async def team_events_aus(request: Request, db: Session = Depends(get_db)) -> dict:
    """Team-Events der Teams, in denen Nutzer des Anfragenden (hier Gast-Konten) Mitglied sind — nur fuer die."""
    p = await signatur.pruefe_anfrage(request, db)
    from . import events as fev
    return fev.nur_fuer(await run_in_threadpool(fev.team_events_fuer, db, p), p.instanz)


@fed_router.post("/anstoss")
async def anstoss(request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    p = await signatur.pruefe_anfrage(request, db)
    bg.add_task(_abgleich_im_hintergrund, p.id)
    return {"ok": True}


@fed_router.post("/dm")
async def dm_ein(request: Request, db: Session = Depends(get_db)) -> dict:
    p = await signatur.pruefe_anfrage(request, db)
    try:
        d = json.loads(await request.body())
    except ValueError:
        raise HTTPException(400, "kein JSON")
    return await run_in_threadpool(chat.empfangen, db, p, d)


# Stufe 3 Backup: /fed/v1/sicherung/<Konto-Nummer>/… (Ablegen, Liste, Block, Loeschen) seit 06.12.2026 entfallen (Review H1,
# stufe3.py) — Stufe 3 ist seit 01.12.2026 keine Fahrer-Wahl mehr, kein Knoten legt noch Backups ab.


@fed_router.post("/antrag", dependencies=[Depends(rate_limit(10, 3600, "fed-antrag"))])
async def antrag_eingang(request: Request, db: Session = Depends(get_db)) -> dict:
    """Aufnahmeantrag einer anderen Instanz (selbst-signiert, Schluessel im Antrag)."""
    return await aufnahme.eingang(request, db)


@fed_router.post("/antrag-antwort")
async def antrag_antwort(request: Request, db: Session = Depends(get_db)) -> dict:
    return await aufnahme.antwort(request, db)


@fed_router.put("/spiegel/{remote_user}/{block}")
async def spiegel_ablegen(remote_user: str, block: str, request: Request, db: Session = Depends(get_db)) -> dict:
    p = await signatur.pruefe_anfrage(request, db)
    from .modelle import nimmt_an
    if not nimmt_an(p, 4):      # 01.12.2026 (Review A21): auch der Empfaenger verlangt den AVV, nicht nur der Sender
        raise HTTPException(403, "Stufe 4 fuer diese Instanz nicht freigeschaltet (Stufe oder AVV)")
    roh = await request.body()
    return await run_in_threadpool(stufe4.ablegen, db, p, remote_user, block, roh)


@fed_router.delete("/spiegel/{remote_user}/{block}")
async def spiegel_entfernen(remote_user: str, block: str, request: Request, db: Session = Depends(get_db)) -> dict:
    p = await signatur.pruefe_anfrage(request, db)
    return await run_in_threadpool(stufe4.entfernen, db, p, remote_user, block)


@fed_router.post("/ablieferung")
async def ablieferung(request: Request, db: Session = Depends(get_db)) -> dict:
    """Ein Partner liefert Daten einer UNSERER Uhren ab, die bei ihm ausgewichen ist."""
    return await ausweich.annehmen(request, db)


# ------------------------------------------------------------------ Uhren-Ausweichen
from ..api.deps import current_device  # noqa: E402


@router.post("/ausweis")
def ausweis_holen(device: models.DeviceToken = Depends(current_device)) -> dict:
    """Heimat: signierter Ausweis fuer DIESE Uhr, damit Partner sie bei Ausfall der Heimat annehmen."""
    return ausweich.ausweis(device)


AUSWEICH_MAX = 32 * 1024 * 1024    # R2-F9: Body ohne Anmeldung (Ausweis erst danach geprueft) — wie INGEST_MAX_BYTES


@router.post("/ausweich/session")
async def ausweich_start(request: Request, db: Session = Depends(get_db)) -> dict:
    roh = await signatur._body_gedeckelt(request, AUSWEICH_MAX)   # R2-F9: gedeckelt, vor der Ausweis-Pruefung gelesen

    def _tun():
        p, c = ausweich.pruefe_ausweis(db, request)
        return ausweich.start(db, p, c, json.loads(roh))
    return await run_in_threadpool(_tun)


@router.get("/ausweich/session/{session_uuid}/status")
async def ausweich_status(session_uuid: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Wie /api/ingest/session/<uuid>/status (Garmin fragt das vor jedem Versuch): unbekannt -> none, dann schickt die
    Uhr Start + alle noch vorhandenen Teile von vorn; Abschluss schon hier -> complete, die Uhr darf aufraeumen."""
    def _tun():
        p, c = ausweich.pruefe_ausweis(db, request)
        return ausweich.status(db, p, c, session_uuid)
    return await run_in_threadpool(_tun)


@router.post("/ausweich/session/{session_uuid}/chunk")
async def ausweich_chunk(session_uuid: str, request: Request, db: Session = Depends(get_db)) -> dict:
    roh = await signatur._body_gedeckelt(request, AUSWEICH_MAX)

    def _tun():
        p, c = ausweich.pruefe_ausweis(db, request)
        return {"ok": True, "index": ausweich.chunk(db, p, c, session_uuid, json.loads(roh))}
    return await run_in_threadpool(_tun)


@router.post("/ausweich/session/{session_uuid}/chunks")
async def ausweich_chunks(session_uuid: str, request: Request, db: Session = Depends(get_db)) -> dict:
    roh = await signatur._body_gedeckelt(request, AUSWEICH_MAX)

    def _tun():
        p, c = ausweich.pruefe_ausweis(db, request)
        received, failed = [], []
        for ch in (json.loads(roh).get("chunks") or [])[:30]:
            try:
                received.append(ausweich.chunk(db, p, c, session_uuid, ch))
            except HTTPException as e:
                failed.append({"index": ch.get("index"), "kind": ch.get("kind"), "error": str(e.detail)})
        return {"ok": not failed, "received": received, "failed": failed}
    return await run_in_threadpool(_tun)


@router.post("/ausweich/session/{session_uuid}/complete")
async def ausweich_complete(session_uuid: str, request: Request, db: Session = Depends(get_db)) -> dict:
    roh = await signatur._body_gedeckelt(request, AUSWEICH_MAX)

    def _tun():
        p, c = ausweich.pruefe_ausweis(db, request)
        return ausweich.abschluss(db, p, c, session_uuid, json.loads(roh))
    return await run_in_threadpool(_tun)


# ------------------------------------------------------------------ Anmeldung ueber die Heimat
@router.get("/heimaten")
def heimaten(db: Session = Depends(get_db)) -> list[dict]:
    # Nur Partner, ueber die die Gast-Anmeldung hier erlaubt ist (abschaltbar, 20.11.2026) — sonst kein Knopf im Login
    return [{"instanz": p.instanz, "basis_url": p.basis_url}
            for p in db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).order_by(FedPartner.instanz)
            if anmeldung.erlaubt(db, p, "rein")]


@router.get("/anmelden/start")
def anmelden_start(heimat: str, db: Session = Depends(get_db)):
    return anmeldung.start(db, heimat)


@router.get("/anmelden/info")
def anmelden_info(ziel: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return anmeldung.info(db, ziel, user)


@router.post("/anmelden/bestaetigen")
def anmelden_bestaetigen(body: dict = Body(...), user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)) -> dict:
    return anmeldung.bestaetigen(db, str(body.get("ziel") or ""), str(body.get("state") or ""), user)


@router.get("/anmelden/rueckkehr")
def anmelden_rueckkehr(bestaetigung: str, db: Session = Depends(get_db),
                       fed_anmelde_state: str | None = Cookie(None)):
    return anmeldung.rueckkehr(db, bestaetigung, fed_anmelde_state)


# Notfall-Anmeldung ohne Heimat (/api/fed/notfall/start|beweis, notfall.py) seit 06.12.2026 entfallen (Review H1): sie
# brauchte den beim Partner abgelegten Stufe-3-Schluessel (Backup ausgebaut) und fand den Fahrer ueber die alte
# Konto-Nummer (seit Protokoll 9 nicht mehr die Kennung) — ohne Anmeldung gab sie den verpackten Schluessel heraus.


@router.post("/spiegel/login", dependencies=[Depends(rate_limit(10, 900, "fed-spiegel-login"))])
def spiegel_login(body: dict = Body(...), db: Session = Depends(get_db)) -> dict:
    """Stufe 4: mit den eigenen Heimat-Zugangsdaten anmelden, auch wenn die Heimat weg ist."""
    return stufe4.login(db, str(body.get("heimat") or ""), str(body.get("email") or ""), str(body.get("password") or ""))


@router.get("/spiegel/foto/{session_uuid}/{nr}")
def spiegel_foto(session_uuid: str, nr: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    daten, typ = stufe4.foto(db, session_uuid, nr, user)
    return Response(daten, media_type=typ)


@router.post("/umzug/aus-spiegel")
def umzug_aus_spiegel(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return stufe4.uebernehmen(db, user)


@router.get("/events")
def fremde_events(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Globale Events der Partner (Gastgeber rechnet netzweit, hier nur Anzeige), ohne die vom Admin ausgeblendeten."""
    from . import events as fev
    from .modelle import FedFremdEvent
    out = [fev.links_lokal({**d, "gastgeber": g, "gastgeber_url": p.basis_url if p.instanz == g else None,
                            "weitergereicht": bool(via)}, db)
           for g, eid, d, p, via in sorted(fev.globale(db), key=lambda x: -x[1])]
    # 01.12.2026 (Review A17): Bestenlisten-Zeilen tragen die Heimat jedes Fahrers (events._fuer_partner, die Knoten
    # brauchen sie untereinander) — an Nicht-Admins schon hier ohne, nicht erst ueber die Middleware HeimatFilter
    return out if user.is_admin else ohne_heimat(out)


@router.get("/event/{instanz}/{event_id}")
def fremdes_event(instanz: str, event_id: int, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Ein Event eines Partners mit Bestenlisten: globales (nicht ausgeblendet) oder Team-Event (nur Mitglieder)."""
    from . import events as fev
    d = fev.detail(db, user.id, instanz, event_id)
    if d is None:
        raise HTTPException(404, "Not Found")
    return d if user.is_admin else ohne_heimat(d)          # Review A17 (01.12.2026), s. fremde_events


@router.get("/admin/events")
def admin_events(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict]:
    """Admin: alle globalen Events der Partner, mit Kennzeichen „ausgeblendet"."""
    from . import events as fev
    aus = fev.ausgeblendet(db)
    return [{**k, "ausgeblendet": f"{k['heimat']}:{k['id']}" in aus}
            for k in fev.kacheln_global(db, mit_ausgeblendeten=True)]


@router.get("/admin/relay")
def admin_relay(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from . import events as fev
    return {"an": fev.relay_an(db)}


@router.put("/admin/relay")
def admin_relay_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Globale Events der Partner an die anderen Partner weiterreichen (Relay, Vorgabe an)."""
    from . import events as fev
    return {"an": fev.relay_setzen(db, bool(body.get("an")), admin.id)}


@router.get("/admin/sportarten")
def admin_sportarten(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Welche Sportarten dieser Knoten ins Netz gibt (raus) und annimmt (rein); null = alle (20.11.2026)."""
    from . import sportarten
    return {**sportarten.lesen(db), "bekannt": list(sportarten.BEKANNT)}


@router.put("/admin/sportarten")
def admin_sportarten_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                            db: Session = Depends(get_db)) -> dict:
    from . import sportarten
    try:
        r = sportarten.setzen(db, body.get("raus"), body.get("rein"), admin.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {**r, "bekannt": list(sportarten.BEKANNT)}


# ------------------------------------------------------------------ Weiterleitung an die Heimat (Verteiler, 20.11.2026)
@router.get("/weiterleitung")
def weiterleitung_lesen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from . import weiterleitung
    h = anmeldung.gast_heimat(db, user)
    return {"verteiler": weiterleitung.verteiler_an(db), "gast": h is not None, "heimat": (h or {}).get("heimat"),
            "weiterleitung": weiterleitung.zustimmung(user)}


@router.put("/weiterleitung")
def weiterleitung_setzen(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """{an: bool} — nur fuer Gaeste auf einem Verteiler-Knoten: Aufnahmen hier annehmen und an die Heimat weiterleiten."""
    from . import weiterleitung
    if not anmeldung.ist_gast(db, user):
        raise HTTPException(400, "Nur fuer Gaeste anderer Knoten — deine Aufnahmen bleiben ohnehin hier")
    if not weiterleitung.verteiler_an(db):
        raise HTTPException(409, "Dieser Knoten leitet keine Aufnahmen weiter")
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    return weiterleitung.zustimmung_setzen(db, user, body["an"])


@router.get("/admin/gast")
def admin_gast(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Gast-Anmeldung: Vorgabe je Richtung (rein: Fahrer anderer Knoten hier; raus: unsere Fahrer bei Partnern)."""
    return {"rein": anmeldung.vorgabe(db, "rein"), "raus": anmeldung.vorgabe(db, "raus")}


@router.put("/admin/gast")
def admin_gast_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    for r in ("rein", "raus"):
        if isinstance(body.get(r), bool):
            anmeldung.vorgabe_setzen(db, r, body[r], admin.id)
    return admin_gast(admin, db)


@router.get("/admin/weiterleitung")
def admin_weiterleitung(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from . import weiterleitung
    from .modelle import FedFremdNutzer
    n = sum(1 for u in db.query(models.User).join(FedFremdNutzer, FedFremdNutzer.user_id == models.User.id)
            if weiterleitung.zustimmung(u))
    abgelehnt = db.query(weiterleitung.FedWeiterleitungAbgelehnt).count()
    return {"verteiler": weiterleitung.verteiler_an(db), "annehmen": weiterleitung.annehmen_an(db),
            "gaeste_mit_zustimmung": n, "abgelehnt": abgelehnt}


@router.put("/admin/weiterleitung")
def admin_weiterleitung_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                               db: Session = Depends(get_db)) -> dict:
    from . import weiterleitung
    if isinstance(body.get("verteiler"), bool):
        weiterleitung.schalter_setzen(db, weiterleitung.SCHALTER_VERTEILER, body["verteiler"], admin.id)
    if isinstance(body.get("annehmen"), bool):
        weiterleitung.schalter_setzen(db, weiterleitung.SCHALTER_ANNEHMEN, body["annehmen"], admin.id)
    return admin_weiterleitung(admin, db)


@fed_router.post("/weiterleitung")
async def weiterleitung_annehmen(request: Request, db: Session = Depends(get_db)) -> dict:
    """Heimat: Session eines eigenen Fahrers, die ein Verteiler (Uhr/Kontoverknuepfung) angenommen hat."""
    from . import weiterleitung
    p = await signatur.pruefe_anfrage(request, db)
    roh = await request.body()

    def _tun():
        return weiterleitung.annehmen(db, p, json.loads(roh))
    return await run_in_threadpool(_tun)


@router.get("/admin/abgleich")
def admin_abgleich(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Sync-Architektur: Trigger vorhanden? Wie viele Fahrer warten auf den naechsten Takt? (geaendert.py)"""
    from sqlalchemy import text as _text
    from . import geaendert, modelle
    modelle._schema_ok = False
    modelle.schema_nachziehen()                 # legt fehlende Trigger an (z. B. nach Deploy, node5 12.11.2026)
    da = db.execute(_text("select count(*) from pg_trigger where tgname like 'fed_markiere_%'")).scalar() or 0
    voll = db.execute(_text("select count(*) from fed_geaendert where user_id = 0")).scalar() or 0
    return {"trigger": int(da), "trigger_soll": len(geaendert.TRIGGER), "warteschlange": geaendert.anzahl(db),
            "vollabgleich_angefordert": bool(voll)}


@router.post("/admin/abgleich/voll")
def admin_vollabgleich(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Vollabgleich anfordern (Marke 0) — der naechste Takt vergleicht dann einmal alle Fahrer."""
    from sqlalchemy import text as _text
    db.execute(_text("insert into fed_geaendert (user_id, at) values (0, now()) on conflict (user_id) do update set at = excluded.at"))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ Betreiber-Manifest (Review C1/C17, 02.12.2026)
@router.get("/admin/manifest")
def admin_manifest(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Eigenes Manifest (gespeichert + signiert), aktuelle Netzvereinbarung (Text DE/EN, Fassung, Hash), was fehlt, und
    die geprueften Manifeste der Partner (Kontrolle)."""
    from . import manifest
    m, at = manifest.gespeichert(db)
    sig = manifest.eigenes(db)
    inhalt = json.loads(sig["inhalt"]) if sig else None
    partner = []
    for p in db.query(FedPartner).filter_by(nur_relay=False).order_by(FedPartner.instanz):
        d = manifest.von_partner(p)
        h = (json.loads(p.manifest_json) or {}).get("hash") if p.manifest_json else None
        partner.append({"instanz": p.instanz, "aktiv": bool(p.aktiv), "manifest": d, "fehlt": manifest.fehlt(d) if d else ["manifest"],
                        "liste_stimmt": manifest.liste_stimmt(p.instanz, h) if h else None,
                        "geholt": p.manifest_at.isoformat() if p.manifest_at else None})
    return {"gespeichert": m, "geaendert": at.isoformat() if at else None, "signiert": inhalt, "hash": manifest.hash_von(sig),
            "liste_stimmt": manifest.liste_stimmt(konfig.instanz(), manifest.hash_von(sig)) if sig else None,
            "fehlt": manifest.fehlt(inhalt), "eu_ewr": sorted(manifest.EU_EWR), "grundlagen": list(manifest.GRUNDLAGEN),
            "vereinbarung": {"fassung": manifest.VEREINBARUNG_FASSUNG, "sha256": manifest.vereinbarung_sha256(),
                             "de": manifest.vereinbarung_text("de"), "en": manifest.vereinbarung_text("en")},
            "partner": partner}


@router.put("/admin/manifest")
def admin_manifest_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from . import manifest
    try:
        manifest.speichern(db, body.get("wert") or {}, admin.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return admin_manifest(admin, db)


@router.post("/admin/manifest/annehmen")
def admin_manifest_annehmen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Netzvereinbarung annehmen: {fassung, sha256} muessen die gerade gezeigte, aktuelle Fassung sein."""
    from . import manifest
    try:
        manifest.annehmen(db, str(body.get("fassung") or ""), str(body.get("sha256") or ""), admin.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return admin_manifest(admin, db)


@router.get("/admin/serverliste")
def admin_serverliste(admin: models.User = Depends(current_admin)) -> dict:
    """Baustein 7: welche signierte Serverliste hier gilt (nur lesen — ausgestellt wird sie offline vom Wurzelschluessel)."""
    from . import serverliste
    d = serverliste.aktuell()
    return {"wurzel": serverliste.konfiguriert(), "modus": serverliste.modus(), "wurzeln": len(set(serverliste.wurzeln())),
            "schwelle": serverliste.SCHWELLE, "vor_livegang": serverliste.VOR_LIVEGANG,
            "testnetz": serverliste.testnetz(),      # FED_TESTNETZ=1: Wurzeln aus FED_WURZELN (Testnetz-Wurzeln)
            "v": d.get("v") if d else None, "ausgestellt": d.get("ausgestellt") if d else None,
            "server": [s.get("id") for s in (d or {}).get("server") or []],
            # Betreiber-Manifeste laut Liste (Review C1): je Server Land/Rechtsraum und ob ein Manifest referenziert ist
            "eintraege": [{"id": s.get("id"), "manifest": bool(s.get("manifest")), "rechtsraum": s.get("rechtsraum"),
                           "hosting_land": s.get("hosting_land"), "eu": s.get("eu")} for s in (d or {}).get("server") or []],
            "gesperrt": [{"id": g.get("id"), "seit": g.get("seit"), "grund": g.get("grund")} for g in (d or {}).get("gesperrt") or []],
            "ich_gelistet": bool(d) and any(s.get("id") == konfig.instanz() for s in d.get("server") or []),
            # Arbeitsschluessel (02.12.2026): von der Wurzel eingesetzt, signieren Paketliste und Fassungen
            "arbeit": [{"key": e["key"][:12] + "…", "zweck": e.get("zweck"), "gueltig_bis": e.get("gueltig_bis"),
                        "name": e.get("name")} for e in serverliste.arbeitsschluessel()],
            "dokumente": {art: _dok_anzeige(serverliste, art) for art in serverliste.ARTEN}}


def _dok_anzeige(serverliste, art: str) -> dict | None:
    """Admin: geltendes eigenes Dokument (v, ausgestellt, signiert von Arbeitsschluessel/Wurzel) oder None."""
    eigen = serverliste.dokument_paket(art)
    if eigen is None:
        return None
    d = json.loads(eigen["inhalt"])
    return {"v": d.get("v"), "ausgestellt": d.get("ausgestellt"), "von": serverliste.signiert_von(eigen, art)}


@router.get("/admin/relay-netz")
def admin_relay_netz(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Relay-Stufe 1 (Zahlen) und 2 (Daten mit Zustimmung): Schalter dieser Instanz + wie viele eigene Nutzer zugestimmt haben."""
    from . import relay2, zahlen
    ja = nein = offen = 0
    for (sj,) in db.query(models.User.settings_json):
        try:
            v = json.loads(sj or "{}").get("fed_global")
        except ValueError:
            v = None
        ja, nein, offen = ja + (v is True), nein + (v is False), offen + (v is None)
    return {"zahlen": zahlen.relay_an(db), "daten": relay2.relay_an(db), "zustimmung": {"ja": ja, "nein": nein, "offen": offen}}


@router.put("/admin/relay-netz")
def admin_relay_netz_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from . import relay2, zahlen
    if isinstance(body.get("zahlen"), bool):
        zahlen.relay_setzen(db, body["zahlen"], admin.id)
    if isinstance(body.get("daten"), bool):
        relay2.relay_setzen(db, body["daten"], admin.id)
    return admin_relay_netz(admin, db)


@router.get("/empfaenger")
def empfaenger(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Transparenz (Jan 12.11.2026): an WELCHE Instanzen gehen meine Daten, je Weg — fuer die Texte an Zustimmungen."""
    partner = db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).order_by(FedPartner.instanz).all()
    bekannt = sorted({z.instanz for z in db.query(FedPartner).filter_by(aktiv=True, nur_relay=True)}
                     | {p.instanz for p in partner})
    from . import zahlen as _z
    try:
        netz = sorted({json.loads(z.inhalt).get("instanz") for z in db.query(_z.FedNetzZahl)} | set(bekannt))
    except Exception:  # noqa: BLE001
        netz = bekannt
    from .details_netz import partner_s2
    from . import manifest
    andere = [i for i in netz if i and i != konfig.instanz()]
    return {"instanz": konfig.instanz(), "direkt": [p.instanz for p in partner],
            "stufe2": [p.instanz for p in partner if partner_s2(p)],
            "zwillinge": [p.instanz for p in partner if p.eigener_betreiber],
            "netz": andere,
            # Review C17 (02.12.2026): Empfaenger ausserhalb von EU/EWR (aus Manifest bzw. signierter Serverliste) und das
            # eigene Land — Fahrer sehen „Server in <Land>, ausserhalb der EU"
            "drittland": manifest.drittlaender(db, andere + [konfig.instanz()]),
            "ich_land": manifest.land(db, konfig.instanz())}


@router.put("/admin/events/{instanz}/{event_id}")
def admin_event_ausblenden(instanz: str, event_id: int, body: dict = Body(...),
                           admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from . import events as fev
    return {"aus": fev.ausblenden_setzen(db, instanz.lower(), event_id, bool(body.get("aus")), admin.id)}


@router.get("/ich")
def ich(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    h = anmeldung.gast_heimat(db, user)
    return {"instanz": konfig.instanz(), "gast": h is not None, "events_netz": konfig.events_netz_an(), **(h or {})}


# ------------------------------------------------------------------ Relay-Stufe 2: Zustimmung je Nutzer
@router.get("/global")
def global_lesen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Federation-weit in Bestenlisten stehen? None = noch nicht gefragt (Popup beim Login), dazu der lokale Schalter."""
    from . import relay2
    try:
        s = json.loads(user.settings_json or "{}")
    except ValueError:
        s = {}
    from .details_netz import zustimmung as _dn
    return {"fed_global": relay2.zustimmung(user), "global_events_aus": bool(s.get("global_events_aus")),
            "details_netzweit": _dn(user), "gast": anmeldung.ist_gast(db, user),
            # 01.12.2026: fuer Gaeste die von ihrer Heimat bestaetigte Einwilligung (Interaktion.tsx sperrt danach)
            "gast_ja": anmeldung.gast_ja(user),
            "jung": __import__("app.federation.jugend", fromlist=["x"]).ist_jung(user),
            # Livegang (02.12.2026): FED_ABFRAGE — Dialog beim Login + Performance-Sperre nur mit 1 (konfig.abfrage_an);
            # `verbunden`: direkt verbundene Server anderer Betreiber — leer -> Hinweis „noch kein Server verbunden"
            "abfrage": konfig.abfrage_an(),
            # 19.12.2026: FED_PERFORMANCE_TOR — false = Performance-Board ohne Zustimmung (Feld fehlt bei alten Servern = Tor)
            "performance_tor": konfig.performance_tor_an(),
            "verbunden": [p.instanz for p in __import__("app.federation.meine_daten", fromlist=["x"]).verbundene(db)]}


@router.get("/meine-daten")
def meine_daten_lesen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Review C 11 „Wo liegen meine Daten": je verbundenem Server, was von mir dort liegt und wann zuletzt etwas von mir
    an ihn ging (meine_daten.py). Gaeste anderer Instanzen sehen das bei ihrer Heimat."""
    from . import meine_daten
    if anmeldung.ist_gast(db, user):
        return {"gast": True, "partner": [], "weitere": [], "verbunden": []}
    return {"gast": False, **meine_daten.stand(db, user)}


@router.put("/details-netzweit")
def details_netzweit_setzen(body: dict = Body(...), user: models.User = Depends(current_user),
                            db: Session = Depends(get_db)) -> dict:
    """{an: bool} — Stufe 2 netzweit (nur ueber Stufe-2-Verbindungen, ohne Puls). Ja schaltet „netzweit" mit ein."""
    from . import details_netz
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Das stellst du bei deiner Heimat ein")
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    if body["an"]:
        from .jugend import sperre
        sperre(user)
        from .register import neu_ja_pruefen
        from . import relay2 as _r2
        if not details_netz.zustimmung(user):        # erneutes Ja hoechstens 1 h nach dem letzten Widerruf (21.11.2026)
            neu_ja_pruefen(db, user.id, "details_netzweit", *(() if _r2.zustimmung(user) is True else ("netzweit",)))
    erg = details_netz.zustimmung_setzen(db, user, body["an"])
    if ausgabe.aktualisieren(db):
        abgleich.anstossen(db)
    return erg


@router.put("/global")
def global_setzen(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """{fed_global: bool, global_events_aus?: bool} — ja zur Federation schliesst die globalen Events des Knotens ein."""
    from . import relay2
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Das stellst du bei deiner Heimat ein")
    if not isinstance(body.get("fed_global"), bool):
        raise HTTPException(400, "fed_global (true/false) fehlt")
    if body["fed_global"]:
        from .jugend import sperre
        sperre(user)                         # AUFTRAG-5 E5
        if relay2.zustimmung(user) is not True:
            if not konfig.events_netz_an():  # 22.12.2026: keine neuen Einwilligungen ohne Zweck (auch nicht aus den Apps)
                raise HTTPException(409, "The network is paused – no consent needed. Everyone is already on the board.")
            from .register import neu_ja_pruefen
            neu_ja_pruefen(db, user.id, "netzweit")     # erneutes Ja hoechstens 1 h nach dem letzten Widerruf (21.11.2026)
    if body["fed_global"] is False and isinstance(body.get("global_events_aus"), bool):
        s = json.loads(user.settings_json or "{}")
        s["global_events_aus"] = body["global_events_aus"]
        user.settings_json = json.dumps(s)
    erg = relay2.zustimmung_setzen(db, user, body["fed_global"])
    if ausgabe.aktualisieren(db):          # Belege mit dem neuen Stand sofort ins Log (Rueckzug wirkt netzweit)
        abgleich.anstossen(db)
    return erg


# ------------------------------------------------------------------ Freigaben je Ziel (seit 01.12.2026 nur Widerruf)
# 01.12.2026 (Jan, drei Wahlen): Text auf den Stand gebracht — es gibt keine Wahl je Server mehr, nur das Zuruecknehmen
# alter Freigaben; die Wahl ist netzweit (nicht teilnehmen / Stufe 1 / Stufe 2), Stufe 5 ist der Hot Swap des Betreibers.
FREIGABE_NUR_STUFE_1 = ("Freigaben je Server gibt es nicht mehr — hier laesst sich nur eine alte Freigabe zuruecknehmen "
                        "(Stufe 1). Gewaehlt wird netzweit: nicht teilnehmen, Stufe 1 oder Stufe 2 (Einstellungen › "
                        "Federation › Zustimmung). Backup (Stufe 3) und Spiegel (Stufe 4) sind keine Fahrer-Wahl, das "
                        "regeln die Betreiber (Auftragsverarbeitung); Stufe 5 ist der Hot Swap desselben Betreibers.")
STUFE3_STILLGELEGT = ("Backup (Stufe 3) ist seit 01.12.2026 keine Fahrer-Wahl mehr — Auftragsverarbeitung zwischen Betreibern "
                      "bzw. innerhalb desselben Betreibers (Stufe 5).")
@router.get("/freigaben")
def freigaben(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Welche Stufe gebe ich welchem Partner? Ohne Eintrag gilt 1 (Grundaustausch)."""
    gast = anmeldung.gast_heimat(db, user)
    eigen = {f.partner_id: f.stufe for f in db.query(FedFreigabe).filter_by(user_id=user.id)}
    puls = {f.partner_id for f in db.query(FedFreigabe).filter_by(user_id=user.id, puls=True)}
    _k = db.get(FedNutzerSchluessel, user.id)
    return {"instanz": konfig.instanz(), "gast": gast, "schluessel": _k is not None, "notfall": bool(_k and _k.notfall_hash),
            "partner": [] if gast else [{"instanz": p.instanz, "basis_url": p.basis_url, "stufe": eigen.get(p.id, 1),
                                          "puls": p.id in puls,
                                          # wirksam = was unser Betreiber erlaubt UND der Partner annimmt (Lauf 4)
                                          "stufe_max": wirksame_stufe(p), "stufe_betreiber": p.stufe_max,
                                          "stufe_partner": p.stufe_gegen, "stufe5": bool(p.eigener_betreiber),
                                          # Stufe 5 neu: die Freigabe gilt auch fuer angekuendigte Zwillinge (zwilling.py)
                                          "zwillinge": [q.instanz for q in db.query(FedPartner).filter_by(vertritt_id=p.id, aktiv=True)]}
                                         for p in db.query(FedPartner).filter_by(aktiv=True, vertritt_id=None, nur_relay=False).order_by(FedPartner.instanz)]}


@router.put("/freigaben")
def freigabe_setzen(body: dict = Body(...), user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Freigaben stellt man bei seiner Heimat ein")
    p = db.query(FedPartner).filter_by(instanz=str(body.get("instanz") or "").lower(), aktiv=True).filter(
        FedPartner.nur_relay.isnot(True)).first()   # R2-F24: keine Freigabe an eine Relay-Herkunft
    if not p:
        raise HTTPException(404, "Partner unbekannt")
    if p.vertritt_id:
        p = db.get(FedPartner, p.vertritt_id) or p     # Zwilling: die Freigabe gilt fuer das Original (und ihn mit)
    if "puls" in body and "stufe" not in body:
        # 01.12.2026 (Review A9): Puls je Partner gibt es nicht mehr — er ist ein Feld der Netz-Privatsphaere (netzprivat.py)
        # und geht mit den Details ueberall hin, wohin sie gehen. Ein Ja wird ignoriert; ein Nein raeumt einen alten Haken
        # weg (der Widerruf muss immer gehen).
        f = db.query(FedFreigabe).filter_by(user_id=user.id, partner_id=p.id).first()
        if f is not None and f.puls and not bool(body["puls"]):
            f.puls = False
            from .register import eintragen
            eintragen(db, user.id, f"puls:{p.instanz}", "widerrufen")
            db.commit()
        return {"instanz": p.instanz, "stufe": f.stufe if f else 1, "puls": bool(f and f.puls),
                "hinweis": "Puls je Partner wird ignoriert (seit 01.12.2026 in der Netz-Privatsphaere)"}
    try:
        stufe = int(body.get("stufe"))
    except (TypeError, ValueError):
        raise HTTPException(400, "stufe fehlt")
    if stufe != 1:
        # 01.12.2026 (Review A9 + Jan): je Partner gibt es nur noch den Widerruf (Stufe 1). Stufe 2 gilt nur netzweit
        # (Jan: „nicht je partner einstellen … einfach 'federation weit' oder eben nicht"); Stufe 3 (Backup) und 4 (Spiegel)
        # sind keine Fahrer-Wahl mehr („das ist Auftragsverarbeitung und geht getrennt oder nur innerhalb desselben
        # Betreibers"). Stufe 5 legt der Betreiber fest.
        raise HTTPException(400, FREIGABE_NUR_STUFE_1)
    f = db.query(FedFreigabe).filter_by(user_id=user.id, partner_id=p.id).first()
    if f is None:
        f = FedFreigabe(user_id=user.id, partner_id=p.id)
        db.add(f)
    alt_stufe = f.stufe
    f.stufe = stufe
    if stufe < 2 and f.puls:                      # ohne Stufe 2 kein Puls (Haken faellt mit weg)
        f.puls = False
        from .register import eintragen as _ein
        _ein(db, user.id, f"puls:{p.instanz}", "widerrufen")
    if alt_stufe != stufe:
        from .register import eintragen               # AUFTRAG-4: Nachweis (Stufe 1 = nur Grundaustausch = Widerruf von 2–4)
        eintragen(db, user.id, f"stufe:{p.instanz}", "erteilt" if stufe >= 2 else "widerrufen",
                  {"stufe": stufe} if stufe >= 2 else None)
    db.commit()
    if ausgabe.aktualisieren(db):
        abgleich.anstossen(db)
    return {"instanz": p.instanz, "stufe": stufe}


@router.put("/sicherung/schluessel")
def schluessel_setzen(user: models.User = Depends(current_user)) -> dict:
    """Stufe 3 (Schluessel fuer das verschluesselte Backup) — seit 01.12.2026 stillgelegt (Jan: Stufe 3/4 sind
    Auftragsverarbeitung, keine Fahrer-Wahl). 410 statt still zu scheitern; vorhandene Schluessel raeumt die
    Start-Umstellung weg (register.freigaben_je_partner_umstellen)."""
    raise HTTPException(410, STUFE3_STILLGELEGT)


@router.put("/sicherung/notfall")
def notfall_kennung_setzen(user: models.User = Depends(current_user)) -> dict:
    """Notfall-Kennung fuer den Stufe-3-Schluessel — seit 01.12.2026 stillgelegt (s. schluessel_setzen)."""
    raise HTTPException(410, STUFE3_STILLGELEGT)


def _umzug_quelle(db: Session, user: models.User) -> tuple[int, str]:
    n = db.query(FedFremdNutzer).filter_by(user_id=user.id).first()
    if n:
        return n.partner_id, n.remote_id
    u = db.query(FedUmzug).filter_by(user_id=user.id).order_by(FedUmzug.id.desc()).first()
    if u:
        return u.partner_id, u.remote_id
    raise HTTPException(404, "Kein Gast-Konto und kein Umzug")


@router.get("/umzug")
def umzug_info(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    pid, remote = _umzug_quelle(db, user)
    k = db.query(FedSicherungSchluessel).filter_by(partner_id=pid, remote_user=remote).first()
    p = db.get(FedPartner, pid)
    from .modelle import FedSpiegelEin, FedSpiegelKonto
    return {"heimat": p.instanz if p else None, "gast": anmeldung.ist_gast(db, user),
            "spiegel": {"bloecke": db.query(FedSpiegelEin).filter_by(partner_id=pid, remote_user=remote).count(),
                        "konto": db.query(FedSpiegelKonto).filter_by(partner_id=pid, remote_user=remote).first() is not None},
            "schluessel": {"oeffentlich": k.oeffentlich, "privat_verpackt": json.loads(k.privat_verpackt)} if k else None,
            "bloecke": [{"block": e.block, "groesse": e.groesse, "at": e.at}
                        for e in db.query(FedSicherungEin).filter_by(partner_id=pid, remote_user=remote).order_by(FedSicherungEin.block)]}


@router.get("/umzug/block/{block}")
def umzug_block(block: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    pid, remote = _umzug_quelle(db, user)
    return Response(stufe3.block_lesen(db, pid, remote, block), media_type="application/octet-stream")


@router.post("/umzug/konto")
def umzug_konto(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Aus dem Gast-Konto ein eigenes Konto dieser Instanz machen (Mail + Passwort). Danach ist das hier die Heimat."""
    from ..security import hash_password
    n = db.query(FedFremdNutzer).filter_by(user_id=user.id).first()
    if not n:
        raise HTTPException(400, "Kein Gast-Konto")
    mail = str(body.get("email") or "").strip().lower()
    pw = str(body.get("password") or "")
    if "@" not in mail or len(pw) < 8:
        raise HTTPException(400, "E-Mail und Passwort (mind. 8 Zeichen)")
    if db.query(models.User.id).filter(models.User.email == mail, models.User.id != user.id).first():
        raise HTTPException(409, "E-Mail schon vergeben")
    user.email, user.password_hash = mail, hash_password(pw)
    db.add(FedUmzug(user_id=user.id, partner_id=n.partner_id, remote_id=n.remote_id))
    n.user_id = None          # kein Gast mehr; der Schatten-Eintrag bleibt fuer die Bestenlisten
    db.commit()
    return {"ok": True}


@router.post("/umzug/import")
def umzug_import(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if anmeldung.ist_gast(db, user) or not db.query(FedUmzug.id).filter_by(user_id=user.id).first():
        raise HTTPException(403, "Erst das eigene Konto anlegen (Umzug)")
    return stufe3.importieren(db, user, body)


# Wiederherstellen aus einem Stufe-3-Backup (/api/fed/wiederherstellen*) seit 06.12.2026 entfallen (Review H1: fragte
# Partner mit der rohen Konto-Nummer nach Bloecken; Backups gibt es nicht mehr).


def _heimat_nur_admin(user: models.User, p: FedPartner) -> dict:
    """Heimat des Fahrers nur fuer Admins (Jan 11.11.2026, „nur node-admins sollen da einblick haben"). 01.12.2026
    (Review A17 / S1-L9): bisher stand sie in der Antwort und nur die Middleware HeimatFilter nahm sie fuer Nicht-Admins
    wieder heraus (GET, JSON). Jetzt schon am Endpunkt — unabhaengig von Middleware-Reihenfolge, Methode und Antwortform.
    Die Weboberflaeche braucht sie nicht (Nachricht ueber /api/fed/dm-ziel mit session_uuid)."""
    return {"heimat": p.instanz, "heimat_url": p.basis_url} if user.is_admin else {}


@router.get("/session/{session_uuid}")
def fremde_session(session_uuid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Session einer Partner-Instanz: Stufe-1-Kennzahlen, ab Stufe 2 auch Laeufe und Spur. Ist die Session hier lokal
    (Link aus einer Bestenliste des Gastgebers), sagt die Antwort nur die lokale ID — die Seite leitet um."""
    from . import kennung                       # Protokoll 6: Links aus Partner-Bestenlisten tragen unsere Netz-Kennung
    lid = kennung.lokal_id(session_uuid)
    lokal = (lid,) if lid is not None and db.get(models.Session, lid) is not None else \
        db.query(models.Session.id).filter_by(session_uuid=session_uuid).first()
    if lokal:
        return {"lokal_id": lokal[0]}
    row = (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
           .filter(FedFremdSession.session_uuid == session_uuid, FedPartner.aktiv.is_(True)).first())
    if not row or not row[0].details_json:
        # Event-Daten (event_daten.py, 20.11.2026): eine Session aus einem federationsweiten Event hier — Link aus der
        # Event-Bestenliste auf den gewerteten Lauf. Der Fahrer hat mit dem Mitmachen eingewilligt (Baustein „daten").
        from . import event_daten
        ev = event_daten.session_fuer_anzeige(db, session_uuid)
        if ev is not None:
            klar, p, n = ev
            k = dict(klar.get("block") or {})
            k.pop("beleg", None)
            if not user.is_admin:
                k.pop("url", None)
            return {"session_uuid": session_uuid, **_heimat_nur_admin(user, p), "stufe": 2,
                    "kennzahlen": k, "fotos": 0, "event": True,
                    "details": _details_anzeigen(db, json.dumps(klar.get("details") or {})),
                    "fahrer": {"name": n.display_name if n else None, "land": n.land if n else None,
                               "remote_id": klar.get("nutzer"), "fid": None, "avatar": n.avatar_url if n else None,
                               "profil": None}}
    if not row:
        raise HTTPException(404, "Session unbekannt")
    f, p = row
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=f.remote_user_id).first()
    kennzahlen = json.loads(f.daten_json)
    if not user.is_admin:
        kennzahlen.pop("url", None)                   # Link auf die Heimat des Fahrers nur fuer Admins
    if isinstance(kennzahlen.get("ersatzbild"), str):   # Ersatzzeichnung in Stufe 1 (03.12.2026): lokale Kopie wie Fotos
        from . import medien
        kennzahlen["ersatzbild"] = medien.lokal(db, kennzahlen["ersatzbild"])
    from .plattform import anzeige as _plattform
    return {"session_uuid": f.session_uuid, **_heimat_nur_admin(user, p), "stufe": f.stufe,
            # Plattform-Kennung der Heimat (Betreiber hat sie fuer seine Fahrer freigegeben, plattform.py) — 03.12.2026
            "plattform": _plattform(p),
            "kennzahlen": kennzahlen,
            "fotos": (stufe4.fotos_anzahl(db, p.id, f.remote_user_id, f.session_uuid)
                      if stufe4.darf_spiegel_sehen(db, user, p.id, f.remote_user_id) else 0),
            "details": _details_anzeigen(db, f.details_json),
            "fahrer": {"name": n.display_name if n else None, "land": n.land if n else None,
                       "remote_id": f.remote_user_id, "fid": n.id if n else None,
                       "avatar": n.avatar_url if n else None,
                       "profil": (f"{p.basis_url.rstrip('/')}/foiler/{f.remote_user_id}"
                                  if user.is_admin and str(f.remote_user_id).isdigit() else None)}}


@router.get("/session-ansicht/{session_uuid}")
def fremde_session_ansicht(session_uuid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Partner-Session in der Form der lokalen Detailseite (SessionSummary), 02.12.2026 — /federation/session/<uuid>
    rendert SessionDetail selbst (session_ansicht.py). Gleiche Pruefungen wie /session/<uuid>, weil es sie aufruft."""
    from . import session_ansicht
    return session_ansicht.bauen(fremde_session(session_uuid, user, db))


@router.get("/vergleich/{session_uuid}")
def fremde_session_vergleich(session_uuid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Baustein (5b), 12.11.2026: eine Partner-Session in der Form, die /vergleich erwartet (SessionSummary-aehnlich) —
    aus den Stufe-2-Details: Laeufe -> segments (i_start/i_end zeigen in die aneinandergehaengten Lauf-Spuren), keine
    Rohdaten, kein Puls, keine Lage. Ohne Stufe 2 (nur Kennzahlen) 404: ein Vergleich ohne Laeufe sagt nichts."""
    row = (db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
           .filter(FedFremdSession.session_uuid == session_uuid, FedPartner.aktiv.is_(True)).first())
    if not row or not row[0].details_json:
        raise HTTPException(404, "Keine Lauf-Details (Stufe 2) fuer diese Session")
    f, p = row
    d, k = json.loads(f.details_json), json.loads(f.daten_json)
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=f.remote_user_id).first()
    spuren = d.get("lauf_spuren") or []
    koords: list = []
    segs = []
    for i, l in enumerate(d.get("laeufe") or []):
        pts = spuren[i] if i < len(spuren) and not d.get("ort_verborgen") else []
        i0 = len(koords)
        koords.extend(pts)
        segs.append({"i_start": i0, "i_end": max(i0, len(koords) - 1), "duration_s": l.get("dauer_s"),
                     "distance_m": l.get("strecke_m"), "max_speed_mps": l.get("max_mps"), "avg_speed_mps": l.get("avg_mps"),
                     "pumps": l.get("pumps"), "t_start_session_ms": int((l.get("start_s") or 0) * 1000),
                     # geglaettete Hoechst-/Mindestwerte, Gleitphase, Pump-Takt der Heimat (seit 02.12.2026 in Stufe 2)
                     **{x: l[x] for x in ("max_1s", "max_3s", "max_5s", "min_1s", "min_3s", "min_5s", "longest_glide_s",
                                          "avg_pump_hz") if isinstance(l.get(x), (int, float))}})
    foil = k.get("foil") or {}
    return {"id": 0, "fed_uuid": f.session_uuid, "fed_heimat": p.instanz,
            "owner_name": (n.display_name if n else None) or "?", "started_at": k.get("start"), "sport": k.get("sport"),
            "device_model": k.get("geraet") or d.get("geraet"), "place_name": k.get("ort"),
            "foil": " ".join(str(x) for x in (foil.get("marke"), foil.get("modell"), foil.get("groesse")) if x) or None,
            "analysis": {"segments": segs, "num_runs": k.get("num_runs"), "foiling_distance_m": k.get("foiling_distance_m"),
                         "foiling_time_s": k.get("foiling_time_s"), "max_speed_mps": k.get("max_speed_mps"),
                         "pump_count": k.get("pump_count"),
                         "metrics": {"avg_speed_mps": (k["foiling_distance_m"] / k["foiling_time_s"])
                                     if k.get("foiling_distance_m") and k.get("foiling_time_s") else None,
                                     "avg_pump_hz": d.get("kadenz_hz")},
                         "track_geojson": {"type": "Feature", "properties": {},
                                           "geometry": {"type": "LineString", "coordinates": koords}} if koords else None}}


def _details_anzeigen(db: Session, dj: str | None) -> dict | None:
    """Stufe-2-Details fuer die Anzeige: Foto-Adressen der Heimat -> lokale Kopien (medien.py, holt beim ersten Mal)."""
    if not dj:
        return None
    from . import medien
    d = json.loads(dj)
    d.pop("kurven", None)          # bis 20.11.2026 geliefert, die Partner-Karte zeigt dasselbe (stufe2._lauf_tempo)
    d["fotos"] = [x for x in (medien.lokal(db, u) for u in (d.get("fotos") or [])[:20] if isinstance(u, str)) if x]
    if isinstance(d.get("ersatzbild"), str):    # Ersatzzeichnung der Heimat (03.12.2026), lokale Kopie wie Fotos
        d["ersatzbild"] = medien.lokal(db, d["ersatzbild"])
    return d


@router.get("/ersatzbild")
def ersatzbild_anzeigen(session_id: int | None = None, fed_uuid: str | None = None, user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    """Session-Seite: Ersatzzeichnung einer eigenen (session_id) oder Partner-Session (fed_uuid) -> {url, gps} oder leer.
    Die Seite zeigt sie zuerst und laesst auf die Karte umschalten, solange es GPS gibt (ersatzbild.py)."""
    from . import ersatzbild, medien
    if session_id:
        from ..api.sessions import _readable
        _readable(db, session_id, user)              # gemeldete/gesperrte wie ueberall (Security-Review 22.12.2026)
        e = ersatzbild.je_session(db, [session_id]).get(session_id)
        return {"url": e["url"], "gps": e["gps"]} if e else {}
    if fed_uuid:
        f = db.query(FedFremdSession).filter_by(session_uuid=fed_uuid).first()
        try:
            d = json.loads(f.details_json) if f is not None and f.details_json else {}
            k = json.loads(f.daten_json) if f is not None and f.daten_json else {}
        except ValueError:
            d, k = {}, {}
        # seit 03.12.2026 in Stufe 1 (k), aeltere Heimat nur in den Details (d); Karte gibt es nur mit Stufe-2-Spur
        url = k.get("ersatzbild") if isinstance(k.get("ersatzbild"), str) else d.get("ersatzbild")
        out: dict = {}
        if isinstance(url, str):
            out = {"url": medien.lokal(db, url), "gps": bool(d) and not d.get("ohne_gps")}
        # Bild der Fahrtform in Ebenen (Stufe 1, formbild.py, 03.12.2026) — lokale Kopien wie Fotos
        from .formbild import EBENEN
        b = k.get("bilder") if isinstance(k.get("bilder"), dict) else {}
        bilder = {e: medien.lokal(db, b[e]) for e in EBENEN if isinstance(b.get(e), str)}
        bilder = {e: u for e, u in bilder.items() if u}
        if bilder:
            out["bilder"] = bilder
            out.setdefault("gps", bool(d) and not d.get("ohne_gps"))
        return out
    return {}


@router.get("/nennung")
def nennung_anzeigen(session_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Session-Seite (eigene Session dieses Knotens): Herkunft + Geraet, wie eine Plattform sie per REST gesetzt hat
    (nennung.py, Stufe 1). Partner-Sessions bringen beides in /session-ansicht schon mit."""
    from . import nennung
    s = db.get(models.Session, session_id)
    if s is None or s.deleted:
        return {}
    from ..api.sessions import _readable
    _readable(db, session_id, user)
    from . import fremdpumps
    out = dict(nennung.je_session(db, [session_id]).get(session_id) or {})
    if (fp := fremdpumps.je_session(db, [session_id]).get(session_id)):
        out["pumps"] = {"summe": fp["summe"], "quelle": fp["quelle"]}   # Pumps laut Plattform (03.12.2026)
    return out


@router.get("/admin/netz")
def admin_netz(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Mesh: Knoten + Kanten aus eigener Sicht und den Antworten der Partner (/fed/v1/netz)."""
    d = _netz(db)
    _NETZ_ANSICHT.update(t=time.time(), wert=d)
    # Durchsatz je direkter Verbindung und Richtung (durchsatz.py): {partner: {fenster: {raus|rein: {...} je Minute}}}
    durchsatz.schreiben(db)
    return {**d, "durchsatz": durchsatz.uebersicht(db), "fenster": list(durchsatz.FENSTER_MIN)}


_NETZ_ANSICHT: dict = {"t": 0.0, "wert": None}


@router.get("/netz-ansicht")
def netz_ansicht(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Mesh fuer jeden Fahrer (Einstellungen › Federation, Jan 01.12.2026: „diese anzeige … fuer jeden user … als erstes
    anzeigen"): wohin die Daten dieses Servers gehen. Ohne Fehlertexte und Durchsatz; hoechstens alle 5 min neu gefragt
    (fragt sonst jeden Partner live)."""
    if _NETZ_ANSICHT["wert"] is None or time.time() - _NETZ_ANSICHT["t"] > 300:
        _NETZ_ANSICHT.update(t=time.time(), wert=_netz(db))
    d = _NETZ_ANSICHT["wert"]
    return {"ich": d["ich"], "knoten": [{k: v for k, v in x.items() if k != "fehler"} for x in d["knoten"]],
            "kanten": d["kanten"], "drittland": d.get("drittland") or []}


def _netz(db: Session) -> dict:
    ich = konfig.instanz()
    knoten = {ich: {"instanz": ich, "ich": True, "status": "ok"}}
    kanten: dict[tuple[str, str], dict] = {}
    for p in db.query(FedPartner):
        if p.nur_relay:
            # Nur weitergereicht (kein direkter Abruf): Knoten zeigen, aber KEINE eigene Kante — seine Verbindungen kommen
            # aus den Antworten der echten Partner (Lauf 9, 19.11.2026: node1 zeigte node4/node5 als direkte Stufe-1-Kanten).
            knoten.setdefault(p.instanz, {"instanz": p.instanz, "ich": False, "status": "relay"})
            continue
        knoten[p.instanz] = {"instanz": p.instanz, "ich": False,
                             "status": "gesperrt" if p.gesperrt_liste_at else "aus" if not p.aktiv else "absage" if p.absage
                             else ("fehler" if p.letzter_fehler else "ok"),
                             "fehler": p.letzter_fehler}
        k = tuple(sorted((ich, p.instanz)))
        kanten[k] = {"a": k[0], "b": k[1], "eigen": True, "aktiv": bool(p.aktiv),
                     "stufe": {ich: p.stufe_max}, "stufe5": bool(p.eigener_betreiber)}
        if not p.aktiv:
            continue
        try:
            r = signatur.anfrage(p, "GET", "/fed/v1/netz", timeout=3)
            antwort = r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            antwort = None
        if not antwort:
            continue
        for k in antwort.get("kanten") or []:          # weiteres Netz, das der Partner kennt (netz_kanten)
            ka, kb = str(k.get("a") or "").lower(), str(k.get("b") or "").lower()
            if not ka or not kb or ka == kb:
                continue
            for x in (ka, kb):
                if knoten.get(x, {}).get("status") == "relay":
                    knoten[x]["status"] = "fremd"
                knoten.setdefault(x, {"instanz": x, "ich": False, "status": "fremd"})
            k3 = tuple(sorted((ka, kb)))
            kanten.setdefault(k3, {"a": k3[0], "b": k3[1], "eigen": False, "aktiv": True, "stufe": {}, "stufe5": False})
        for q in antwort.get("partner") or []:
            qi = str(q.get("instanz") or "")
            if not qi:
                continue
            if knoten.get(qi, {}).get("status") == "relay":
                knoten[qi]["status"] = "fremd"        # ueber einen Partner verbunden: wie jeder andere fremde Knoten
            knoten.setdefault(qi, {"instanz": qi, "ich": False, "status": "fremd"})
            k2 = tuple(sorted((p.instanz, qi)))
            e = kanten.setdefault(k2, {"a": k2[0], "b": k2[1], "eigen": False, "aktiv": True, "stufe": {}, "stufe5": False})
            e["stufe"][p.instanz] = q.get("stufe")
            e["stufe5"] = e["stufe5"] or bool(q.get("stufe5"))
    # Icon je Knoten (01.12.2026): die Plattform-Kennung, die die Fed ohnehin verteilt (plattform.py) — lokal
    # abgelegte Kopie, kein Fremd-Link. Ohne Kennung (Schalter aus / unbekannt) zeigt das Mesh den Kurznamen.
    from . import plattform
    # Dazu das Schaufenster (Popup beim Klick auf den Knoten, 01.12.2026): Bezeichnung, Link, Werbebild + Beschreibung.
    def _fenster(d: dict) -> dict | None:
        f = {k: d.get(k) for k in ("bezeichnung", "url", "werbung", "werbung_breit", "werbung_alt") if d.get(k)}
        return f if f.get("werbung") or f.get("werbung_breit") or f.get("bezeichnung") else None
    eig = plattform.eigene(db) or {}
    if (eig.get("icon") or {}).get("pfad"):
        knoten[ich]["icon"] = eig["icon"]["pfad"]
    if eig:
        knoten[ich]["plattform"] = _fenster({**eig, "werbung": (eig.get("werbung") or {}).get("pfad"),
                                             "werbung_breit": (eig.get("werbung_breit") or {}).get("pfad")})
    for p in db.query(FedPartner).filter(FedPartner.plattform_json.isnot(None)):
        try:
            d = json.loads(p.plattform_json) or {}
        except ValueError:
            d = {}
        if p.instanz in knoten and isinstance(d, dict):
            if d.get("icon"):
                knoten[p.instanz]["icon"] = d["icon"]
            knoten[p.instanz]["plattform"] = _fenster(d)
    # Land je Knoten (Review C17, 02.12.2026): aus Manifest bzw. signierter Serverliste — Fahrer sehen Server ausserhalb EU/EWR
    from . import manifest
    partner = {p.instanz: p for p in db.query(FedPartner)}
    for i, k in knoten.items():
        try:
            la = manifest.land(db, i, partner.get(i))
        except Exception:  # noqa: BLE001 — die Ansicht darf nie am Land scheitern
            la = None
        if la:
            k["land"] = {"hosting_land": la["hosting_land"], "rechtsraum": la["rechtsraum"], "eu": la["eu"]}
    drittland = [{"instanz": i, **k["land"]} for i, k in sorted(knoten.items()) if k.get("land") and not k["land"]["eu"]]
    return {"knoten": list(knoten.values()), "kanten": list(kanten.values()), "ich": ich, "drittland": drittland}


@router.get("/admin/einrichtung")
def admin_einrichtung(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Einrichtungs-Stand dieses Knotens (Geheimnisse nur „gesetzt", nie der Wert) — einrichtung.py."""
    from . import einrichtung
    return einrichtung.stand(db)


@router.put("/admin/einrichtung")
def admin_einrichtung_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                             db: Session = Depends(get_db)) -> dict:
    """{werte: {NAME: wert | ""}} -> einrichtung.env (wirksam nach Neustart)."""
    from . import einrichtung
    try:
        r = einrichtung.setzen(body.get("werte") or {}, admin=f"admin {admin.id}")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {**r, **einrichtung.stand(db)}


@router.post("/admin/einrichtung/neustart")
def admin_einrichtung_neustart(admin: models.User = Depends(current_admin)) -> dict:
    from . import einrichtung
    import logging
    logging.getLogger(__name__).warning("Federation: Neustart angefordert von Admin %s (Einrichtung)", admin.id)
    return einrichtung.neustart()


@router.post("/admin/einrichtung/testmail")
def admin_einrichtung_testmail(admin: models.User = Depends(current_admin)) -> dict:
    from . import einrichtung
    return einrichtung.testmail(admin.email)


@router.get("/admin/datenschutz-vorlage.md")
def admin_datenschutz_vorlage(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> Response:
    """Vorlage der Federation-Abschnitte fuer die Datenschutzerklaerung DIESES Knotens (nach seinen Einstellungen)."""
    from . import datenschutz
    return Response(datenschutz.vorlage(db), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="datenschutz-federation.md"'})


@router.post("/spotnotiz/{notiz_id}/{aktion}")
def fremde_spotnotiz(notiz_id: int, aktion: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                     _rl: None = Depends(rate_limit(30, 300, "fed-notiz"))) -> dict:
    from . import sozial
    return sozial.notiz_weiterleiten(db, user, notiz_id, aktion)


@router.get("/spot")
def partner_spot(name: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Partner-Spot ohne eigenen Spot in der Naehe: Lage + Beschreibungen (bestenlisten.partner_spot)."""
    from .bestenlisten import partner_spot as ps
    r = ps(db, name)
    if r is None:
        raise HTTPException(404, "not found")
    return r


@router.post("/freund/{fid}/{aktion}")
def fremder_freund(fid: int, aktion: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                   _rl: None = Depends(rate_limit(30, 3600, "fed-freund"))) -> dict:
    """Freundschaft mit einem Partner-Fahrer: anfragen | annehmen | ablehnen | beenden."""
    from . import freunde_netz
    return freunde_netz.handeln(db, user, fid, aktion)


@router.put("/freund/{fid}/live")
def fremder_freund_live(fid: int, body: dict = Body(...), user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    """Zustimmung, dass dieser Fremd-Freund meinen Live-Spot sieht (wirkt nur mit Stufe >= 2 an seinen Partner)."""
    from . import freunde_netz
    return freunde_netz.live_setzen(db, user, fid, bool(body.get("an")))


@router.get("/foiler/{fid}")
def fremder_foiler(fid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Foiler-Seite eines Partner-Fahrers: Stufe 1 aus der Kopie, ab Stufe 2 live von der Heimat."""
    from . import foiler
    return foiler.partner_seite(db, user, fid)


@router.get("/session/{session_uuid}/sozial")
def fremde_session_sozial(session_uuid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Like-Zahl + eigener Like einer Partner-Session — aus den synchronisierten Daten (sozial_netz.py, 02.12.2026), nicht
    mehr live bei der Heimat. Die Kommentare liegen im lokalen Chat-Raum fed:<uuid>."""
    from . import sozial_netz
    return sozial_netz.like_stand(db, session_uuid, user)


@router.post("/session/{session_uuid}/like")
def fremde_session_like(session_uuid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                        _rl: None = Depends(rate_limit(60, 300, "fed-like"))) -> dict:
    """Like an einer Partner-Session: sofort hier, netzweit im naechsten Takt (like_in). Ohne Ja anonym (Jan 02.12.2026)."""
    from . import sozial_netz
    return sozial_netz.like_umschalten(db, session_uuid, user)


@router.post("/session/{session_uuid}/vote")
def fremde_session_vote(session_uuid: str, art: str, user: models.User = Depends(current_user),
                        db: Session = Depends(get_db), _rl: None = Depends(rate_limit(20, 3600, "fed-melden"))) -> dict:
    """„Unangemessen" (= Melden) einer Partner-Session an/aus — hier gespeichert, netzweit pseudonym zur Heimat
    (sozial_netz.meldung_in, 02.12.2026: „melden auch ueber das netzwerk nicht direkt")."""
    if art != "inappropriate":
        raise HTTPException(400, "art")
    from . import sozial_netz
    return sozial_netz.unangemessen_umschalten(db, session_uuid, user)


@router.post("/session/{session_uuid}/nicht-pumpfoil")
def fremde_session_nicht_pumpfoil(session_uuid: str, body: dict = Body(default={}), user: models.User = Depends(current_user),
                                  db: Session = Depends(get_db),
                                  _rl: None = Depends(rate_limit(30, 3600, "fed-nicht-pumpfoil"))) -> dict:
    """„Sieht nicht nach Pumpfoil aus" an einer Partner-Session: hier gespeichert, netzweit pseudonym zur Heimat; dort zaehlt
    sie wie lokal, und die Session ist bis zur Zuordnung durch den Fahrer im ganzen Netz unsichtbar. Ohne Einwilligung
    moeglich (Melder nur als Pseudonym)."""
    from . import sozial_netz
    return sozial_netz.nicht_pumpfoil_melden(db, session_uuid, user, (body or {}).get("note"))


@router.get("/name-frei")
def name_frei(name: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
              _rl: None = Depends(rate_limit(60, 60, "fed-name-frei"))) -> dict:
    """Fuer den Kreisel „Verfuegbarkeit pruefen" beim Aendern des Namens und im Einrichtungsassistenten."""
    from . import namen
    n = (name or "").strip()
    if len(n) < 2 or len(n) > 40:
        return {"frei": False, "grund": "laenge"}
    return {"frei": namen.frei(db, n, user)}


@router.get("/namenskonflikt")
def namenskonflikt(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Gibt es meinen Anzeigenamen auch auf einer verbundenen Instanz? (Hinweis im Profil, beide Seiten.)"""
    from . import namen
    return {"konflikt": namen.konflikt(db, user)}


@router.get("/session-id/{fremd_id}")
def fremde_session_id(fremd_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Feed-Kachel einer Partner-Session traegt die negative lokale Zeilen-ID; alte Links /sessions/-<id> landen hier."""
    f = db.get(FedFremdSession, fremd_id)
    if f is None:
        raise HTTPException(404, "Session unbekannt")
    return {"uuid": f.session_uuid}


@router.post("/dm-ziel")
def dm_ziel(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Schatten-Konto fuer einen Partner-Fahrer -> user_id fuer die normale DM-Oberflaeche. Statt heimat+remote_id
    geht auch die session_uuid einer Partner-Session (so muss die Seite die Instanz nicht kennen)."""
    if not anmeldung.ist_gast(db, user):       # Gaeste willigen bei ihrer Heimat ein
        from .jugend import interaktion_sperre
        interaktion_sperre(user)              # Review A13 (01.12.2026): DMs an Fahrer anderer Server nur mit „Ja"
    elif not anmeldung.gast_ja(user):         # 01.12.2026: ... und ihre Heimat muss das bei der Anmeldung bestaetigt haben
        raise HTTPException(403, GAST_OHNE_JA)
    if body.get("session_uuid"):
        f = db.query(FedFremdSession).filter_by(session_uuid=str(body["session_uuid"])).first()
        p = db.get(FedPartner, f.partner_id) if f else None
        if not f or not p:
            raise HTTPException(404, "Session unbekannt")
        return chat.dm_ziel(db, p.instanz, f.remote_user_id)
    if body.get("fid"):                       # aus der Personensuche (/personen): Fahrer-Zeile, ohne die Instanz zu kennen
        n = db.get(FedFremdNutzer, int(body["fid"]))
        p = db.get(FedPartner, n.partner_id) if n else None
        if not n or not p:
            raise HTTPException(404, "Fahrer unbekannt")
        return chat.dm_ziel(db, p.instanz, n.remote_id)
    return chat.dm_ziel(db, str(body.get("heimat") or ""), str(body.get("remote_id") or ""))


@router.get("/personen")
def personen_suchen(q: str, response: Response, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> list[dict]:
    """Chat-Personensuche (03.12.2026, Jan: „wenn ich auf node2 im chat nach jan suche finde ich meinen jan auf node1
    nicht"): Fahrer anderer Server nach Anzeigename — nur von Partnern mit eingeschalteten Interaktionen und nur, wer
    selbst ueber Servergrenzen interagieren darf (Ja, ab 16; Gaeste mit Ja ihrer Heimat). Wer schon ein Schatten-Konto
    hier hat, steht in der normalen Suche (/api/chat/users) und fehlt hier. Ohne Instanz (die sehen nur Admins).
    Jan: „man sollte nur user finden ueber verbindungen die chat auch erlaubt haben" — unser Schalter UND seiner
    (interaktionen_gegen, signiert aus /fed/v1/netz)."""
    from ..suche import wort_bedingung
    from .jugend import interaktion_erlaubt
    if not (q or "").strip():
        return []
    # Ohne direkt verbundenen Partner mit Interaktionen gibt es niemanden zu finden — dann auch kein Hinweis „erst mit Ja"
    # (Pruefung 06.12.2026: auf pumpfoil.org ohne Partner kam der Hinweis bei jeder Suche)
    if not db.query(FedPartner.id).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True),
                                          FedPartner.interaktionen.isnot(False)).first():
        return []
    # Ohne Ja kein Treffer — aber nicht stumm (Jan 03.12.2026 suchte als Admin ohne Ja und sah nur „Nothing found"):
    # Kopfzeile, damit die Suche einen Hinweis zeigen kann
    if (not anmeldung.gast_ja(user)) if anmeldung.ist_gast(db, user) else (not interaktion_erlaubt(user)):
        response.headers["Fed-Hinweis"] = "ohne_ja"
        return []
    bed = wort_bedingung(q, [FedFremdNutzer.display_name])
    if bed is None:
        return []
    zeilen = (db.query(FedFremdNutzer).join(FedPartner, FedPartner.id == FedFremdNutzer.partner_id)
              .filter(bed, FedFremdNutzer.display_name.isnot(None), FedFremdNutzer.user_id.is_(None),
                      FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True), FedPartner.interaktionen.isnot(False),
                      FedPartner.interaktionen_gegen.isnot(False))   # beide Seiten erlauben Chats (None = aeltere Fassung)
              .order_by(FedFremdNutzer.display_name).limit(15).all())
    return [{"fid": n.id, "display_name": n.display_name, "avatar_url": n.avatar_url} for n in zeilen]


# ------------------------------------------------------------------ globale Bestenliste
METRIKEN = {"foiling_distance_m": "desc", "foiling_time_s": "desc", "best_distance_m": "desc",
            "best_duration_s": "desc", "max_speed_mps": "desc", "sprint_100m_mps": "desc"}


@router.get("/bestenliste")
def bestenliste(metrik: str = "foiling_distance_m", zeitraum: str = "all", sport: str = "pumpfoil", limit: int = 20,
                user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if metrik not in METRIKEN:
        raise HTTPException(400, f"metrik: {', '.join(METRIKEN)}")
    limit = max(1, min(limit, 100))
    cut = community._cutoff(zeitraum)
    zeilen: list[dict] = []
    # eigene Instanz: dieselbe Auswahl wie die Community-Bestenlisten
    S, AR, U = models.Session, models.AnalysisResult, models.User
    spalte = getattr(AR, metrik)
    q = community._community(db.query(S, AR, U), viewer_id=user.id, accel_only=False, sport=sport)
    if cut is not None:
        q = q.filter(S.started_at >= cut)
    for s, ar, u in q.filter(spalte.isnot(None)).order_by(spalte.desc()).limit(limit).all():
        z = {"wert": getattr(ar, metrik), "name": u.display_name, "heimat": konfig.instanz(),
             "start": s.started_at.isoformat() if s.started_at else None, "user_id": s.user_id,
             "session_url": f"/sessions/{s.id}", "lokal": True}
        zeitverbergen.liste_anwenden(db, [z], user.id, start_key="start", ende_key="_ende")   # R2-F3: Uhrzeit verbergen
        z.pop("user_id", None)
        zeilen.append(z)
    # Partner
    fq = db.query(FedFremdSession, FedPartner).join(FedPartner, FedPartner.id == FedFremdSession.partner_id)
    fq = fq.filter(FedPartner.aktiv.is_(True), FedFremdSession.sport == sport)
    if cut is not None:
        fq = fq.filter(FedFremdSession.started_at >= cut)
    namen = {(n.partner_id, n.remote_id): n for n in db.query(FedFremdNutzer)}
    for f, p in fq.all():
        d = json.loads(f.daten_json)
        if d.get(metrik) is None or d.get("rangliste") is False:   # R2-F16: rangliste:false zaehlt nie in Bestenlisten
            continue
        from . import netzprofil
        if not netzprofil.zaehlt(d):   # gemeinsame Auswertung: nur gueltige Fassung (27.11.2026)
            continue
        n = namen.get((p.id, f.remote_user_id))
        zeilen.append({"wert": d[metrik], "name": n.display_name if n else None, "heimat": p.instanz,
                       "remote_id": f.remote_user_id, "session_uuid": f.session_uuid,
                       "start": d.get("start"), "lokal": False,
                       "session_url": f"/federation/session/{f.session_uuid}"})
    zeilen.sort(key=lambda z: z["wert"], reverse=True)
    return {"metrik": metrik, "zeitraum": zeitraum, "sport": sport, "zeilen": zeilen[:limit]}


# ------------------------------------------------------------------ Admin
def _stichtag_wirksam(p):
    from . import stichtag
    return stichtag.wirksam(p)


@router.get("/status")
def status(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return {"instanz": konfig.instanz(), "basis_url": konfig.basis_url(), "schluessel": konfig.oeffentlich_b64(),
            "log_bis": db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).limit(1).scalar() or 0,
            "partner": [{"instanz": p.instanz, "basis_url": p.basis_url, "abruf_url": p.abruf_url, "aktiv": p.aktiv,
                         "stufe_max": p.stufe_max, "stufe_gegen": p.stufe_gegen, "eigener_betreiber": bool(p.eigener_betreiber),
                         # Stichtag (stichtag.py): unser Tag, sein Tag, wirksam (das spaetere; null = nicht beidseitig bestaetigt)
                         "ausliefern_ab": p.ausliefern_ab, "ab_gegen": p.ab_gegen,
                         "ab_wirksam": (lambda w: w[1].isoformat() if w[0] and w[1] else ("ohne" if w[0] else None))(_stichtag_wirksam(p)),
                         # Stufe 5 Hot Swap (hotswap.py): unsere Rolle, seine, wirksam
                         "rolle5": p.rolle5, "rolle5_gegen": p.rolle5_gegen,
                         "rolle5_zustand": _hotswap().zustand(p) if p.eigener_betreiber else None,
                         "absage": p.absage, "absage_at": p.absage_at,
                         "interaktionen": p.interaktionen is not False, "gast_anmeldung": p.gast_anmeldung,
                         "cursor": p.cursor, "letzter_abgleich": p.letzter_abgleich_at, "fehler": p.letzter_fehler,
                         "auswertung": p.auswertung, "auswertung_gleich": _partner_gueltig(p.auswertung),
                         "fremde_sessions": db.query(FedFremdSession).filter_by(partner_id=p.id).count(),
                         "fremde_nutzer": db.query(FedFremdNutzer).filter_by(partner_id=p.id).count(),
                         "abgeholt_bis": p.abgeholt_bis,
                         # Stufe 5 neu (zwilling.py): angekuendigter Zwilling eines Partners bzw. vom eigenen Zwilling gelernt
                         "vertritt": (db.get(FedPartner, p.vertritt_id).instanz if p.vertritt_id and db.get(FedPartner, p.vertritt_id) else None),
                         "ueber_zwilling": p.ueber_zwilling, "nur_relay": bool(p.nur_relay),
                         # S1: angekuendigter Zwilling wartet auf Bestaetigung; Wirkung = Freigaben je Stufe, die mitgelten
                         "zwilling_wartet": p.zwilling_wartet_seit.isoformat() if p.zwilling_wartet_seit else None,
                         "avv_am": p.avv_am, "avv_fassung": p.avv_fassung, "avv_ok": avv_ok(p),
                         "zwilling_wirkung": zwilling.wirkung(db, p) if p.zwilling_wartet_seit else None,
                         "gesperrt_liste": p.gesperrt_liste_at.isoformat() if p.gesperrt_liste_at else None}
                        for p in db.query(FedPartner).order_by(FedPartner.instanz)],
            # Kontoloeschungen der letzten Zeit und je aktivem Partner, ob er sie abgeholt hat (nur Log-Nummer + Zeit)
            # 03.12.2026: `geloescht` = Konto gibt es nicht mehr; sonst Widerruf bzw. kein Ja (seit 01.12. geht auch dann eine
            # Loeschmarke raus, s. stufe1.konten_stand) — die Anzeige gruppiert nach Zeitpunkt statt einer Zeile je Konto.
            "loeschungen": _loeschungen_stand(db), "loesch_eingang": _loesch_eingang(db)}


def _loeschungen_stand(db: Session) -> list[dict]:
    """Ausgegebene Loeschmarken (alle Arten, fed_loesch_beleg — seit 11.12.2026; vorher nur Kontoloeschungen sichtbar),
    zusammengefasst je Minute, Art und Ziel; je zustaendigem Partner: wie viele offen und wann quittiert (fed_quittung).
    Ohne Personenbezug: keine Kennungen, nur Zahlen und Zeiten."""
    import bisect
    from datetime import timedelta
    from .modelle import FedLoeschBeleg, FedQuittung
    ausgabe.loeschbelege_nachziehen(db)
    db.commit()
    seit = datetime.now(timezone.utc) - timedelta(days=365)
    zeilen = (db.query(FedLoeschBeleg).filter(FedLoeschBeleg.at >= seit)
              .order_by(FedLoeschBeleg.log_id.desc()).limit(20000).all())
    partner = db.query(FedPartner).filter_by(aktiv=True, nur_relay=False).all()
    quitt: dict[str, tuple[list[int], list]] = {}
    for p in partner:
        qs = db.query(FedQuittung.bis, FedQuittung.at).filter_by(instanz=p.instanz).order_by(FedQuittung.bis).all()
        quitt[p.instanz] = ([q.bis for q in qs], [q.at for q in qs])
    gruppen: dict[tuple, dict] = {}
    for f in zeilen:
        at = f.at.astimezone(timezone.utc).replace(second=0, microsecond=0) if f.at.tzinfo else f.at.replace(second=0, microsecond=0)
        schl = (at, f.art, bool(f.widerruf), f.partner_id)
        g = gruppen.get(schl)
        if g is None:
            g = gruppen[schl] = {"at": at, "art": f.art, "widerruf": bool(f.widerruf), "n": 0, "log_von": f.log_id,
                                 "log_bis": f.log_id, "partner": {}}
        g["n"] += 1
        g["log_von"], g["log_bis"] = min(g["log_von"], f.log_id), max(g["log_bis"], f.log_id)
        for p in partner:
            if f.partner_id is not None and f.partner_id != p.id:
                continue
            e = g["partner"].setdefault(p.instanz, {"offen": 0, "quittiert": None, "vor_protokoll": 0})
            if (p.abgeholt_bis or 0) < f.log_id:
                e["offen"] += 1
                continue
            bis, ats = quitt[p.instanz]
            i = bisect.bisect_left(bis, f.log_id)
            if i < len(bis):
                if e["quittiert"] is None or ats[i] > e["quittiert"]:
                    e["quittiert"] = ats[i]
            else:
                e["vor_protokoll"] += 1          # quittiert, bevor es fed_quittung gab
    return list(gruppen.values())


def _loesch_eingang(db: Session) -> list[dict]:
    """Empfangene Loeschmarken (fed_loesch_eingang, seit 11.12.2026), zusammengefasst je Minute, Herkunft, Weg, Art."""
    from datetime import timedelta
    from .modelle import FedLoeschEingang
    seit = datetime.now(timezone.utc) - timedelta(days=365)
    gruppen: dict[tuple, dict] = {}
    for z in (db.query(FedLoeschEingang).filter(FedLoeschEingang.at >= seit)
              .order_by(FedLoeschEingang.id.desc()).limit(20000)):
        at = z.at.replace(second=0, microsecond=0)
        g = gruppen.setdefault((at, z.instanz, z.weg, z.art),
                               {"at": at, "instanz": z.instanz, "weg": z.weg, "art": z.art, "n": 0})
        g["n"] += z.anzahl
    return list(gruppen.values())


@router.post("/partner")
def partner_eintragen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                      db: Session = Depends(get_db)) -> dict:
    """Partner eintragen. Ohne `bestaetigt` nur /fed/v1/info abfragen und zeigen (Schluessel gegenpruefen!),
    mit `bestaetigt: true` speichern. `abruf_url` = Adresse von innen, falls die oeffentliche nicht erreichbar ist."""
    import httpx
    basis = str(body.get("basis_url") or "").rstrip("/")
    abruf = (str(body.get("abruf_url") or "").rstrip("/")) or None
    if not basis.startswith("http"):
        raise HTTPException(400, "basis_url fehlt")
    try:
        info = httpx.get(f"{abruf or basis}/fed/v1/info", timeout=10).json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"/fed/v1/info nicht erreichbar: {exc}")
    instanz = str(info.get("instanz") or "").lower()
    if not instanz or instanz == konfig.instanz():
        raise HTTPException(400, "keine oder die eigene Instanz")
    erwartet = str(body.get("schluessel") or "").strip()
    if erwartet and erwartet != info.get("schluessel"):
        raise HTTPException(409, "Schluessel stimmt nicht mit dem angegebenen ueberein")
    if not body.get("bestaetigt"):
        return {"instanz": instanz, "schluessel": info.get("schluessel"), "basis_url_partner": info.get("basis_url")}
    konfig.lade_oeffentlich(info["schluessel"])
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    if p and p.schluessel != info["schluessel"]:
        raise HTTPException(409, "schon mit ANDEREM Schluessel eingetragen — erst klaeren")
    from .modelle import partner_log
    if p is None:
        p = FedPartner(instanz=instanz, basis_url=basis, schluessel=info["schluessel"])
        db.add(p)
        partner_log(db, instanz, admin.id, {"angelegt": (None, f"von Hand, Schluessel {info['schluessel'][:16]}…")})
    elif p.nur_relay:
        # 02.12.2026: bisher nur ueber Relay bekannt (automatisch angelegt) -> jetzt echter Partner. Ohne das blieb
        # nur_relay stehen und die Zeile sah aus wie ein Partner, ohne dass je direkt abgeglichen wurde.
        if not p.aktiv:
            raise HTTPException(409, "blockiert — erst die Blockierung aufheben")
        partner_log(db, instanz, admin.id, {"nur_relay": (True, False)})
        from . import blockade
        p.nur_relay = False
        p.ausliefern_ab = p.ausliefern_ab or datetime.now(timezone.utc).date()
        blockade.freigegeben(db, p)
    partner_log(db, instanz, admin.id, {"aktiv": (p.aktiv, True), "basis_url": (p.basis_url, basis)})
    p.basis_url, p.abruf_url, p.aktiv = basis, abruf, True
    db.commit()
    return {"instanz": instanz, "gespeichert": True}


@router.patch("/partner/{instanz}")
def partner_aendern(instanz: str, body: dict = Body(...), admin: models.User = Depends(current_admin),
                    db: Session = Depends(get_db)) -> dict:
    p = db.query(FedPartner).filter_by(instanz=instanz.lower()).first()
    if not p:
        raise HTTPException(404, "Partner unbekannt")
    # gast_anmeldung seit 01.12.2026 (Review A18 / I-L10): wurde gesetzt, aber nicht protokolliert (W25, REGELN 5.7)
    _felder = ("aktiv", "stufe_max", "abruf_url", "interaktionen", "eigener_betreiber", "nur_relay", "avv_am", "avv_fassung",
               "ausliefern_ab", "rolle5", "gast_anmeldung")
    _vorher = {f: getattr(p, f) for f in _felder}
    _war_blockiert = (not p.aktiv) or bool(p.nur_relay)
    if "aktiv" in body:
        p.aktiv = bool(body["aktiv"])
    if isinstance(body.get("avv"), dict):
        # AUFTRAG-5 E9: AVV vermerken {am: YYYY-MM-DD, fassung} bzw. {am: null} = entfernen
        am = body["avv"].get("am")
        if am:
            try:
                datetime.strptime(str(am)[:10], "%Y-%m-%d")
            except ValueError:
                raise HTTPException(400, "avv.am YYYY-MM-DD")
            p.avv_am, p.avv_fassung, p.avv_von = str(am)[:10], (str(body["avv"].get("fassung") or "")[:120] or None), getattr(admin, "id", None)
        else:
            p.avv_am = p.avv_fassung = p.avv_von = None
    if "stufe_max" in body:
        n = int(body["stufe_max"])
        if n not in (1, 2, 3, 4):
            raise HTTPException(400, "stufe_max 1 bis 4")
        if n >= 3 and not (avv_ok(p) or body.get("eigener_betreiber")):
            raise HTTPException(409, "Stufe 3/4 nur mit eingetragenem AVV (Datum, Fassung) — oder eigener Betreiber")
        p.stufe_max = n
    if "abruf_url" in body:
        p.abruf_url = (str(body["abruf_url"] or "").rstrip("/")) or None
    if "ausliefern_ab" in body:                  # Stichtag (stichtag.py): YYYY-MM-DD, auch rueckwirkend; null = keiner
        from . import stichtag
        v = body["ausliefern_ab"]
        t = stichtag.als_tag(v)
        if v not in (None, "") and t is None:
            raise HTTPException(400, "ausliefern_ab YYYY-MM-DD")
        if t != stichtag.als_tag(p.ausliefern_ab):
            p.ausliefern_ab = t
            stichtag.pruefen(db, p)
            p.stufe_gegen_at = None              # Gegenseite gleich neu fragen (ihr Tag, unser neuer Tag in /changes)
    if "rolle5" in body:                         # Stufe 5 Hot Swap: original | ersatz | null
        v = body["rolle5"]
        r5 = _hotswap().rolle(v)
        if v not in (None, "") and r5 is None:
            raise HTTPException(400, "rolle5: original oder ersatz")
        p.rolle5 = r5
        p.stufe_gegen_at = None                  # Gegenseite gleich neu fragen
    if "interaktionen" in body:
        p.interaktionen = bool(body["interaktionen"])
    if "gast_anmeldung" in body:                 # null = Vorgabe des Knotens, true/false = fuer diesen Partner fest
        v = body["gast_anmeldung"]
        p.gast_anmeldung = None if v is None else bool(v)
    if "eigener_betreiber" in body:
        if body["eigener_betreiber"]:
            # Review B14 (01.12.2026): stehen beide in der signierten Serverliste, muss der Betreiber dort gleich sein
            from . import serverliste
            if not serverliste.gleicher_betreiber_moeglich(konfig.instanz(), p.instanz):
                raise HTTPException(409, "Laut Serverliste ein anderer Betreiber — eigener Betreiber/Stufe 5 nicht moeglich")
        p.eigener_betreiber = bool(body["eigener_betreiber"])
        if p.eigener_betreiber:
            p.stufe_max = 4         # eigener Server: Spiegel fuer alle, also auch Stufe 4 annehmen
    if body.get("nur_relay") is True and not p.nur_relay:
        # „Aus der Partnerliste nehmen" (Jan 13.11.2026): wird Relay-Herkunft wie jeder fremde Knoten — kein direkter
        # Austausch, nur Stufe-1-Eintraege mit Zustimmung und Heimat-Beleg ueber Dritte (relay2._relay_herkunft).
        # Zurueck geht es ueber einen neuen Partner-Eintrag.
        if p.gesperrt_liste_at:
            raise HTTPException(409, "Auf der Sperrliste der Serverliste")
        if not p.aktiv:
            # Blockiert (Jan 13.11.2026, „Daten von diesem Knoten blockieren“) heisst: nichts von dort, auch kein Relay.
            # Aus der Liste nehmen wuerde das durch die Hintertuer aufheben — erst die Blockierung aufheben.
            raise HTTPException(409, "Blockiert — erst die Blockierung aufheben")
        p.nur_relay, p.aktiv, p.stufe_max, p.stufe_gegen = True, True, 1, None
        p.interaktionen, p.eigener_betreiber = False, False
    from . import blockade                       # AUFTRAG-5 E3: blockieren/entfernen loescht beidseitig, aufheben holt neu
    _jetzt_blockiert = (not p.aktiv) or bool(p.nur_relay)
    if _vorher["nur_relay"] and p.nur_relay and _vorher["aktiv"] and not p.aktiv:
        blockade.fremdes_loeschen(db, p)         # 02.12.2026: Relay-Herkunft blockiert — Weitergereichtes von dort weg
    elif _jetzt_blockiert and not _war_blockiert:
        blockade.blockiert(db, p)
    elif _war_blockiert and not _jetzt_blockiert:
        blockade.freigegeben(db, p)
    from .modelle import partner_log
    partner_log(db, p.instanz, getattr(admin, "id", None), {f: (_vorher[f], getattr(p, f)) for f in _felder})   # AUFTRAG-3 L6
    db.commit()
    return {"instanz": p.instanz, "aktiv": p.aktiv, "stufe_max": p.stufe_max, "abruf_url": p.abruf_url,
            "eigener_betreiber": p.eigener_betreiber, "interaktionen": p.interaktionen is not False, "nur_relay": p.nur_relay}


@router.post("/partner/{instanz}/zwilling")
def zwilling_bestaetigen(instanz: str, body: dict = Body(...), admin: models.User = Depends(current_admin),
                         db: Session = Depends(get_db)) -> dict:
    """AUFTRAG-1 S1: angekuendigten Zwilling bestaetigen ({"ja": true}) oder ablehnen ({"ja": false})."""
    erg = zwilling.bestaetigen(db, instanz, bool(body.get("ja")), admin.id)
    from .modelle import partner_log
    partner_log(db, instanz.lower(), admin.id, {"zwilling": (None, "bestaetigt" if body.get("ja") else "abgelehnt")})
    db.commit()
    return erg


@router.get("/admin/partner-log")
def partner_log_lesen(instanz: str | None = None, admin: models.User = Depends(current_admin),
                      db: Session = Depends(get_db)) -> list[dict]:
    """AUFTRAG-3 L6: Aenderungslog der Partner-Einstellungen (neueste zuerst, hoechstens 300)."""
    from .modelle import FedPartnerLog
    q = db.query(FedPartnerLog)
    if instanz:
        q = q.filter(FedPartnerLog.instanz == instanz.lower())
    namen = {}
    out = []
    for z in q.order_by(FedPartnerLog.id.desc()).limit(300):
        if z.admin_id and z.admin_id not in namen:
            u = db.get(models.User, z.admin_id)
            namen[z.admin_id] = u.display_name if u else f"#{z.admin_id}"
        out.append({"instanz": z.instanz, "zeit": z.zeit.isoformat() if z.zeit else None, "feld": z.feld,
                    "alt": z.alt, "neu": z.neu, "admin": namen.get(z.admin_id)})
    return out


@router.get("/antraege")
def antraege(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return aufnahme.liste(db)


@router.post("/antrag-stellen")
def antrag_stellen(body: dict = Body(...), admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return aufnahme.stellen(db, body)


@router.post("/antraege/{antrag_id}/vereinbarung")
def antrag_vereinbarung(antrag_id: int, body: dict = Body(...), admin: models.User = Depends(current_admin),
                        db: Session = Depends(get_db)) -> dict:
    return aufnahme.vereinbarung(db, antrag_id, body, admin.id)


@router.post("/antraege/{antrag_id}/entscheiden")
def antrag_entscheiden(antrag_id: int, body: dict = Body(...), admin: models.User = Depends(current_admin),
                       db: Session = Depends(get_db)) -> dict:
    return aufnahme.entscheiden(db, antrag_id, body, admin)


@router.post("/abgleich")
def abgleich_jetzt(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    return sync.lauf(db, nachrechnen=False)      # Nachrechnen nur im Takt-Prozess (nice), nie im Web-Worker


# ------------------------------------------------------------------ Gaeste: Aufnahmen gehoeren an die Heimat
# Pfade, die Daten ANLEGEN oder Geraete koppeln. Ein Gast (ueber seine Heimat angemeldet) bekommt 403 mit Hinweis,
# wohin er hochladen soll. Bewusst als Middleware: so bleibt der oeffentliche Code unberuehrt.
_GAST_GESPERRT = ("/api/sessions/upload", "/api/devices/pair", "/api/devices/pairing-code", "/api/devices/mint",
                  "/api/ingest/",
                  # 01.12.2026 (Review A12): die knotenuebergreifende Kopplung fehlte — im Fall W == H ruft sie pair_claim
                  # direkt auf, ein Gast konnte so eine Uhr koppeln und danach per Geraete-Token hochladen
                  "/api/fed/uhr/koppeln")
# 01.12.2026 (Review A12): Kontoverknuepfungen (Garmin, Polar, Suunto, COROS, Strava) und das Annehmen einer
# Session-Uebertragung legen ebenfalls Aufnahmen beim Gast an — beides gehoert an die Heimat. Anders als Uhr und Upload
# gilt hier KEINE Verteiler-Ausnahme (weiterleitung.gast_darf_aufnehmen deckt laut Zustimmung nur Uhren und Uploads ab;
# ein Hersteller-Token bliebe sonst dauerhaft beim Verteiler). Trennen (DELETE) und Status (GET) bleiben offen.
_GAST_INTEGRATIONEN = "/api/integrations/"
_GAST_TRANSFER_ANNEHMEN = re.compile(r"^/api/transfers/[^/]+/accept/?$")


class FedVolumen:
    """Datenvolumen je Knoten-Schnittstelle und anfragendem Partner (Jan 12.11.2026: „datensparsam / nicht doppelt").
    Zaehlt die Bytes aller /fed/v1-Antworten; jede Minute als JSON nach <DATA_DIR>/fed-volumen.json (fed.py volumen)."""
    MAX = 500
    zaehler: dict = {}
    seit: float = 0.0
    zuletzt: float = 0.0

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or not scope.get("path", "").startswith("/fed/v1/"):
            await self.app(scope, receive, send)
            return
        import time as _t
        teile = scope["path"].split("/")
        art = teile[3] if len(teile) > 3 else "?"
        wer = next((v.decode() for k, v in scope.get("headers") or [] if k == b"fed-instanz"), "?")[:60]
        n = 0
        status = 0

        async def zaehlen(msg):
            nonlocal n, status
            if msg.get("type") == "http.response.start":
                status = int(msg.get("status") or 0)
            if msg.get("type") == "http.response.body":
                n += len(msg.get("body") or b"")
            await send(msg)
        await self.app(scope, receive, zaehlen)
        # Nur beantwortete Anfragen zaehlen, und nie unbegrenzt viele Eintraege: Pfad und Kopf kommen von aussen, ohne Anmeldung
        # liess sich sonst der Speicher fuellen (Security-Review 22.12.2026).
        z = FedVolumen.zaehler
        if not 200 <= status < 400 or (f"{art[:40]}|{wer}" not in z and len(z) >= FedVolumen.MAX):
            return
        art = art[:40]
        if not FedVolumen.seit:
            FedVolumen.seit = _t.time()
        k = f"{art}|{wer}"
        a = z.get(k) or [0, 0]
        z[k] = [a[0] + 1, a[1] + n]
        durchsatz.zaehlen(wer if wer != "?" else None, "raus", anfragen=1, bytes_=n)   # Mesh-Durchsatz (19.11.2026)
        if durchsatz.faellig():
            await run_in_threadpool(durchsatz.schreiben)
        if _t.time() - FedVolumen.zuletzt > 60:
            FedVolumen.zuletzt = _t.time()
            try:
                from ..config import get_settings
                p = get_settings().data_dir / "fed-volumen.json"
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps({"seit": FedVolumen.seit, "stand": _t.time(), "zaehler": z}))
                tmp.replace(p)
            except Exception:  # noqa: BLE001 — Messung darf nie stoeren
                pass


class Kopflos:
    """Kopfloser Knoten (konfig.kopflos, Jan 19.11.2026): keine Registrierung, keine oeffentlichen Seiten, keine normalen
    Nutzer — aber Admins melden sich an und benutzen die Weboberflaeche wie gewohnt („dann koennen die sehen, was da fuer
    FIT-Dateien gerade rumliegen"; was es zu sehen gibt, haengt an der Stufe).
      * immer offen: Federation (/fed/v1), REST (/api/fed/rest/v1), /api/health, Medien und die Web-App selbst (Login-Seite)
      * Anmelden: Login, Passwort vergessen/zuruecksetzen; GESPERRT: Registrierung, OAuth-Anmeldung (legt Konten an)
      * jede andere /api-Anfrage nur mit gueltigem Admin-Token (Gast-Anmeldung ueber Partner damit ebenfalls aus)."""
    # Uhren (20.11.2026): Kopplung, Abholen, Uploads und Uhren-Konfiguration authentisieren sich per Geraete-Token bzw.
    # Einmal-Geheimnis — sie muessen auch auf einem kopflosen Knoten gehen, dessen Fahrer per REST angelegt sind.
    OFFEN = ("/fed/v1/", "/api/fed/rest/v1/", "/api/health", "/api/auth/login", "/api/auth/forgot-password",
             "/api/auth/reset-password", "/api/fed/uhr/", "/api/ingest/", "/api/devices/config",
             "/api/devices/pair-init", "/api/devices/pair-poll",
             # 27.11.2026: Auftritt (Name, Farben, Logos — keine Nutzerdaten) und Impressum; vorher zeigte ein kopfloser
             # Knoten auch seinen Admins das pumpfoil.org-Logo (die Web-App laedt den Auftritt ohne Anmeldung)
             "/api/inst/auftritt", "/api/inst/impressum")
    GESPERRT = ("/api/auth/register", "/api/auth/oauth")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        pfad = scope.get("path", "")
        if (scope.get("type") != "http" or not konfig.kopflos()
                or not (pfad.startswith("/api/") or pfad.startswith("/fed/"))
                or any(pfad.startswith(p) for p in Kopflos.OFFEN) or _rest_teams_intern(scope, pfad)):
            await self.app(scope, receive, send)
            return
        from starlette.responses import JSONResponse
        if any(pfad.startswith(p) for p in Kopflos.GESPERRT):
            await JSONResponse({"detail": "Dieser Knoten nimmt keine neuen Konten an."}, status_code=403)(scope, receive, send)
            return
        if not await run_in_threadpool(_ist_admin_aus_token, scope):
            await JSONResponse({"detail": "Dieser Knoten ist nur fuer seine Administratoren (Federation und REST-API "
                                          "laufen weiter)."}, status_code=401)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _rest_teams_intern(scope, pfad: str) -> bool:
    """Interne Anfrage des REST-Team-Proxys (rest_teams._intern, Marke im ASGI-Scope) an eine Team-Route — die Route prueft
    das Fahrer-Token selbst (01.12.2026, Review A8: vorher 401 auf kopflosen Knoten)."""
    from .rest_teams import INTERN_MARKE, INTERN_ZIELE
    return scope.get(INTERN_MARKE) is True and ".." not in pfad and any(pfad.startswith(z) for z in INTERN_ZIELE)


def _gast_pfad(methode: str, pfad: str) -> str | None:
    """Welche Art Sperre gilt fuer diese Anfrage? "aufnahme" (Verteiler-Ausnahme moeglich), "streng" oder None."""
    if methode in ("POST", "PUT") and pfad.startswith(_GAST_GESPERRT):
        return "aufnahme"
    if pfad.startswith(_GAST_INTEGRATIONEN):
        # Start (GET …/connect) und jeder schreibende Schritt; Hersteller-Webhooks tragen keinen Bearer/Status und
        # laufen unten durch (uid unbekannt), der Abschluss ohne Anmeldung wird ueber den state erkannt
        if methode == "GET" and pfad.rstrip("/").endswith("/connect") or methode in ("POST", "PUT"):
            return "streng"
    if methode == "POST" and _GAST_TRANSFER_ANNEHMEN.match(pfad):
        return "streng"
    return None


class GastSperre:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        art = None
        if scope.get("type") == "http" and konfig.aktiv():
            art = _gast_pfad(scope.get("method") or "", scope.get("path", ""))
        if art is None:
            await self.app(scope, receive, send)
            return
        uid = await run_in_threadpool(_uid_aus_anfrage, scope)
        if uid is None and scope.get("path", "").rstrip("/").endswith("/abschliessen-bestaetigt"):
            # Abschluss einer Kontoverknuepfung OHNE Anmeldung (api/verknuepfung.py): wem der Link gehoert, steht im
            # signierten state im Body — einmal lesen und fuer die Route wieder bereitstellen (01.12.2026, A12)
            nachrichten, roh = [], b""
            while True:
                m = await receive()
                nachrichten.append(m)
                if m.get("type") != "http.request":
                    break
                roh += m.get("body", b"")
                if not m.get("more_body") or len(roh) > 65536:
                    break
            uid = _uid_aus_verknuepfungs_state(roh)
            innen = receive

            async def receive():            # noqa: F811 — gepufferte Nachrichten zuerst, dann wie gehabt
                return nachrichten.pop(0) if nachrichten else await innen()
        heimat = await run_in_threadpool(_gast_gesperrt_heimat, uid, art) if uid is not None else None
        if heimat:
            from starlette.responses import JSONResponse
            r = JSONResponse({"detail": f"Gast-Konto: Aufnahmen und Uhren bitte bei deiner Heimat {heimat} "
                                        f"hochladen bzw. koppeln", "heimat": heimat}, status_code=403)
            await r(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _uid_aus_anfrage(scope) -> int | None:
    """Wer fragt? Bearer-Token (Web/App) oder — fuer Uhren-Uploads — X-Device-Token des Geraets.

    01.12.2026 (Review A12): vorher nur Bearer. Eine (vor der Sperre oder ueber /api/fed/uhr/koppeln) gekoppelte Uhr
    eines Gasts lud danach per X-Device-Token ueber /api/ingest hoch, die Sperre sah keinen Nutzer und liess durch."""
    from ..security import decode_access_token, token_kandidaten
    kopf = dict(scope.get("headers") or [])
    auth = kopf.get(b"authorization", b"").decode()
    if auth.lower().startswith("bearer "):
        uid = decode_access_token(auth[7:].strip())
        return int(uid) if uid else None
    geraet = kopf.get(b"x-device-token", b"").decode().strip()
    if not geraet:
        return None
    db = SessionLocal()
    try:
        row = (db.query(models.DeviceToken.user_id)
               .filter(models.DeviceToken.token.in_(token_kandidaten(geraet)),
                       models.DeviceToken.revoked_at.is_(None)).first())
        return int(row[0]) if row else None
    finally:
        db.close()


def _uid_aus_verknuepfungs_state(roh: bytes) -> int | None:
    """uid aus dem state einer Kontoverknuepfung (JWT mit uid und scope "<anbieter>-link", s. api/strava.py u. a.)."""
    import jwt as pyjwt
    from ..api.verknuepfung import ohne_app
    from ..config import get_settings
    try:
        state = ohne_app(str((json.loads(roh or b"{}") or {}).get("state") or ""))
        s = get_settings()
        p = pyjwt.decode(state, s.jwt_secret, algorithms=[s.jwt_algorithm])
        return int(p["uid"]) if str(p.get("scope") or "").endswith("-link") else None
    except Exception:  # noqa: BLE001 — kaputter/abgelaufener state: die Route meldet das selbst
        return None


def _gast_gesperrt_heimat(uid: int, art: str) -> str | None:
    """Heimat des Gasts, wenn die Anfrage gesperrt ist; None, wenn kein Gast oder (nur "aufnahme") Verteiler + Zustimmung."""
    from . import weiterleitung
    db = SessionLocal()
    try:
        row = (db.query(FedPartner.instanz).join(FedFremdNutzer, FedFremdNutzer.partner_id == FedPartner.id)
               .filter(FedFremdNutzer.user_id == uid).first())
        if not row:
            return None
        if art == "aufnahme" and weiterleitung.gast_darf_aufnehmen(db, uid):
            return None               # Verteiler + Zustimmung: Gast darf hier aufnehmen (weiterleitung.py)
        return row[0]
    finally:
        db.close()


# ------------------------------------------------------------------ Interaktion ueber Servergrenzen nur mit „Ja"
# Review A13, erweitert (Jan 01.12.2026): DMs und Freundschaften laufen ueber die normalen (oeffentlichen) Endpunkte mit
# dem Schatten-Konto des Fahrers eines anderen Servers. Ohne „Ja" (oder unter 16) sperrt diese Middleware schon das
# Anlegen — mit klarer Meldung statt einer Nachricht, die stumm nie ankommt. Der Weiterleiter haelt sich zusaetzlich
# selbst daran (chat._weiterleiten, freunde_netz.weiterleiten). Bewusst als Middleware: oeffentlicher Code bleibt unberuehrt.
# 01.12.2026 (Gaeste): ein Gast (ueber seine Heimat angemeldet) handelt hier mit den normalen Endpunkten — auch Likes,
# Bewertungen, Kommentare, Kommentar-Likes/-Meldungen und Spot-Notiz-Likes an Inhalten HIESIGER Fahrer. Fuer ihn gilt
# dieselbe Sperre: er braucht die von seiner Heimat bestaetigte Einwilligung (anmeldung.gast_ja), und der hiesige Fahrer,
# den es trifft, muss selbst eingewilligt haben und mindestens 16 sein. Vorher war ein Gast immer frei.
_FREUND_PFAD = re.compile(r"^/api/friends/(\d+)/(request|accept)/?$")
_SESSION_PFAD = re.compile(r"^/api/community/sessions/(\d+)/(like|vote)/?$")
_NACHRICHT_PFAD = re.compile(r"^/api/chat/(\d+)/(like|report)/?$")
_NOTIZ_PFAD = re.compile(r"^/api/community/spot/notes/(\d+)/(like|report)/?$")
GAST_OHNE_JA = ("Ohne Einwilligung auf deinem Heimatserver keine Interaktion mit Fahrern dieses Servers — "
                "Einstellungen › Federation › Zustimmung auf deiner Heimat, danach neu anmelden")
ZIEL_OHNE_JA = "Dieser Fahrer nimmt keine Interaktion mit Fahrern anderer Server an"


def _scope_param(scope) -> str:
    from urllib.parse import parse_qs
    return (parse_qs((scope.get("query_string") or b"").decode()).get("scope") or [""])[0]


def _interaktion_ziel(scope) -> int | None:
    """Ziel-Konto einer DM, Freundschaftsaktion oder (fuer Gaeste) eines Likes/Kommentars/einer Meldung, sonst None."""
    pfad, art = scope.get("path", ""), scope.get("method")
    if art != "POST":
        return None
    m = _FREUND_PFAD.match(pfad)
    if m:
        return int(m.group(1))
    if pfad.rstrip("/") == "/api/chat":
        sc = _scope_param(scope)
        if sc.startswith("dm:"):
            ids = [int(x) for x in sc[3:].replace(":", "-").split("-") if x.isdigit()]   # Raum „dm:<a>-<b>"
            uid = _uid_aus_anfrage(scope)
            andere = [x for x in ids if x != uid]
            return andere[0] if len(andere) == 1 else None
        if sc.startswith("session:") and sc[8:].isdigit():
            return _besitzer(models.Session, int(sc[8:]))
        return None
    for rx, M in ((_SESSION_PFAD, models.Session), (_NACHRICHT_PFAD, models.ChatMessage), (_NOTIZ_PFAD, models.SpotNote)):
        m = rx.match(pfad)
        if m:
            return _besitzer(M, int(m.group(1)))
    return None


def _besitzer(M, i: int) -> int | None:
    db = SessionLocal()
    try:
        r = db.query(M.user_id).filter(M.id == i).first()
        return int(r[0]) if r and r[0] is not None else None
    finally:
        db.close()


def _ist_interaktion(scope) -> bool:
    """Ist die Anfrage ueberhaupt eine der gesperrten Interaktionen? (billige Vorpruefung ohne DB)"""
    if scope.get("type") != "http" or scope.get("method") != "POST":
        return False
    pfad = scope.get("path", "")
    if _FREUND_PFAD.match(pfad) or _SESSION_PFAD.match(pfad) or _NACHRICHT_PFAD.match(pfad) or _NOTIZ_PFAD.match(pfad):
        return True
    q = scope.get("query_string") or b""
    return pfad.rstrip("/") == "/api/chat" and (b"scope=dm" in q or b"scope=session" in q)


def _interaktion_gesperrt(scope) -> str | None:
    """Meldung, wenn die Interaktion ueber Servergrenzen geht und eine Seite nicht eingewilligt hat (oder unter 16 ist)."""
    uid = _uid_aus_anfrage(scope)
    if uid is None:
        return None
    ziel = _interaktion_ziel(scope)
    if ziel is None or ziel == uid:
        return None
    db = SessionLocal()
    try:
        ist_schatten = lambda i: db.query(FedFremdNutzer.id).filter_by(user_id=i).first() is not None   # noqa: E731
        from . import jugend
        if ist_schatten(uid):
            # Gast: Einwilligung bestaetigt seine Heimat (Claim bei der Anmeldung); der Getroffene, wenn er hier
            # zuhause ist, muss selbst eingewilligt haben. Ein anderer Schatten hat bei seiner Heimat eingewilligt.
            if not anmeldung.gast_ja(db.get(models.User, uid)):
                return GAST_OHNE_JA
            if ist_schatten(ziel):
                return None
            z = db.get(models.User, ziel)
            return None if z is None or jugend.interaktion_erlaubt(z) else ZIEL_OHNE_JA
        if not ist_schatten(ziel):
            return None                       # beide hier zuhause
        u = db.get(models.User, uid)
        if u is None or jugend.interaktion_erlaubt(u):
            return None
        return jugend.HINWEIS if jugend.ist_jung(u) else jugend.INTERAKTION_HINWEIS
    finally:
        db.close()


class FedInteraktion:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if _ist_interaktion(scope) and konfig.aktiv():
            meldung = await run_in_threadpool(_interaktion_gesperrt, scope)
            if meldung:
                from starlette.responses import JSONResponse
                await JSONResponse({"detail": meldung}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


# ------------------------------------------------------------------ Wo jemand zuhause ist, sehen nur Admins
# Jan, 11.11.2026: „die anzeige auf welchem node ein user ist sollte nicht oeffentlich sein, also nicht
# Jan@node1.pumpfoil.org anzeigen sondern bitte nur Jan, nur node-admins sollen da einblick haben".
# Links zeigen ohnehin nur noch auf lokale Seiten (/federation/session/<uuid>); dieser Filter nimmt fuer Nicht-Admins
# die Felder mit der Instanz aus den Antworten der Listen-Endpunkte. Bewusst als Middleware: so braucht der
# oeffentliche Code keine weiteren Haken, und neue Endpunkte unter diesen Pfaden sind automatisch mit drin.
_HEIMAT_PFADE = ("/api/community/", "/api/teams/", "/api/fed/session/", "/api/fed/events", "/api/fed/event/",
                 "/api/fed/bestenliste")
_HEIMAT_FELDER = {"heimat", "heimat_url", "land_heimat", "profil_url"}


def ohne_heimat(o):
    if isinstance(o, dict):
        return {k: ohne_heimat(v) for k, v in o.items() if k not in _HEIMAT_FELDER}
    if isinstance(o, list):
        return [ohne_heimat(x) for x in o]
    return o


def _ist_admin_aus_token(scope) -> bool:
    from ..security import decode_access_token
    auth = dict(scope.get("headers") or []).get(b"authorization", b"").decode()
    if not auth.lower().startswith("bearer "):
        return False
    uid = decode_access_token(auth[7:].strip())
    if not uid:
        return False
    db = SessionLocal()
    try:
        u = db.get(models.User, uid)
        return bool(u and u.is_admin)
    finally:
        db.close()


class HeimatFilter:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope.get("type") != "http" or not konfig.aktiv() or scope.get("method") != "GET"
                or not scope.get("path", "").startswith(_HEIMAT_PFADE)
                or await run_in_threadpool(_ist_admin_aus_token, scope)):
            await self.app(scope, receive, send)
            return
        # Unkomprimiert anfordern (GZip sitzt innen), dann JSON umschreiben
        scope = dict(scope, headers=[(k, v) for k, v in scope.get("headers") or [] if k != b"accept-encoding"])
        start: dict = {}
        teile: list[bytes] = []

        async def senden(msg):
            if msg["type"] == "http.response.start":
                start.update(msg)
                return
            if msg["type"] == "http.response.body":
                teile.append(msg.get("body", b""))
                if msg.get("more_body"):
                    return
                body = b"".join(teile)
                kopf = [(k, v) for k, v in start.get("headers", []) if k != b"content-length"]
                if dict(start.get("headers", [])).get(b"content-type", b"").startswith(b"application/json"):
                    try:
                        body = json.dumps(ohne_heimat(json.loads(body)), ensure_ascii=False,
                                          separators=(",", ":")).encode()
                    except ValueError:
                        pass
                await send({"type": "http.response.start", "status": start.get("status", 200),
                            "headers": kopf + [(b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
            await send(msg)

        await self.app(scope, receive, senden)


# ------------------------------------------------------------------ DMs an andere Instanzen sofort weitergeben
# Jan, 11.11.2026: „auf node 2 mal node1 jan angechattet, wird aber nicht angezeigt, ist das dann nicht echtzeit?" —
# bisher nur im 20-s-Takt des Abgleichs. Jetzt stoesst jede DM (POST /api/chat?scope=dm:…) die Weiterleitung direkt an,
# in einem eigenen Faden nach der Antwort. Doppelt schadet nicht: der Empfaenger erkennt die fed_id (409 = schon da).
def _dm_jetzt_weiter() -> None:
    db = SessionLocal()
    try:
        chat.weiterleiten(db)
    except Exception:  # noqa: BLE001 — der Takt holt es nach
        db.rollback()
    finally:
        db.close()


class DmSofort:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        pfad, art = scope.get("path", ""), scope.get("method")
        neu = art == "POST" and pfad == "/api/chat" and b"scope=dm" in (scope.get("query_string") or b"")
        # 02.12.2026 (rest_nachrichten.py): neue DM/Kommentar bzw. DM von einem Partner -> REST-Anbieter sofort benachrichtigen
        rest = art == "POST" and (pfad == "/fed/v1/dm" or pfad == "/api/chat" and (
            b"scope=dm" in (scope.get("query_string") or b"") or b"scope=session" in (scope.get("query_string") or b"")))
        if rest and not neu and scope.get("type") == "http" and konfig.aktiv():
            await self._nur_rest(scope, receive, send)
            return
        geaendert = (art in ("PUT", "PATCH", "DELETE") and pfad.startswith("/api/chat/")   # bearbeiten/loeschen
                     or art == "POST" and pfad.startswith("/api/chat/") and pfad.endswith("/like"))   # DM-Like
        if not (scope.get("type") == "http" and (neu or geaendert) and konfig.aktiv()):
            await self.app(scope, receive, send)
            return
        status = {"c": 0}

        async def senden(msg):
            if msg["type"] == "http.response.start":
                status["c"] = msg.get("status", 0)
            await send(msg)

        await self.app(scope, receive, senden)
        import os
        if 200 <= status["c"] < 300 and os.environ.get("FED_DM_SOFORT", "1") != "0":   # Tests: aus
            import threading
            threading.Thread(target=_dm_jetzt_weiter, daemon=True).start()
            if neu:
                from .rest_nachrichten import melden_und_zustellen
                threading.Thread(target=melden_und_zustellen, daemon=True).start()

    async def _nur_rest(self, scope, receive, send):
        status = {"c": 0}

        async def senden(msg):
            if msg["type"] == "http.response.start":
                status["c"] = msg.get("status", 0)
            await send(msg)

        await self.app(scope, receive, senden)
        import os
        if 200 <= status["c"] < 300 and os.environ.get("FED_DM_SOFORT", "1") != "0":
            import threading
            from .rest_nachrichten import melden_und_zustellen
            threading.Thread(target=melden_und_zustellen, daemon=True).start()


# ------------------------------------------------------------------ Federationsweite Events (AUFTRAG-2, 14.11.2026)
@router.get("/event/{instanz}/{event_id}/teilnahme")
def fedweit_teilnahme_lesen(instanz: str, event_id: int, user: models.User = Depends(current_user),
                            db: Session = Depends(get_db)) -> dict:
    """Mitmachen-Stand + erzeugte Teilnahmebedingungen (Bausteine, Texte im Web) eines federationsweiten Events."""
    from . import fedweit
    return fedweit.stand(db, user, instanz, event_id)


@router.put("/event/{instanz}/{event_id}/teilnahme")
def fedweit_teilnahme_setzen(instanz: str, event_id: int, body: dict = Body(...),
                             user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """{an: bool, hash?: str} — Mitmachen / Abmelden (bis zum endgueltigen Abschluss). 409 netzweit_noetig, wenn die
    Daten des Fahrers den Gastgeber heute nicht erreichen; 409 fed_event_endgueltig nach dem Abschluss."""
    from . import fedweit
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    erg = fedweit.setzen(db, user, instanz, event_id, body["an"], body.get("hash"), mit_netzweit=body.get("netzweit") is True)
    if instanz.lower() != konfig.instanz() and ausgabe.aktualisieren(db):
        abgleich.anstossen(db)               # Teilnahme gleich ins Log, der Gastgeber zaehlt ab dem naechsten Abgleich
    return erg


def _eigenes_event(db: Session, event_id: int):
    from .. import teams as T
    e = db.get(models.TeamEvent, event_id)
    if e is None or e.geloescht_am is not None or (e.team_id != T.offizielles_team_id(db) and not T.ist_promoted(e)):
        raise HTTPException(404, "Not Found")      # offizielles Team oder angenommener Vorschlag (27.11.2026)
    return e


@router.get("/admin/event/{event_id}/einstellung")
def fedweit_einstellung_lesen(event_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Admin: Federationsweit-Einstellungen eines Events des offiziellen Teams + Vorschau der Teilnahmebedingungen."""
    from . import bedingungen, fedweit
    from .modelle import FedEventEinstellung
    e = _eigenes_event(db, event_id)
    st = fedweit.einstellung(db, e.id) or FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=fedweit.GRACE_STANDARD,
                                                             name_bleibt=False, zusatz_text=None)
    vorschau = fedweit.inhalt(db, e, db.get(models.Team, e.team_id), st)
    out = fedweit.einstellung_out(db, e)
    out["bausteine"] = bedingungen.anzeige(vorschau["bedingungen"]["bausteine"], fedweit._knoten(db))
    out["hash"] = vorschau["bedingungen"]["hash"]
    return out


@router.put("/admin/event/{event_id}/einstellung")
def fedweit_einstellung_setzen(event_id: int, body: dict = Body(...), admin: models.User = Depends(current_admin),
                               db: Session = Depends(get_db)) -> dict:
    """Admin: {fed_weit, grace_min, name_bleibt}. Nach Beginn bzw. erster Teilnahme keine Aenderung mehr (409), auch kein
    Umschalten auf federationsweit; `zusatz_text` wird seit 01.12.2026 ignoriert."""
    from . import eventrecht, fedweit
    eventrecht.pruefen(db, admin)              # 02.12.2026: nur mit dem Recht „Federation-Events verwalten"
    e = _eigenes_event(db, event_id)
    erg = fedweit.einstellung_setzen(db, e, body, admin.id)
    return erg


@router.get("/admin/event-recht")
def event_recht_liste(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Recht „Federation-Events verwalten" (02.12.2026, eventrecht.py): alle Admins mit Stand; `ich` = darf ich vergeben."""
    from . import eventrecht
    return {"admins": eventrecht.liste(db), "ich": eventrecht.hat_recht(db, admin)}


@router.put("/admin/event-recht/{user_id}")
def event_recht_setzen(user_id: int, body: dict = Body(...), admin: models.User = Depends(current_admin),
                       db: Session = Depends(get_db)) -> dict:
    """{an: bool} — nur wer das Recht hat; dem Knoten-Inhaber nicht entziehbar (409); ins Admin-Protokoll."""
    from . import eventrecht
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    return eventrecht.setzen(db, admin, user_id, body["an"])


@router.post("/admin/event/{event_id}/ohne-abschliessen")
def fedweit_ohne_abschliessen(event_id: int, admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    """Admin: federationsweites Event abschliessen, obwohl Knoten mit Teilnehmern noch nicht bis Event-Ende gemeldet
    haben (Jan 20.11.2026: „keine fixe grenze, darf der veranstalter entscheiden") — mit Vermerk, welche fehlten."""
    from . import eventrecht, fedweit
    eventrecht.pruefen(db, admin)              # 02.12.2026: nur mit dem Recht „Federation-Events verwalten"
    return fedweit.ohne_abschliessen(db, _eigenes_event(db, event_id), admin.id)


@router.get("/team/{slug}/bedingung")
def fedweit_team_lesen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from ..api.teams import _team_fuer
    from .. import teams as T
    from . import fedweit
    t, m = _team_fuer(db, slug, user)
    return {**fedweit.team_bedingung_stand(db, t.id), "leiter": T.ist_leiter(m),
            "offiziell": t.id == T.offizielles_team_id(db)}


# ------------------------------------------------------------------ Team im Netz (27.11.2026, fedweit Fassung 2)
def _team_per_slug(db: Session, slug: str) -> models.Team:
    """Team ueber aktuelle oder freigegebene Adresse — auch fuer Nicht-Mitglieder (Beitritts-Dialog, Einladungslink)."""
    from sqlalchemy import or_
    t = (db.query(models.Team).filter(or_(models.Team.slug == slug, models.Team.frei_slug == slug),
                                      models.Team.geloescht_am.is_(None)).first())
    if t is None:
        raise HTTPException(404, "not found")
    return t


@router.get("/team/{slug}/netz")
def team_netz_lesen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Fuer Beitritts-Dialog und Teamseite: ist das Team im Netz, bin ich Mitglied, habe ich zugestimmt."""
    from . import fedweit
    t = _team_per_slug(db, slug)
    m = db.query(models.TeamMitglied).filter_by(team_id=t.id, user_id=user.id).first()
    im_netz = t.id in fedweit.team_netz_teams(db)
    from .relay2 import zustimmung
    return {"im_netz": im_netz, "mitglied": bool(m and m.status == "aktiv"),
            "zugestimmt": bool(m and (t.id, user.id) in fedweit.mitglied_zustimmungen(db)),
            "netzweit": zustimmung(user) is True}     # dann kein Satz/Dialog (Jan, 28.11.2026)


@router.put("/team/{slug}/netz")
def team_netz_zustimmen(slug: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                        _rl: None = Depends(rate_limit(30, 900, "fed-team-netz"))) -> dict:
    """Zustimmung „Teamleitung bestimmt die Verteilung im Netz" (TEAM_NETZ_TEXT): beim Beitritt aus dem Dialog
    (auch vor der Annahme einer Anfrage) oder einmal nachtraeglich als Mitglied. Zuruecknehmen = austreten."""
    from . import fedweit
    t = _team_per_slug(db, slug)
    fedweit.mitglied_netz_zustimmen(db, t.id, user.id)
    db.commit()
    try:
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    except Exception:  # noqa: BLE001 — der naechste Takt holt es nach
        db.rollback()
    return team_netz_lesen(slug, user, db)


@router.get("/global-verwalter")
def global_verwalter(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Darf ich angenommene Vorschlaege („promoted") bearbeiten? Admin oder Leitung/Moderation des offiziellen Teams."""
    from .. import teams as T
    return {"ja": T.global_verwalter(db, user)}


@router.get("/teams-netz")
def teams_netz_liste(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Teams anderer Knoten, deren Leitung sie im Netz zeigt (Fassung 2) — fuer die Teamliste."""
    from . import teams_netz
    return teams_netz.liste(db)


@router.get("/team-netz/{fid}")
def team_netz_seite(fid: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from . import teams_beitritt, teams_netz
    return {**teams_netz.seite(db, fid), "ich": teams_beitritt.status(db, user.id, fid)}


@router.put("/team-netz/{fid}/beitritt")
def team_netz_beitritt(fid: int, body: dict = Body(...), user: models.User = Depends(current_user),
                       db: Session = Depends(get_db),
                       _rl: None = Depends(rate_limit(30, 900, "fed-team-beitritt"))) -> dict:
    """Team eines anderen Knotens beitreten ({"an": true}) bzw. austreten/zurueckziehen ({"an": false}). Der Klick
    haelt die Zustimmung (TEAM_NETZ_TEXT) fest (teams_beitritt.py)."""
    from . import teams_beitritt
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    return teams_beitritt.setzen(db, user, fid, body["an"])


@router.get("/teams-netz/meine")
def teams_netz_meine(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Teams anderer Knoten, denen ich beigetreten bin (bzw. angefragt habe)."""
    from . import teams_beitritt
    return teams_beitritt.meine(db, user.id)


@router.put("/team/{slug}/bedingung")
def fedweit_team_setzen(slug: str, body: dict = Body(...), user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    """Leiter: Team-Teilnahmebedingungen fuer federationsweite Events annehmen (an) oder zuruecknehmen (ab)."""
    from ..api.teams import _leiter
    from . import fedweit
    if not isinstance(body.get("an"), bool):
        raise HTTPException(400, "an (true/false) fehlt")
    t = _leiter(db, slug, user)
    from .. import teams as T
    if body["an"] and t.id == T.offizielles_team_id(db):
        # Jan 01.12.2026: „show in the network sollte fuer die node-globalen teams nicht moeglich sein, das klickt sonst
        # jemand ausversehen an, macht aber keinen sinn" — das offizielle Team jedes Knotens bleibt lokal
        raise HTTPException(409, "offizielles_team")
    erg = fedweit.team_bedingung_setzen(db, t.id, user.id, body["an"])
    if ausgabe.aktualisieren(db):
        abgleich.anstossen(db)
    return {**erg, "leiter": True}


# ------------------------------------------------------------------ Einwilligungs-Register (AUFTRAG-4, 14.11.2026)
@router.get("/einwilligungen")
def einwilligungen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Fahrer: eigene Zustimmungen — aktueller Stand und Verlauf mit Zeit und Textfassung."""
    from . import register
    return register.verlauf(db, user.id)


# ------------------------------------------------------------------ Netz-Privatsphaere (AUFTRAG-5 E7)
@router.get("/netz-privat")
def netz_privat_lesen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Eigene Wahl des Fahrers + `knoten` (was dieser Knoten erlaubt; gesperrte Felder sind fuer ihn nicht aenderbar)."""
    from .netzprivat import fahrer, knoten
    return {**fahrer(user), "knoten": knoten(db)}


@router.get("/netz-privat/knoten")
def netz_privat_knoten(db: Session = Depends(get_db)) -> dict:
    """Was dieser Knoten ins Netz laesst (oeffentlich: Zustimmungsdialog, Transparenz)."""
    from .netzprivat import knoten
    return knoten(db)


@router.put("/netz-privat")
def netz_privat_setzen(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """{ort?, uhrzeit?, puls?: bool, beim_ja?: true} — was im Netz (bei anderen Servern) zu sehen ist; Vorgabe an.
    Felder, die der Knoten sperrt, bleiben unveraendert (01.12.2026).

    `beim_ja` (01.12.2026, Review A7 — Zustimmungsdialog, erstes Ja): JEDES Feld wird ausdruecklich gespeichert und im
    Register eingetragen, auch wenn es der Vorgabe entspricht (vorher stand z. B. die Puls-Zustimmung nirgends); ein vom
    Knoten gesperrtes Feld wird als aus gespeichert — es wird also nicht spaeter ohne Zutun wirksam, wenn der Betreiber es
    freigibt."""
    from .netzprivat import fahrer_setzen, knoten
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Das stellst du bei deiner Heimat ein")
    neu = fahrer_setzen(db, user, body, beim_ja=body.get("beim_ja") is True)     # gemeinsam mit REST (01.12.2026)
    kn = knoten(db)
    return {**neu, "knoten": kn}


@router.get("/fahrtbild")
def fahrtbild_lesen(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Bild der Fahrtform im Netz (Stufe 1): {an, eigen, vorgabe} — einmalig je Fahrer, sonst Vorgabe des Knotens."""
    from . import formbild
    return formbild.stand(db, user)


@router.put("/fahrtbild")
def fahrtbild_setzen(body: dict = Body(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from . import formbild
    if anmeldung.ist_gast(db, user):
        raise HTTPException(403, "Das stellst du bei deiner Heimat ein")
    an = body.get("an")
    if an is not None and not isinstance(an, bool):
        raise HTTPException(422, "an: true, false oder null")
    return formbild.fahrer_setzen(db, user, an)


@router.put("/admin/fahrtbild")
def fahrtbild_vorgabe_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                             db: Session = Depends(get_db)) -> dict:
    """Vorgabe des Knotens fuer Fahrer ohne eigene Wahl (Admin › Federation › Datenschutz)."""
    from . import formbild
    return {"vorgabe": formbild.knoten_setzen(db, admin.id, bool(body.get("vorgabe")))}


@router.get("/admin/netz-privat")
def netz_privat_admin(admin: models.User = Depends(current_admin), db: Session = Depends(get_db)) -> dict:
    from .netzprivat import knoten
    return knoten(db)


@router.put("/admin/netz-privat")
def netz_privat_admin_setzen(body: dict = Body(...), admin: models.User = Depends(current_admin),
                             db: Session = Depends(get_db)) -> dict:
    """Knoten-weit (Jan 01.12.2026): was dieser Knoten ueberhaupt ins Netz laesst; Fahrer koennen darunter weiter
    einschraenken. Aenderung -> alle Fahrer neu ausgeben (portioniert); Puls aus -> gespeicherten Partner-Puls entfernen."""
    from .netzprivat import knoten, knoten_setzen
    alt = knoten(db)
    neu = knoten_setzen(db, admin.id, body)
    if neu != alt:
        if alt["puls"] and not neu["puls"]:
            from .stufe2 import puls_entfernen
            puls_entfernen(db)
        __import__("logging").getLogger(__name__).warning("Netz-Privatsphaere des Knotens geaendert von Admin %s: %s", admin.id, neu)
        db.commit()
        ausgabe.alle_markieren(db)
        db.commit()
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    else:
        db.commit()
    return neu


# ------------------------------------------------------------------ Threadpool passend zum DB-Pool (Lauf 10, 19.11.2026)
@router.on_event("startup")
def _threads_begrenzen() -> None:
    """Nie mehr gleichzeitige synchrone Anfragen als Verbindungen im Pool (Vorgabe von anyio: 40 Faeden, Pool 5+10 ->
    unter Last warteten Anfragen 30 s auf eine Verbindung und endeten mit 500). FED_THREADS, sonst Pool − 4 (Platz fuer die
    Hintergrund-Arbeiter: REST 2, Ort 1, Uferlinie 1).
    06.12.2026: nur mit aktiver Federation (FED_INSTANZ) — ohne sie bleibt der Server beim Verhalten wie vorher (anyio-
    Vorgabe), damit das Einspielen dieses Codes auf pumpfoil.org ohne Federation nichts an der Last aendert."""
    import os
    import anyio.to_thread
    if not konfig.aktiv():
        return
    pool = int(os.environ.get("DB_POOL_SIZE", "5")) + int(os.environ.get("DB_MAX_OVERFLOW", "10"))
    anyio.to_thread.current_default_thread_limiter().total_tokens = max(4, int(os.environ.get("FED_THREADS", pool - 4)))


# ------------------------------------------------------------------ REST-Schnittstelle Stufe 1 (AUFTRAG-6, 19.11.2026)
from . import rest as _rest  # noqa: E402


@router.on_event("startup")
def _rest_mails_umstellen() -> None:
    """21.11.2026: alte REST-Platzhalter-Mails (@rest.invalid) einmal umstellen — sonst 500 in /api/auth/me."""
    if not konfig.aktiv():
        return
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        _rest.alte_mails_umstellen(db)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("REST-Platzhalter-Mails umstellen")
        db.rollback()
    finally:
        db.close()
router.include_router(_rest.router, prefix="/rest/v1")
from . import rest_teams as _rest_teams  # noqa: E402  REST: Teams als Fahrer des Anbieters (27.11.2026)
router.include_router(_rest_teams.router, prefix="/rest/v1")
from . import rest_sozial as _rest_sozial  # noqa: E402  REST: Kommentare/Likes/Meldungen als Fahrer (03.12.2026)
router.include_router(_rest_sozial.router, prefix="/rest/v1")
from . import rest_freunde as _rest_freunde  # noqa: E402  REST: Freundschaften als Fahrer (04.12.2026)
router.include_router(_rest_freunde.router, prefix="/rest/v1")
from . import rest_chats as _rest_chats  # noqa: E402  REST: Community-/Spot-/Team-Chats als Fahrer (04.12.2026)
router.include_router(_rest_chats.router, prefix="/rest/v1")
from . import rest_stufen as _rest_stufen  # noqa: E402  REST: Stufe 1/2 vollstaendig (01.12.2026)
router.include_router(_rest_stufen.router, prefix="/rest/v1")
from . import rest_konto as _rest_konto  # noqa: E402  REST: Fahrer in ein eigenes Konto umwandeln (02.12.2026)
router.include_router(_rest_konto.router, prefix="/rest/v1")
from . import rest_nachrichten as _rest_nachrichten  # noqa: E402  REST: Nachrichten an Fahrer (02.12.2026)
router.include_router(_rest_nachrichten.router, prefix="/rest/v1")
from . import rest_messung as _rest_messung  # noqa: E402  REST: eigene Messung ohne Datei (02.12.2026)
router.include_router(_rest_messung.router, prefix="/rest/v1")
router.include_router(_rest.admin_router, prefix="/admin")      # Admin › Federation › REST (19.11.2026)
from . import ki_board as _ki_board  # noqa: E402  KI-Board des Netzes (04.12.2026)
router.include_router(_ki_board.rest_router, prefix="/rest/v1")
router.include_router(_ki_board.admin_router, prefix="/admin")

# ------------------------------------------------------------------ Uhren-Kopplung ueber Knoten (20.11.2026)
from . import uhr_kopplung as _uhr  # noqa: E402
router.include_router(_uhr.router)
fed_router.include_router(_uhr.fed_router)
