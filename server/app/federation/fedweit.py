"""Federationsweite Events, Ausbaustufe 1 (14.11.2026).

Ein Event des offiziellen Teams mit dem Schalter `fed_weit` (nur Admins) ist federationsweit: Fahrer aller Knoten
machen je Event ausdruecklich mit (Opt-in, auf ihrer Heimat), gewertet wird automatisch, nach `grace_min` Minuten nach
dem Ende friert der Gastgeber ein und signiert den Endstand. Ohne `fed_weit` zaehlt ein globales Event nur noch die
eigenen Fahrer (knoten-global, Opt-out wie bisher) und geht seit 01.12.2026 gar nicht mehr ins Netz (Review B1).

Bausteine:
  * Einstellungen je Event (fed_event_einstellung) mit Sperre nach Beginn bzw. erster Teilnahme.
  * Event-Paket: Stammdaten + Regeln + Einstellungen + Teilnahmebedingungen (bedingungen.py), vom Gastgeber signiert
    (kanonisch, jcs1), mit `fassung` — jede Aenderung am Inhalt zaehlt hoch; Empfaenger ersetzen nur durch hoehere.
  * Teilnahme eigener Fahrer (fed_event_teilnahme, nur anhaengen) -> Stufe-1-Art `teilnahme` an die Partner (und fuer
    netzweit zustimmende ins Relay-Log); der Gastgeber zaehlt eigene + empfangene (fed_fremd_teilnahme).
  * Team-Bedingungen (fed_team_bedingung): Teams erscheinen in der Team-Wertung und reisen nur, wenn der Leiter sie
    angenommen hat; als Mitglieder reisen nur die, die mitmachen.
  * Kontoloeschung nach dem Abschluss: das Ergebnis bleibt mit Name (Jan 20.11.2026: „ich glaube nicht das man
    event-leaderboards loeschen muss, das ist trotzdem dsgvo konform und will keiner, ein event war ein event mit
    oeffentlichem ergebnis bei federation-weiten events"); nur Bild und Verweise auf die geloeschte Session fallen weg.
    `name_bleibt` (Einstellung) wird nicht mehr ausgewertet.
Nicht in dieser Stufe (Abschnitt 6 des Auftrags): Einsprueche, Uebergabe, echte Spur, Moderatoren-Recht.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from . import bedingungen, kennung, konfig
from .modelle import (FedEventEinstellung, FedEventTeilnahme, FedFremdEventPaket, FedFremdNutzer, FedFremdTeilnahme,
                      FedPartner, FedTeamBedingung)

log = logging.getLogger(__name__)
GRACE_STANDARD = 240
GRACE_MIN, GRACE_MAX = 5, 7 * 24 * 60
ZUSATZ_MAX = 4000
TEAM_BEDINGUNG_FASSUNG = 2
# Fassung 2 (27.11.2026, Jan: „wer einem team beitritt muss akzeptieren das die fed-weite verteilung vom team-leader
# festgelegt wird … nur transparent, aber keine unnoetigen huerden"): das Team geht auch OHNE Event ins Netz — Auftritt
# + Mitgliederliste (Name, ID) der Mitglieder, die beim Beitritt (bzw. einmal nachtraeglich) zugestimmt haben. Teams,
# deren Leitung nur Fassung 1 angenommen hat, bleiben beim alten Umfang (nur Event-Teilnehmer).
TEAM_NETZ_ART = "team_netz"
GELOESCHT = "geloeschter_fahrer"          # Platzhalter-Schluessel, Text im Web


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _aware(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime | None) -> str | None:
    t = _aware(t)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


class FedTeilnehmer(list):
    """Teilnehmer eines federationsweiten Events: die Liste selbst = eigene user_ids (fuer die SQL-Abfrage in
    teams.tafel_berechnen), `fremde` = [(lokale user_id | None, FedFremdNutzer, paket_hash)] fuer bestenlisten.py."""

    def __init__(self, eigene, fremde, event_id: int | None = None):
        super().__init__(eigene)
        self.fremde = fremde
        self.event_id = event_id          # fuer die Event-Daten (event_daten.sessions_von)

    def __bool__(self) -> bool:          # teams.tafel_berechnen bricht bei „keine Teilnehmer" ab — Partner zaehlen mit
        return bool(len(self) or self.fremde)


# ------------------------------------------------------------------ Einstellungen
def einstellung(db: Session, event_id: int) -> FedEventEinstellung | None:
    if not event_id or event_id < 0:
        return None
    return db.get(FedEventEinstellung, int(event_id))


def ist_fed_weit(db: Session, e) -> bool:
    if e is None or not getattr(e, "global_event", False) or not konfig.events_netz_an():
        return False
    st = einstellung(db, e.id)
    return bool(st and st.fed_weit)


def grace(db: Session, e) -> timedelta | None:
    """Wartezeit bis zum Einfrieren fuer federationsweite Events; None = die normale (teams.EINFRIEREN_NACH)."""
    if not ist_fed_weit(db, e):
        return None
    st = einstellung(db, e.id)
    return timedelta(minutes=int(st.grace_min if st.grace_min is not None else GRACE_STANDARD))


def hat_teilnahme(db: Session, event_id: int) -> bool:
    ich = konfig.instanz()
    return (db.query(FedEventTeilnahme.id).filter_by(gastgeber=ich, event_id=event_id).first() is not None
            or db.query(FedFremdTeilnahme.id).filter_by(gastgeber=ich, event_id=event_id).first() is not None)


def gesperrt(db: Session, e) -> bool:
    """Wertungsrelevantes ist fest, sobald das Event begonnen hat ODER die erste Teilnahme vorliegt (3.1)."""
    return _jetzt() >= _aware(e.start) or hat_teilnahme(db, e.id)


_WERTUNG_FELDER = ("start", "ende", "tafeln_json", "spots_json", "team_wertung_n", "ohne_dateien", "summen_json",
                   "global_event")


def wertung_stand(e) -> tuple:
    """Vergleichswert der wertungsrelevanten Felder eines TeamEvent (vor/nach einer Aenderung)."""
    out = []
    for f in _WERTUNG_FELDER:
        v = getattr(e, f, None)
        if isinstance(v, datetime):
            v = _iso(v)
        elif f in ("tafeln_json", "spots_json", "summen_json") and v:
            v = json.dumps(json.loads(v), sort_keys=True)
        out.append(v)
    return tuple(out)


def sperre_vorher(db: Session, e) -> tuple | None:
    """VOR dem Uebernehmen der Formularwerte (api/teams.event_aendern): Vergleichswert, wenn das Event federationsweit
    und gesperrt ist — sonst None."""
    if not konfig.events_netz_an():
        return None
    st = einstellung(db, e.id)
    if not st or not st.fed_weit or not gesperrt(db, e):
        return None
    return wertung_stand(e)


def sperre_pruefen(db: Session, e, vorher: tuple | None) -> None:
    """NACH dem Uebernehmen, vor dem Commit: wertungsrelevante Aenderung an einem gesperrten Event -> 409 + Rollback.
    Titel, Beschreibung und Banner bleiben aenderbar (einen Zusatztext gibt es seit 01.12.2026 nicht mehr)."""
    if vorher is not None and wertung_stand(e) != vorher:
        db.rollback()
        raise HTTPException(409, "fed_event_gesperrt")


def einstellung_out(db: Session, e) -> dict:
    st = einstellung(db, e.id)
    return {"fed_weit": bool(st and st.fed_weit), "grace_min": int(st.grace_min) if st else GRACE_STANDARD,
            "name_bleibt": bool(st and st.name_bleibt), "zusatz_text": (st.zusatz_text if st else None) or "",
            "einsprueche": False, "echte_spur_top": 0,
            "fassung": int(st.fassung) if st else 0, "endgueltig_am": _iso(st.endgueltig_am) if st else None,
            "gesperrt": gesperrt(db, e), "darf": bool(getattr(e, "global_event", False)),
            "teilnehmer": teilnehmer_anzahl(db, e.id) if st and st.fed_weit else 0,
            # Endgueltigkeit je Knoten (21.11.2026): auf wen nach der Wartezeit noch gewartet wird / wer beim Abschluss fehlte
            "wartet_auf": wartet_auf(db, e) if st and st.fed_weit else [],
            "ohne_knoten": json.loads(st.ohne_knoten_json) if st and st.ohne_knoten_json else []}


def standard_fed_weit(db: Session, e, von: int, an: bool = True) -> None:
    """Globale Events sind federationsweit, wenn nichts anderes eingestellt ist (Jan, 27.11.2026: „das sollte 'default'
    werden bei globalen events" — „also promoten, und bei der annahme direkt 'fed-weit akzeptieren' mit einem klick").
    Legt die Einstellung nur an, wenn es noch keine gibt; Aufrufer committet."""
    if not konfig.events_netz_an() or einstellung(db, e.id) is not None:
        return
    try:
        einstellung_setzen(db, e, {"fed_weit": bool(an)}, von)
    except HTTPException:
        pass                       # kein globales Event des Knotens: bleibt lokal


def einstellung_setzen(db: Session, e, body: dict, admin_id: int) -> dict:
    """Admin (offizielles Team, globales Event): Einstellungen setzen. Gesperrt (begonnen oder erste Teilnahme) -> keine
    Aenderung mehr, auch nicht von knoten-global auf federationsweit. `zusatz_text` wird ignoriert (immer leer)."""
    from .. import teams as T
    if not konfig.events_netz_an():
        raise HTTPException(403, "events_netz_aus")
    if not getattr(e, "global_event", False) or (e.team_id != T.offizielles_team_id(db) and not T.ist_promoted(e)):
        raise HTTPException(403, "nur_global")      # offizielles Team oder angenommener Vorschlag (27.11.2026)
    if e.eingefroren_am is not None:
        raise HTTPException(409, "event_eingefroren")
    st = einstellung(db, e.id) or FedEventEinstellung(event_id=e.id, fed_weit=False, grace_min=GRACE_STANDARD,
                                                      name_bleibt=False, einsprueche=False, echte_spur_top=0, fassung=0)
    neu = {"fed_weit": bool(body.get("fed_weit", st.fed_weit)),
           "grace_min": int(body.get("grace_min", st.grace_min if st.grace_min is not None else GRACE_STANDARD)),
           "name_bleibt": bool(body.get("name_bleibt", st.name_bleibt))}
    if not GRACE_MIN <= neu["grace_min"] <= GRACE_MAX:
        raise HTTPException(422, "grace_min")
    # Zusatztext vorerst aus (Jan 01.12.2026: „wir wollen keine globalen events die zusaetzliche consent-dialoge
    # erzwingen") — ein Zusatz waere ein eigener Baustein und nimmt das Event aus der automatischen Teilnahme (Stufe 2)
    zusatz = None
    alt = {"fed_weit": bool(st.fed_weit), "grace_min": int(st.grace_min or GRACE_STANDARD), "name_bleibt": bool(st.name_bleibt)}
    # 01.12.2026 (Review A4): auch das Umschalten eines laufenden knoten-globalen Events auf federationsweit ist gesperrt —
    # vorher galt die Sperre nur, wenn es schon federationsweit war (sofort automatische Teilnahmen, Wertung rueckwirkend)
    if neu != alt and gesperrt(db, e) and (st.fed_weit or neu["fed_weit"]):
        raise HTTPException(409, "fed_event_gesperrt")
    st.fed_weit, st.grace_min, st.name_bleibt, st.zusatz_text = neu["fed_weit"], neu["grace_min"], neu["name_bleibt"], zusatz
    st.einsprueche, st.echte_spur_top = False, 0          # Ausbaustufe 2: fest aus
    st.geaendert_von, st.geaendert_at = admin_id, _jetzt()
    db.add(st)
    db.flush()
    _cache_leeren()
    if st.fed_weit:
        t = db.get(models.Team, e.team_id)
        paket(db, e, t)
    db.commit()
    return einstellung_out(db, e)


def _cache_leeren() -> None:
    try:
        from .. import teams as T
        T._cache.clear()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ Event-Paket
def _spots(db: Session, e) -> list[dict]:
    from .. import teams as T
    if e.spots_fest_json is not None:
        fest = json.loads(e.spots_fest_json)
        namen = {s["id"]: s.get("name") for s in fest}
        ids = [s["id"] for s in fest]
    else:
        ids, namen = T.event_spots(e), {}
    out = []
    for s in db.query(models.Spot).filter(models.Spot.id.in_(ids or [-1])).order_by(models.Spot.id):
        out.append({"id": s.id, "name": namen.get(s.id) or s.name,
                    "lat": round(s.lat, 5) if s.lat is not None else None,
                    "lon": round(s.lon, 5) if s.lon is not None else None})
    return out


def inhalt(db: Session, e, t, st: FedEventEinstellung) -> dict:
    """Paket-Inhalt OHNE fassung/signiert (daran haengt der Vergleich, ob eine neue Fassung noetig ist)."""
    from .. import teams as T
    tafeln = json.loads(e.tafeln_json or "[]")
    d = {"art": "event_paket", "gastgeber": konfig.instanz(), "event_id": e.id, "team_slug": t.slug if t else None,
         "titel": e.titel, "beschreibung": e.beschreibung or "", "banner_url": e.banner_url,
         "start": _iso(e.start), "ende": _iso(e.ende), "zeitzone": e.zeitzone,
         "regeln": {"tafeln": tafeln, "spots": _spots(db, e), "ohne_dateien": bool(e.ohne_dateien),
                    "team_wertung_n": T.wertung_n(e), "summen": T.event_summen_auswahl(e)},
         "einstellungen": {"fed_weit": bool(st.fed_weit), "grace_min": int(st.grace_min or GRACE_STANDARD),
                           "name_bleibt": bool(st.name_bleibt), "zusatz_text": st.zusatz_text or "",
                           "einsprueche": False, "echte_spur_top": 0},
         "endgueltig_am": _iso(st.endgueltig_am)}
    if st.fed_weit:
        # Event-Daten (event_daten.py): die Heimat versiegelt an diesen Schluessel — er steht im SIGNIERTEN Paket
        from .versiegeln import ALG, oeffentlich_b64
        d["versiegelung"] = {"alg": ALG, "schluessel": oeffentlich_b64()}
    if e.ergebnis_json and st.endgueltig_am is not None:
        d["ergebnis_hash"] = hashlib.sha256(e.ergebnis_json.encode()).hexdigest()
    if st.ohne_knoten_json:                    # abgeschlossen, obwohl diese Knoten nicht bis Event-Ende gemeldet hatten
        d["ohne_knoten"] = json.loads(st.ohne_knoten_json)
    bs = bedingungen.bausteine(d)
    d["bedingungen"] = {"bausteine": bs, "hash": bedingungen.hash_von(bs)}
    return d


def paket(db: Session, e, t=None) -> dict | None:
    """Aktuelles signiertes Paket {inhalt, sig} eines eigenen federationsweiten Events; neue Fassung bei geaendertem
    Inhalt (Aufrufer committet). None = nicht federationsweit."""
    from .kanon import text
    st = einstellung(db, e.id)
    if not st or not st.fed_weit or not getattr(e, "global_event", False):
        return None
    t = t or db.get(models.Team, e.team_id)
    d = inhalt(db, e, t, st)
    h = hashlib.sha256(text(d).encode()).hexdigest()
    if h != st.paket_hash or not st.paket_json:
        st.fassung = int(st.fassung or 0) + 1
        st.paket_hash = h
        roh = text({**d, "fassung": st.fassung, "signiert": _iso(_jetzt())})
        st.paket_json = json.dumps({"inhalt": roh, "sig": base64.b64encode(konfig.privat().sign(roh.encode())).decode()})
        db.add(st)
    return json.loads(st.paket_json)


def paket_lesen(p: dict | None) -> dict | None:
    """Inhalt eines Pakets OHNE Pruefung (nur fuer eigene, gespeicherte)."""
    try:
        d = json.loads(p["inhalt"])
        d.pop("kanon", None)
        return d
    except Exception:  # noqa: BLE001
        return None


def paket_pruefen(db: Session, gastgeber: str, p: dict | None) -> dict | None:
    """Inhalt eines fremden Pakets, geprueft gegen den SELBST geholten Schluessel des Gastgebers — oder None."""
    from .events import gastgeber_schluessel
    from .kanon import pruef_marke
    if not isinstance(p, dict) or not p.get("inhalt") or not p.get("sig"):
        return None
    k = gastgeber_schluessel(db, gastgeber)
    if not k:
        return None
    try:
        konfig.lade_oeffentlich(k).verify(base64.b64decode(p["sig"]), str(p["inhalt"]).encode())
    except Exception:  # noqa: BLE001
        return None
    if not pruef_marke(str(p["inhalt"])):
        return None
    d = json.loads(p["inhalt"])
    if d.get("art") != "event_paket" or str(d.get("gastgeber") or "").lower() != gastgeber:
        return None
    return d


def paket_einspielen(db: Session, gastgeber: str, p: dict | None) -> bool:
    """Empfaenger: gepruefte, HOEHERE Fassung speichern. True = gespeichert."""
    d = paket_pruefen(db, gastgeber, p)
    if d is None:
        return False
    eid, fassung = int(d.get("event_id") or 0), int(d.get("fassung") or 0)
    alt = db.get(FedFremdEventPaket, (gastgeber, eid))
    if alt is not None and alt.fassung >= fassung:
        return False
    if alt is None:
        alt = FedFremdEventPaket(gastgeber=gastgeber, event_id=eid)
        db.add(alt)
    alt.fassung = fassung
    alt.paket_hash = str((d.get("bedingungen") or {}).get("hash") or "")[:64]
    alt.paket_json = json.dumps(p)
    alt.at = _jetzt()
    db.flush()                  # ohne Autoflush findet db.get die neue Zeile sonst nicht
    return True


def paket_fuer(db: Session, gastgeber: str, event_id: int) -> dict | None:
    """Paket-Inhalt fuer die Event-Seite hier: eigenes Event frisch, fremdes aus der gespeicherten Fassung."""
    gastgeber = gastgeber.lower()
    if gastgeber == konfig.instanz():
        e = db.get(models.TeamEvent, event_id)
        if e is None or e.geloescht_am is not None:
            return None
        p = paket(db, e)
        if p is not None:
            db.commit()
        return paket_lesen(p)
    alt = db.get(FedFremdEventPaket, (gastgeber, int(event_id)))
    return paket_lesen(json.loads(alt.paket_json)) if alt else None


# ------------------------------------------------------------------ Teilnahme (Fahrer, auf seiner Heimat)
def _letzte(db: Session, uid: int, gastgeber: str, event_id: int) -> FedEventTeilnahme | None:
    return (db.query(FedEventTeilnahme).filter_by(user_id=uid, gastgeber=gastgeber, event_id=event_id)
            .order_by(FedEventTeilnahme.id.desc()).first())


def _ist_gast(db: Session, uid: int) -> bool:
    return db.query(FedFremdNutzer.id).filter(FedFremdNutzer.user_id == uid).first() is not None


def reichweite(db: Session, u, gastgeber: str, d: dict | None = None) -> bool:
    """Erreichen die Daten dieses Fahrers den Gastgeber? Eigener Knoten; Gastgeber mit Versiegel-Schluessel im Paket
    (das Paket kam ueber Stufe-2-Verbindungen, die Event-Daten gehen denselben Weg zurueck, event_daten.py); aeltere
    Gastgeber: direkter Partner oder netzweit (3.4)."""
    from .relay2 import zustimmung
    if gastgeber == konfig.instanz():
        return True
    from .event_daten import versiegelung
    if versiegelung(d):
        return True
    p = db.query(FedPartner).filter_by(instanz=gastgeber, aktiv=True).first()
    if p is not None and not p.nur_relay:
        return True
    return zustimmung(u) is True


def _knoten(db: Session) -> list[str]:
    return sorted({konfig.instanz()} | {p.instanz for p in db.query(FedPartner).filter_by(aktiv=True)})


def _endgueltig(d: dict) -> bool:
    """Endgueltig laut Paket ODER Ende + Wartezeit vorbei (Lauf 8: die neue Fassung mit `endgueltig_am` kommt bei der
    Heimat bis zu einen Abruf-Takt spaeter an — Abmelden in dieser Luecke liesse den Fahrer „abgemeldet" sehen, obwohl
    der Gastgeber ihn schon eingefroren hat)."""
    if d.get("endgueltig_am"):
        return True
    try:
        ende = datetime.fromisoformat(str(d.get("ende")).replace("Z", "+00:00"))
        grace_ = int((d.get("einstellungen") or {}).get("grace_min") or GRACE_STANDARD)
        return _jetzt() >= ende + timedelta(minutes=grace_)
    except (TypeError, ValueError):
        return False


def stand(db: Session, u, gastgeber: str, event_id: int) -> dict:
    from .relay2 import zustimmung
    gastgeber = gastgeber.lower()
    d = paket_fuer(db, gastgeber, event_id)
    if d is None or not (d.get("einstellungen") or {}).get("fed_weit"):
        if d is None and _nur_ansehen(db, gastgeber, event_id):
            return {"fed_weit": True, "nur_ansehen": True, "gastgeber": gastgeber, "event_id": event_id}
        return {"fed_weit": False}
    letzte = _letzte(db, u.id, gastgeber, event_id)
    bs = (d.get("bedingungen") or {}).get("bausteine") or []
    return {"fed_weit": True, "gastgeber": gastgeber, "event_id": event_id, "fassung": d.get("fassung"),
            "titel": d.get("titel"), "start": d.get("start"), "ende": d.get("ende"),
            "endgueltig_am": d.get("endgueltig_am"), "endgueltig": _endgueltig(d),
            "grace_min": (d.get("einstellungen") or {}).get("grace_min"),
            "bausteine": bedingungen.anzeige(bs, _knoten(db)), "hash": (d.get("bedingungen") or {}).get("hash"),
            "teilnahme": letzte.wert if letzte else None, "seit": _iso(letzte.zeit) if letzte else None,
            # Stufe 2 netzweit (Jan 01.12.2026): ab dem Start automatisch dabei, solange nicht abgemeldet
            "automatisch": auto_berechtigt(db, u, d), "auto_eingetragen": bool(letzte and _war_auto(db, u.id, gastgeber, event_id)),
            # macht mit, aber unter einer aelteren Fassung der Bedingungen -> neu bestaetigen (z. B. Event-Daten fehlen sonst)
            "neu_bestaetigen": bool(letzte and letzte.wert == "an" and letzte.paket_hash != (d.get("bedingungen") or {}).get("hash")),
            "gast": _ist_gast(db, u.id), "reichweite": reichweite(db, u, gastgeber, d), "netzweit": zustimmung(u) is True,
            # Endgueltigkeit je Knoten (21.11.2026): eigenes Event wartet noch auf … / abgeschlossen ohne …
            "wartet_auf": _wartet_namen(db, gastgeber, event_id), "ohne_knoten": d.get("ohne_knoten") or []}


def _nur_ansehen(db: Session, gastgeber: str, event_id: int) -> bool:
    """Federationsweites Event eines anderen Gastgebers, das hier nur ueber Stufe-1-Verbindungen ankam (27.11.2026):
    anzeigen ja, mitmachen nein."""
    from .modelle import FedFremdEvent
    if gastgeber == konfig.instanz():
        return False
    for (dj,) in db.query(FedFremdEvent.daten_json).filter(FedFremdEvent.gastgeber == gastgeber,
                                                           FedFremdEvent.event_id == int(event_id)):
        try:
            if json.loads(dj or "{}").get("paket"):
                return True
        except ValueError:
            continue
    return False


def _wartet_namen(db: Session, gastgeber: str, event_id: int) -> list[str]:
    if gastgeber != konfig.instanz():
        return []                              # fremde Events: das weiss nur der Gastgeber
    e = db.get(models.TeamEvent, event_id)
    if e is None or e.eingefroren_am is not None or _aware(e.ende) > _jetzt():
        return []
    return [x["instanz"] for x in wartet_auf(db, e)]


# „ab" ohne eigene Entscheidung des Fahrers (01.12.2026, Rest Runde 1): auto_beenden (Stufe 2 netzweit zurueck) und
# relay2.netzweit_folgen (Widerruf „netzweit") melden ab — das ist keine Absage fuer DIESES Event. Ein spaeteres erneutes
# Stufe-2-Ja traegt solche Events wieder automatisch ein; nur eine eigene Absage haftet (Jan 01.12.2026: „Absage haftet").
# Erkennbar am Register-Eintrag „widerrufen" mit einem dieser Gruende (FedEventTeilnahme hat kein Feld dafuer).
AB_GRUND_AUTO = "details_netzweit beendet"
AB_GRUND_NETZWEIT = "netzweit widerrufen"
AB_OHNE_FAHRER = (AB_GRUND_AUTO, AB_GRUND_NETZWEIT)


def _ab_ohne_fahrer(db: Session, uid: int, gastgeber: str, event_id: int) -> bool:
    """Steht die Teilnahme auf „ab", weil das System abgemeldet hat (nicht der Fahrer selbst)?"""
    from .register import letzter
    r = letzter(db, uid, f"event:{gastgeber}:{event_id}")
    if r is None or r.wert != "widerrufen" or not r.details_json:
        return False
    try:
        return json.loads(r.details_json).get("grund") in AB_OHNE_FAHRER
    except ValueError:
        return False


def setzen(db: Session, u, gastgeber: str, event_id: int, an: bool, hash_gesehen: str | None = None,
           mit_netzweit: bool = False, weg: str = "web", extra: dict | None = None, grund: str | None = None) -> dict:
    """`mit_netzweit` (Jan, 28.11.2026: „muss einander inkludieren, mit einem einzigen klick"): der Klick auf „Mitmachen"
    erteilt zugleich „netzweit" (der Satz daneben sagt es) — kein zweiter Dialog. Dabei gelten Jugendsperre und 1-h-Sperre
    wie bei /api/fed/global (01.12.2026, Review A2). `extra` (01.12.2026, REST): zusaetzliche Angaben fuer das Register
    (Anbieter, Zeitpunkt beim Anbieter). `grund` (nur „ab"): AB_GRUND_NETZWEIT, wenn nicht der Fahrer abmeldet
    (relay2.netzweit_folgen); sonst ist es seine eigene Absage."""
    gastgeber = gastgeber.lower()
    if not konfig.aktiv():
        raise HTTPException(404, "Not Found")
    if _ist_gast(db, u.id):
        raise HTTPException(403, "gast_heimat")            # Gaeste machen auf ihrer Heimat mit
    if an:
        from .jugend import sperre
        # AUFTRAG-5 E5; seit 01.12.2026 (Review B1) auch beim eigenen Event: seine Bestenliste geht an alle Partner
        sperre(u)
    d = paket_fuer(db, gastgeber, event_id)
    if d is None or not (d.get("einstellungen") or {}).get("fed_weit"):
        raise HTTPException(404, "Not Found")
    endgueltig = _endgueltig(d)
    if gastgeber == konfig.instanz():
        e = db.get(models.TeamEvent, event_id)
        endgueltig = endgueltig or (e is not None and e.eingefroren_am is not None)
    if endgueltig:
        raise HTTPException(409, "fed_event_endgueltig")
    if an:
        from .jugend import hat_ja
        if not hat_ja(u) and mit_netzweit:
            # 01.12.2026 (Review A2): vorher ohne beide Sperren — unter 16 stand man so in der Bestenliste eines eigenen
            # federationsweiten Events (geht an alle Partner), und das Hin und Her nach einem Widerruf war ungebremst
            from .jugend import sperre as _jung
            from .register import neu_ja_pruefen
            from .relay2 import zustimmung_setzen
            _jung(u)
            neu_ja_pruefen(db, u.id, "netzweit")
            zustimmung_setzen(db, u, True, weg=weg, details={"grund": f"event:{gastgeber}:{event_id}", **(extra or {})})
            db.refresh(u)                            # Register „netzweit" (eigener Eintrag), committet selbst
        if not hat_ja(u):
            # Jan 21.11.2026: federationsweite Events nur mit „Ja, ich nehme an den weltweiten Ranglisten teil" — die
            # Web-Seite zeigt dann den Consent-Dialog (dieselbe Ansicht wie beim Login und in den Einstellungen)
            raise HTTPException(409, "ja_noetig")
    h = (d.get("bedingungen") or {}).get("hash")
    if an:
        if hash_gesehen and hash_gesehen != h:
            raise HTTPException(409, "bedingungen_geaendert")   # Dialog zeigte eine aeltere Fassung
        if not reichweite(db, u, gastgeber, d):
            raise HTTPException(409, "netzweit_noetig")
    letzte = _letzte(db, u.id, gastgeber, event_id)
    wert = "an" if an else "ab"
    # „Nicht mitmachen" ohne Vorgeschichte wird immer gemerkt (01.12.2026, Review A3): vorher nur, wenn der Fahrer schon
    # Stufe 2 netzweit hatte — wer auf Stufe 1 absagte und spaeter Stufe 2 einschaltete, wurde automatisch eingetragen.
    # Neu bestaetigen (21.11.2026, AUFTRAG-2 Abschnitt 9 „Hinweis im Dialog fehlt noch"): wer schon mitmacht, aber einer
    # aelteren Fassung der Bedingungen zugestimmt hat (z. B. vor dem Baustein `daten`), bestaetigt neu — eigener Eintrag
    # 01.12.2026: steht „ab" nur, weil das System abgemeldet hat (auto_beenden/netzweit_folgen), und sagt der Fahrer jetzt
    # selbst „Nicht mitmachen", wird das als EIGENE Absage festgehalten (sonst truege ihn ein spaeteres Stufe-2-Ja wieder ein)
    selbst_ab = not an and grund is None and letzte is not None and letzte.wert == "ab" and _ab_ohne_fahrer(db, u.id, gastgeber, event_id)
    if letzte is None or letzte.wert != wert or (an and letzte.paket_hash != h) or selbst_ab:
        db.add(FedEventTeilnahme(user_id=u.id, gastgeber=gastgeber, event_id=event_id, wert=wert, zeit=_jetzt(),
                                 paket_hash=h, fassung=int(d.get("fassung") or 0)))
        from .register import eintragen                 # AUFTRAG-4: auch im gemeinsamen Register
        from .event_daten import BAUSTEIN, mit_daten
        ab_details = {"grund": grund} if grund else ({"grund": "selbst"} if selbst_ab else None)
        eintragen(db, u.id, f"event:{gastgeber}:{event_id}", "erteilt" if an else "widerrufen",
                  {"bedingungen_hash": h, "paket_fassung": int(d.get("fassung") or 0),
                   **({BAUSTEIN: True} if mit_daten(d) else {}), **(extra or {})} if an else ({**(ab_details or {}), **(extra or {})} or None), weg=weg)
        db.commit()
        _cache_leeren()
    return stand(db, u, gastgeber, event_id)


# ------------------------------------------------------------------ Automatisch dabei mit Stufe 2 netzweit (01.12.2026)
# Jan, 01.12.2026: „lvl 2 sollte auch 'events' beinhalten … nimmt man dann automatisch auch an allen globalen events teil
# wenn man das angewaehlt hat? … damit man nicht immer haendisch an jedem event teilnehmen muss … wenn ich mit lvl1
# trotzdem per consent an einzelnen teilnehmen kann ist das doch der logische automatismus". Die Event-Daten (Laeufe,
# Karte) sind im Kern Stufe-2-Daten; wer sie netzweit freigibt, macht bei allen federationsweiten Events mit:
#   * eingetragen ab dem Start (vorher bleiben die Einstellungen des Gastgebers aenderbar, gesperrt() zaehlt Teilnahmen)
#     bis zum endgueltigen Abschluss — als normaler Eintrag in fed_event_teilnahme + Register mit {"automatisch": true};
#   * nie, wenn der Fahrer fuer dieses Event schon selbst entschieden hat (auch „ab" vor dem Start) oder das Event
#     einen Zusatz des Veranstalters hat (unbekannte Bedingungen nur mit eigenem Klick); ein „ab" durch auto_beenden bzw.
#     netzweit_folgen ist keine eigene Entscheidung (01.12.2026, s. _ab_ohne_fahrer);
#   * Stufe 2 netzweit zurueck auf Stufe 1: automatische Eintraege laufender Events enden (auto_beenden), eigene bleiben.
def _hat_zusatz(d: dict) -> bool:
    return any(b.get("schluessel") == "zusatz" for b in (d.get("bedingungen") or {}).get("bausteine") or [])


def auto_berechtigt(db: Session, u, d: dict | None) -> bool:
    """Gilt fuer diesen Fahrer und dieses Event die automatische Teilnahme (Stufe 2 netzweit, kein Zusatz)?"""
    from .details_netz import zustimmung as dn
    from .relay2 import zustimmung as z1
    if u is None or d is None or not (d.get("einstellungen") or {}).get("fed_weit") or _hat_zusatz(d):
        return False
    return bool(dn(u)) and z1(u) is True


def _war_auto(db: Session, uid: int, gastgeber: str, event_id: int) -> bool:
    from .register import letzter
    r = letzter(db, uid, f"event:{gastgeber}:{event_id}")
    try:
        return bool(r and r.wert == "erteilt" and r.details_json and json.loads(r.details_json).get("automatisch"))
    except ValueError:
        return False


def _laufende_pakete(db: Session) -> list[tuple[str, int, dict]]:
    """Federationsweite Events (eigene + empfangene Pakete), die begonnen haben und noch nicht endgueltig sind."""
    from .. import teams as T
    jetzt, ich, out = _jetzt(), konfig.instanz(), []
    for st in db.query(FedEventEinstellung).filter(FedEventEinstellung.fed_weit.is_(True)):
        e = db.get(models.TeamEvent, st.event_id)
        if (e is None or e.geloescht_am is not None or e.eingefroren_am is not None or not getattr(e, "global_event", False)
                or _aware(e.start) > jetzt or (e.team_id != T.offizielles_team_id(db) and not T.ist_promoted(e))):
            continue
        d = paket_fuer(db, ich, e.id)
        if d is not None and not _endgueltig(d):
            out.append((ich, e.id, d))
    for alt in db.query(FedFremdEventPaket):
        d = paket_lesen(json.loads(alt.paket_json))
        if d is None or _endgueltig(d) or not (d.get("einstellungen") or {}).get("fed_weit"):
            continue
        try:
            if datetime.fromisoformat(str(d.get("start")).replace("Z", "+00:00")) > jetzt:
                continue
        except (TypeError, ValueError):
            continue
        out.append((alt.gastgeber, alt.event_id, d))
    return out


def _auto_eintragen(db: Session, u, g: str, eid: int, d: dict) -> None:
    from .event_daten import BAUSTEIN, mit_daten
    from .register import eintragen
    h = (d.get("bedingungen") or {}).get("hash")
    db.add(FedEventTeilnahme(user_id=u.id, gastgeber=g, event_id=eid, wert="an", zeit=_jetzt(), paket_hash=h,
                             fassung=int(d.get("fassung") or 0)))
    eintragen(db, u.id, f"event:{g}:{eid}", "erteilt",
              {"bedingungen_hash": h, "paket_fassung": int(d.get("fassung") or 0), "automatisch": True,
               "grund": "details_netzweit", **({BAUSTEIN: True} if mit_daten(d) else {})})


def auto_teilnahmen(db: Session, nur: set[int] | None = None) -> int:
    """Fahrer mit Stufe 2 netzweit bei laufenden federationsweiten Events eintragen (Abgleich-Takt; nach dem Ja sofort
    fuer diesen Fahrer). Gibt die Zahl neuer Eintraege zurueck."""
    if not konfig.aktiv():
        return 0
    from .details_netz import nutzer_ids
    uids = nutzer_ids(db)                                   # ohne Jugend/Widerspruch, mit Stufe 1 netzweit
    if nur is not None:
        uids &= nur
    if not uids:
        return 0
    uids -= {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    nutzer = {u.id: u for u in db.query(models.User).filter(models.User.id.in_(uids)) if not u.blocked}
    n = 0
    for g, eid, d in _laufende_pakete(db):
        if _hat_zusatz(d):
            continue
        h = (d.get("bedingungen") or {}).get("hash")
        letzte: dict[int, FedEventTeilnahme] = {}
        for t in (db.query(FedEventTeilnahme).filter_by(gastgeber=g, event_id=eid)
                  .filter(FedEventTeilnahme.user_id.in_(list(nutzer))).order_by(FedEventTeilnahme.id)):
            letzte[t.user_id] = t
        for uid, u in nutzer.items():
            t = letzte.get(uid)
            if t is not None and not (t.wert == "an" and t.paket_hash != h and _war_auto(db, uid, g, eid)) \
                    and not (t.wert == "ab" and _ab_ohne_fahrer(db, uid, g, eid)):
                continue                                    # selbst entschieden bzw. schon dabei
            # (01.12.2026: „ab" durch auto_beenden/netzweit_folgen ist keine Absage — wieder Stufe 2 = wieder dabei)
            if not reichweite(db, u, g, d):
                continue
            _auto_eintragen(db, u, g, eid, d)
            n += 1
    if n:
        db.commit()
        _cache_leeren()
    return n


def auto_beenden(db: Session, u, weg: str = "web") -> int:
    """Stufe 2 netzweit beendet: automatische Teilnahmen an noch nicht endgueltigen Events enden. Aufrufer committet."""
    from .register import eintragen
    n = 0
    for g, eid in aktive_eigene_teilnahmen(db, u.id):
        if not _war_auto(db, u.id, g, eid):
            continue
        d = paket_fuer(db, g, eid)
        if d is None or _endgueltig(d):
            continue
        db.add(FedEventTeilnahme(user_id=u.id, gastgeber=g, event_id=eid, wert="ab", zeit=_jetzt(),
                                 paket_hash=(d.get("bedingungen") or {}).get("hash"), fassung=int(d.get("fassung") or 0)))
        eintragen(db, u.id, f"event:{g}:{eid}", "widerrufen", {"grund": AB_GRUND_AUTO}, weg=weg)
        n += 1
    if n:
        _cache_leeren()
    return n


def aktive_eigene_teilnahmen(db: Session, uid: int) -> list[tuple[str, int]]:
    """(Gastgeber, Event) mit aktueller Teilnahme „an" dieses Fahrers."""
    letzte: dict[tuple[str, int], FedEventTeilnahme] = {}
    for t in db.query(FedEventTeilnahme).filter_by(user_id=uid).order_by(FedEventTeilnahme.id):
        letzte[(t.gastgeber, t.event_id)] = t
    return [k for k, t in letzte.items() if t.wert == "an"]


def meine_teilnahmen(db: Session, uid: int) -> list[dict]:
    """Alle Events, bei denen dieser Fahrer gerade mitmacht (fuer die Profil-/Datenuebersicht)."""
    out = {}
    for t in db.query(FedEventTeilnahme).filter_by(user_id=uid).order_by(FedEventTeilnahme.id):
        out[(t.gastgeber, t.event_id)] = t
    return [{"gastgeber": g, "event_id": eid, "seit": _iso(t.zeit), "paket_hash": t.paket_hash}
            for (g, eid), t in out.items() if t.wert == "an"]


# ------------------------------------------------------------------ Stufe-1-Art `teilnahme`
def teilnahme_stand(db: Session) -> dict[str, dict]:
    """Aktuelle Teilnahmen eigener Fahrer an Events ANDERER Gastgeber (der eigene Knoten zaehlt direkt aus der Tabelle).
    Schluessel `<gastgeber>:<event_id>:<nutzer>`; `netzweit` wie im Beleg der Sessions (Relay-Log nur dann)."""
    from .relay2 import zustimmung
    ich = konfig.instanz()
    letzte: dict[tuple, FedEventTeilnahme] = {}
    for t in db.query(FedEventTeilnahme).filter(FedEventTeilnahme.gastgeber != ich).order_by(FedEventTeilnahme.id):
        letzte[(t.gastgeber, t.event_id, t.user_id)] = t
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1)
    gaeste = {uid for (uid,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))} | jung_ids(db)
    nutzer = {}
    out = {}
    for (g, eid, uid), t in letzte.items():
        if t.wert != "an" or uid in gaeste:
            continue
        if uid not in nutzer:
            nutzer[uid] = db.get(models.User, uid)
        u = nutzer[uid]
        if u is None or u.blocked:
            continue
        fk = kennung.fahrer(uid)                  # Protokoll 9
        out[f"{g}:{eid}:{fk}"] = {"gastgeber": g, "event": int(eid), "nutzer": fk, "seit": _iso(t.zeit),
                                   "paket_hash": t.paket_hash, "netzweit": zustimmung(u) is True}
    return out


def teilnahme_einspielen(db: Session, p: FedPartner, k: str, d: dict | None) -> None:
    """Partner: `teilnahme` bzw. `loeschung_teilnahme` (d None). Nur mit gueltigem Beleg der Heimat (stufe1.beleg_art)."""
    from .stufe1 import beleg_pruefen
    alt = db.query(FedFremdTeilnahme).filter_by(partner_id=p.id, schluessel=k[:300]).first()
    if d is None:
        if alt is not None:
            db.delete(alt)
            _cache_leeren()
        return
    b = beleg_pruefen((d or {}).get("beleg"), p.schluessel)
    if b is None or b.get("heimat") != p.instanz or b.get("art") != "teilnahme" or b.get("schluessel") != k:
        log.warning("Federation: Teilnahme %s von %s mit ungueltigem Beleg — ignoriert", k, p.instanz)
        return
    try:
        g, eid, nutzer = str(b["gastgeber"]).lower()[:253], int(b["event"]), str(b["nutzer"])[:40]
    except (KeyError, TypeError, ValueError):
        return
    if k != f"{g}:{eid}:{nutzer}":
        return
    if alt is None:
        alt = FedFremdTeilnahme(partner_id=p.id, schluessel=k[:300])
        db.add(alt)
    alt.gastgeber, alt.event_id, alt.remote_user = g, eid, nutzer
    try:
        alt.seit = datetime.fromisoformat(str(b.get("seit")).replace("Z", "+00:00")) if b.get("seit") else None
    except ValueError:
        alt.seit = None
    alt.paket_hash = (str(b.get("paket_hash") or "")[:64]) or None
    alt.daten_json = json.dumps(d)
    alt.at = _jetzt()
    _cache_leeren()


# ------------------------------------------------------------------ Gastgeber: wer zaehlt
def teilnehmer_fuer(db: Session, e) -> FedTeilnehmer | None:
    """Teilnehmer eines federationsweiten Events des EIGENEN Knotens; None = nicht federationsweit (dann gilt ALLE,
    also knoten-global ohne Partner-Fahrer)."""
    if not ist_fed_weit(db, e):
        return None
    ich = konfig.instanz()
    letzte: dict[int, FedEventTeilnahme] = {}
    for t in db.query(FedEventTeilnahme).filter_by(gastgeber=ich, event_id=e.id).order_by(FedEventTeilnahme.id):
        letzte[t.user_id] = t
    eigene = [uid for uid, t in letzte.items() if t.wert == "an"]
    if eigene:
        gesperrt_ = {u for (u,) in db.query(models.User.id).filter(models.User.id.in_(eigene), models.User.blocked.is_(True))}
        # 01.12.2026 (Review B1, Jan: „federationsweite immer; nur Eingewilligte nehmen teil"): eigene Fahrer zaehlen nur
        # mit Einwilligung (Stufe >= 1) und nie unter 16 — die Bestenliste geht an alle Partner. Vorher genuegte ein
        # Eintrag „an" (unter 16 kam so ueber das eigene Event hinein, ein spaeterer Widerruf ohne Folgen blieb drin).
        from .jugend import hat_ja, ist_jung
        gesperrt_ |= {u.id for u in db.query(models.User).filter(models.User.id.in_(eigene)) if ist_jung(u) or not hat_ja(u)}
        eigene = [u for u in eigene if u not in gesperrt_]
    # Partner-Fahrer zaehlen nur mit Event-Daten (event_daten.py, 20.11.2026): ihre Heimat schickt versiegelt alles, was die
    # Wertung braucht, ueber Stufe-2-Verbindungen — gleich, ob sie direkter Partner ist oder weiter weg liegt. Die
    # Stufe-1-Art `teilnahme` zaehlt dafuer nicht mehr (Jan: „alle lvl2 verbindungen sollten alle gleich behandeln").
    from . import event_daten
    fremde = [(None, n, n.paket_hash) for n in event_daten.teilnehmer(db, e.id)]
    return FedTeilnehmer(sorted(eigene), fremde, e.id)


def teilnehmer_anzahl(db: Session, event_id: int) -> int:
    e = db.get(models.TeamEvent, event_id)
    x = teilnehmer_fuer(db, e) if e is not None else None
    return (len(x) + len(x.fremde)) if x is not None else 0


# ------------------------------------------------------------------ Abschluss
def status(db: Session, e) -> str | None:
    """laeuft | kommend | vorlaeufig | endgueltig — nur fuer federationsweite Events."""
    if not ist_fed_weit(db, e):
        return None
    if e.eingefroren_am is not None:
        return "endgueltig"
    j = _jetzt()
    if j < _aware(e.start):
        return "kommend"
    if j < _aware(e.ende):
        return "laeuft"
    return "vorlaeufig"


def wartet_auf(db: Session, e) -> list[dict]:
    """Knoten mit Teilnehmern (Stufe-1-Teilnahme oder Event-Daten) an diesem eigenen federationsweiten Event, die noch nicht bis Event-Ende gemeldet haben
    (FedPartner.stand_bis < Ende; nie gemeldet = wartet). Leer, wenn alle da sind oder der Veranstalter ohne sie
    abgeschlossen hat (AUFTRAG-2 Abschnitt 9, gebaut 21.11.2026). Gezaehlt wird der Partner, ueber den die Teilnahme kam
    (bei weitergereichten Teilnahmen der Weiterreicher — dessen Stand deckt nur seine eigenen Aenderungen, bekannte Grenze)."""
    st = einstellung(db, e.id)
    if not st or not st.fed_weit or st.abschluss_erzwungen_am is not None:
        return []
    ende = _aware(e.ende)
    pids = {pid for (pid,) in db.query(FedFremdTeilnahme.partner_id)
            .filter_by(gastgeber=konfig.instanz(), event_id=e.id).distinct()}
    # 01.12.2026 (Audit B-L4b, audit-einwilligung-event.md): auch auf Knoten warten, von denen schon Event-Daten fuer DIESES
    # Event angekommen sind — gezaehlt wird aus den Event-Daten (bestenlisten), die Stufe-1-`teilnahme` kann spaeter oder
    # auf anderem Weg (Relay) kommen. Vorher wurde „endgueltig", ohne einen solchen Knoten abzuwarten.
    from .event_daten import FedEventDaten
    pids |= {pid for (pid,) in db.query(FedEventDaten.partner_id).filter_by(event_id=e.id).distinct()}
    if not pids:
        return []
    from .modelle import FedPartner
    out = []
    for p in db.query(FedPartner).filter(FedPartner.id.in_(pids), FedPartner.aktiv.is_(True)):
        sb = _aware(p.stand_bis) if p.stand_bis else None
        if sb is None or sb < ende:
            out.append({"instanz": p.instanz, "stand_bis": _iso(sb) if sb else None})
    return sorted(out, key=lambda x: x["instanz"])


def ohne_abschliessen(db: Session, e, admin_id: int) -> dict:
    """Veranstalter: abschliessen, obwohl Knoten fehlen — vermerkt, welche. Friert ein, wenn die Wartezeit vorbei ist."""
    st = einstellung(db, e.id)
    if not st or not st.fed_weit:
        raise HTTPException(404, "Not Found")
    if e.eingefroren_am is not None:
        raise HTTPException(409, "event_eingefroren")
    fehlen = wartet_auf(db, e)
    st.ohne_knoten_json = json.dumps([x["instanz"] for x in fehlen])
    st.abschluss_erzwungen_am = _jetzt()
    db.add(st)
    db.flush()
    from .. import teams as T
    eingefroren = T.event_einfrieren(db, e)
    db.commit()
    log.warning("Federation: Event %s ohne %s abgeschlossen (Admin %s, eingefroren: %s)", e.id, st.ohne_knoten_json, admin_id, eingefroren)
    return {"eingefroren": eingefroren, "ohne_knoten": json.loads(st.ohne_knoten_json)}


def nach_einfrieren(db: Session, e) -> None:
    """Gerade eingefroren: endgueltig_am setzen und das Paket als neue Fassung signieren."""
    st = einstellung(db, e.id)
    if not st or not st.fed_weit:
        return
    st.endgueltig_am = _aware(e.eingefroren_am) or _jetzt()
    db.add(st)
    paket(db, e)


def event_out_dazu(db: Session, e, out: dict) -> None:
    """Felder fuer die Event-Seite (lokal und im Event an die Partner)."""
    if not ist_fed_weit(db, e):
        return
    st = einstellung(db, e.id)
    g = grace(db, e)
    out["fed_weit"] = True
    out["fed_status"] = status(db, e)
    out["grace_min"] = int(st.grace_min)
    out["einfrieren_am"] = (_aware(e.ende) + g).isoformat()
    out["endgueltig_am"] = _iso(st.endgueltig_am)
    # Endgueltigkeit je Knoten (21.11.2026): nach der Wartezeit noch offen wegen …, bzw. abgeschlossen ohne …
    out["wartet_auf"] = [x["instanz"] for x in wartet_auf(db, e)] if e.eingefroren_am is None else []
    out["ohne_knoten"] = json.loads(st.ohne_knoten_json) if st.ohne_knoten_json else []
    out["fassung"] = int(st.fassung or 0)
    out["gastgeber"] = konfig.instanz()


# ------------------------------------------------------------------ Kontoloeschung nach dem Abschluss (3.8)
def _platzhalter(z: dict, name_bleibt: bool, n: int) -> dict:
    """Zeile eines geloeschten Kontos im endgueltigen Ergebnis: Name, Land, Klasse, Wert und Belege bleiben (die Belege,
    damit jeder Knoten die Zeile weiter pruefen kann); Bild und Verweise auf Konto/Session fallen weg."""
    z = dict(z)
    if not name_bleibt:
        z["name"] = "—"                  # sprachneutral fuer alle Anzeigen; das Web zeigt bei `geloescht` den Text dazu
        z["initialen"] = "—"
        z["geloescht"] = GELOESCHT
    for f in ("avatar_url", "session_id", "session_uuid", "extern_url", "lauf", "user_id"):
        z.pop(f, None)
    z["user_id"] = None
    z["fed_key"] = f"geloescht:{n}"
    return z


def _ergebnisse_ersetzen(db: Session, passt) -> int:
    """In allen eingefrorenen federationsweiten Events des eigenen Knotens die Zeilen, auf die `passt` zutrifft,
    durch Platzhalter ersetzen; danach neue Paket-Fassung. Gibt die Zahl geaenderter Events zurueck."""
    n_ev = 0
    for st in db.query(FedEventEinstellung).filter(FedEventEinstellung.fed_weit.is_(True)):
        e = db.get(models.TeamEvent, st.event_id)
        if e is None or not e.ergebnis_json:
            continue
        tafeln = json.loads(e.ergebnis_json)
        geaendert = False
        for tf in tafeln:
            neu = []
            for z in tf.get("zeilen") or []:
                if passt(z):
                    geaendert = True
                    z = _platzhalter(z, True, len(neu) + 1000 * (tafeln.index(tf) + 1))
                neu.append(z)
            tf["zeilen"] = neu
        if geaendert:
            e.ergebnis_json = json.dumps(tafeln)
            db.flush()
            paket(db, e)
            n_ev += 1
    return n_ev


def konto_weg_lokal(db: Session, uid: int) -> None:
    """VOR teams.vor_konto_loeschen (die danach alle Zeilen mit dieser user_id entfernt): in endgueltigen
    federationsweiten Ergebnissen Platzhalter statt Entfernen. Teilnahmen dieses Kontos verschwinden (vor dem Abschluss
    wirkt die Loeschung wie eine Abmeldung; die Loeschmarke `loeschung_teilnahme` geht mit dem naechsten Abgleich raus)."""
    if not konfig.aktiv():
        return
    _ergebnisse_ersetzen(db, lambda z: z.get("user_id") == uid)
    db.query(FedEventTeilnahme).filter_by(user_id=uid).delete()
    _cache_leeren()


def konto_weg_fremd(db: Session, p: FedPartner, remote_id: str) -> None:
    """Konto bei der Heimat geloescht (loeschung_konto): Platzhalter fuer Zeilen dieses Partner-Fahrers, Teilnahmen weg."""
    key = f"fed:{p.id}:{remote_id}"
    _ergebnisse_ersetzen(db, lambda z: z.get("fed_key") == key)
    db.query(FedFremdTeilnahme).filter_by(partner_id=p.id, remote_user=str(remote_id)).delete()
    from .event_daten import FedEventDaten     # Event-Daten beim Gastgeber: weg (das Ergebnis traegt den Platzhalter)
    db.query(FedEventDaten).filter_by(partner_id=p.id, remote_user=str(remote_id)).delete()
    _cache_leeren()


# ------------------------------------------------------------------ Teams (3.6)
def team_angenommen(db: Session, team_id: int) -> bool:
    b = db.query(FedTeamBedingung).filter_by(team_id=team_id).order_by(FedTeamBedingung.id.desc()).first()
    return bool(b and b.wert == "an")


def team_bedingung_stand(db: Session, team_id: int) -> dict:
    b = db.query(FedTeamBedingung).filter_by(team_id=team_id).order_by(FedTeamBedingung.id.desc()).first()
    return {"angenommen": bool(b and b.wert == "an"), "seit": _iso(b.zeit) if b else None,
            "fassung": TEAM_BEDINGUNG_FASSUNG, "angenommen_fassung": b.fassung if b else None}


def team_bedingung_setzen(db: Session, team_id: int, uid: int, an: bool) -> dict:
    b = db.query(FedTeamBedingung).filter_by(team_id=team_id).order_by(FedTeamBedingung.id.desc()).first()
    alte_fassung = bool(an and b is not None and b.wert == "an" and (b.fassung or 1) < TEAM_BEDINGUNG_FASSUNG)
    if team_angenommen(db, team_id) != bool(an) or alte_fassung:      # neue Fassung: erneut annehmen
        db.add(FedTeamBedingung(team_id=team_id, angenommen_von=uid, wert="an" if an else "ab", zeit=_jetzt(),
                                fassung=TEAM_BEDINGUNG_FASSUNG))
        from .register import eintragen                 # AUFTRAG-4: Nachweis bei der Leitung
        eintragen(db, uid, f"team:{team_id}", "erteilt" if an else "widerrufen")
        if an:
            mitglied_netz_zustimmen(db, team_id, uid)   # die Leitung selbst steht damit in der Mitgliederliste
        db.commit()
        _cache_leeren()
    return team_bedingung_stand(db, team_id)


def team_netz_teams(db: Session) -> set[int]:
    """Teams, deren Leitung die Team-Bedingungen in Fassung >= 2 angenommen hat (Team im Netz, auch ohne Event)."""
    letzte: dict[int, FedTeamBedingung] = {}
    for b in db.query(FedTeamBedingung).order_by(FedTeamBedingung.id):
        letzte[b.team_id] = b
    return {t for t, b in letzte.items() if b.wert == "an" and (b.fassung or 1) >= 2}


def mitglied_netz_zustimmen(db: Session, team_id: int, uid: int, weg: str = "web", extra: dict | None = None) -> None:
    """Zustimmung eines (kuenftigen) Mitglieds: beim Beitritt im Dialog oder einmal nachtraeglich auf der Teamseite.
    Gilt nur fuer DIESE Mitgliedschaft (s. mitglied_zustimmungen); Austritt = Ende. Aufrufer committet."""
    from .register import eintragen
    # Zeit in den Details: jede Zustimmung wird angehaengt (sonst blieb nach Austritt + neuem Beitritt die alte stehen)
    eintragen(db, uid, f"{TEAM_NETZ_ART}:{team_id}", "erteilt", weg=weg,
              details={"am": _jetzt().isoformat(timespec="seconds"), **(extra or {})})


def mitglied_zustimmungen(db: Session) -> set[tuple[int, int]]:
    """(team_id, user_id) aktiver Mitglieder, deren Zustimmung zu DIESER Mitgliedschaft gehoert: gegeben hoechstens
    30 min vor der Beitritts-Zustimmung (team_mitglieder.zustimmung_am, beim Beitritt bzw. der Anfrage gesetzt) oder
    danach. Wer austritt und spaeter (etwa per App, ohne den Text) wieder beitritt, zaehlt so erst nach neuer Zustimmung."""
    from datetime import timedelta
    from .register import FedEinwilligung
    letzte: dict[tuple[int, int], FedEinwilligung] = {}
    for e in (db.query(FedEinwilligung).filter(FedEinwilligung.art.like(f"{TEAM_NETZ_ART}:%"))
              .order_by(FedEinwilligung.id)):
        try:
            letzte[(int(e.art.split(":", 1)[1]), e.user_id)] = e
        except ValueError:
            continue
    out: set[tuple[int, int]] = set()
    # Wer „netzweit" zugestimmt hat, ist einverstanden (Jan, 28.11.2026: „wenn ich global zugestimmt habe … will ich nie
    # wieder einen consent dialog sehen … dann bin ich halt dabei gem. meinen freigaben")
    from .relay2 import zustimmung
    netzweit_ids = {u.id for u in db.query(models.User).join(models.TeamMitglied, models.TeamMitglied.user_id == models.User.id)
                    .filter(models.TeamMitglied.status == "aktiv").distinct() if zustimmung(u) is True}
    for m in db.query(models.TeamMitglied).filter(models.TeamMitglied.status == "aktiv"):
        if m.user_id in netzweit_ids:
            out.add((m.team_id, m.user_id))
            continue
        e = letzte.get((m.team_id, m.user_id))
        if e is None or e.wert != "erteilt":
            continue
        ab = (m.zustimmung_am or m.seit)
        if ab is None or e.zeit >= ab - timedelta(minutes=30):
            out.add((m.team_id, m.user_id))
    return out


def angenommene_teams(db: Session) -> set[int]:
    letzte: dict[int, str] = {}
    for b in db.query(FedTeamBedingung).order_by(FedTeamBedingung.id):
        letzte[b.team_id] = b.wert
    return {t for t, w in letzte.items() if w == "an"}


def aktive_teilnehmer(db: Session) -> set[int]:
    """Eigene Fahrer, die an einem laufenden oder anstehenden (noch nicht endgueltigen) federationsweiten Event
    mitmachen — eigene Events (nicht eingefroren) und fremde (Paket ohne endgueltig_am)."""
    ich = konfig.instanz()
    letzte: dict[tuple, FedEventTeilnahme] = {}
    for t in db.query(FedEventTeilnahme).order_by(FedEventTeilnahme.id):
        letzte[(t.gastgeber, t.event_id, t.user_id)] = t
    offen_cache: dict[tuple, bool] = {}

    def offen(g: str, eid: int) -> bool:
        if (g, eid) not in offen_cache:
            if g == ich:
                e = db.get(models.TeamEvent, eid)
                offen_cache[(g, eid)] = e is not None and e.geloescht_am is None and e.eingefroren_am is None
            else:
                pk = db.get(FedFremdEventPaket, (g, eid))
                d = paket_lesen(json.loads(pk.paket_json)) if pk else None
                offen_cache[(g, eid)] = d is None or not d.get("endgueltig_am")
        return offen_cache[(g, eid)]
    return {uid for (g, eid, uid), t in letzte.items() if t.wert == "an" and offen(g, eid)}


def zuordnung_filtern(db: Session, z: dict, event_id: int | None) -> dict:
    """Team-Zuordnung eines federationsweiten Events: lokale Teams nur, wenn sie die Team-Bedingungen angenommen haben
    (Partner-Teams reisen ohnehin nur dann, s. stufe1.teams_stand). Mitglieder nicht angenommener Teams zaehlen einzeln."""
    if event_id is None or not konfig.aktiv():
        return z
    e = db.get(models.TeamEvent, event_id)
    if not ist_fed_weit(db, e):
        return z
    ok = angenommene_teams(db)
    weg = {tid for tid, t in z.get("teams", {}).items() if not t.get("extern") and int(tid) not in ok}
    if not weg:
        return z
    z["teams"] = {k: v for k, v in z["teams"].items() if k not in weg}
    z["mitglieder"] = {u: [t for t in ts if str(t) not in weg] for u, ts in z["mitglieder"].items()}
    z["mitglieder"] = {u: ts for u, ts in z["mitglieder"].items() if ts}
    return z
