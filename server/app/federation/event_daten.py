"""Event-Daten: Mitmachen nimmt mit, was die Wertung braucht (AUFTRAG-2 Abschnitt 9, Jan 20.11.2026).

Jan: „bei einwilligung zu einem federation weiten event muss das dann alles was dafuer benoetigt wird mitgehen, mal
abgesehen jetzt von dem gps art event" — „events halt nur lvl2 federationweit und auf lvl1 garnicht" — „ja das passt".

  * Federationsweite Events samt Ergebnis gehen seit 27.11.2026 an ALLE Partner im Netz (events.py, auch ueber das
    Event-Relay); Knoten, die nur ueber Stufe 1 angebunden sind, zeigen sie nur an. Mitmachen geht nur ueber
    Stufe-2-Verbindungen — nur dort reisen diese Event-Daten (Stand 01.12.2026, Kopf auf Code-Stand gebracht).
  * Die Heimat schickt fuer jeden eigenen Fahrer, der mitmacht (Einwilligung mit Baustein „daten", register), an den
    Gastgeber:
      - `event_nutzer`: Name, Land, Bild, Wertungsklasse (w/m/nb), seit, Bedingungs-Hash;
      - `event_session` je Session im Event-Zeitraum und in einer Sportart des Events: der Stufe-1-Block MIT Beleg
        (so wie er netzweit gezeigt werden darf), dazu `extra` (minutengenaue Start-/Endzeit, Spot mit Lage, Foil,
        am Brett, Laeufe mit Zeiten und Werten, Sprint-Werte je Lauf, Accel-Rate) und die Stufe-2-Details OHNE Puls.
        Seit 01.12.2026 (Review B2) mit der Netz-Privatsphaere des Fahrers und des Knotens: Ort aus -> kein Spot, keine
        Lage, Spur versetzt; Startzeit aus -> volle Stunde, nur Sessions ganz im Zeitraum, `zeit_grob` + `zaehlt` (soll()).
    Beides VERSIEGELT an den Gastgeber (versiegeln.py, Schluessel aus seinem signierten Paket), aussen ein Beleg der
    Heimat ueber den Hash des Siegels. Weg: Relay-Log, nur ueber Stufe-2-Verbindungen (relay2), auch wenn der Gastgeber
    direkter Partner ist. Weiterreicher speichern nur das Siegel (zum Weitergeben), lesen koennen sie es nicht.
  * Abmelden, Session geloescht/ausserhalb, Einwilligung zurueck: signierte Loeschmarke, gleicher Weg. Nach „endgueltig"
    schickt die Heimat nichts mehr (auch keine Loeschmarken) — der Endstand bleibt, wie die Bedingungen es sagen.
  * Gastgeber: legt die Daten getrennt ab (fed_event_daten) — sie zaehlen NUR fuer dieses Event (bestenlisten.py) und
    zeigen die gewertete Session (api.fremde_session), nie in den normalen Bestenlisten oder im Feed.
Nicht dabei: GPS-Art-Events, Bewegungsdaten, echte Spur bei verborgenem Ort (Ausbaustufe 2), Puls (nie).
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import UniqueConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from .. import models
from ..db import Base
from . import kennung, konfig

log = logging.getLogger(__name__)
ARTEN = ("event_nutzer", "loeschung_event_nutzer", "event_session", "loeschung_event_session")
BAUSTEIN = "daten"
TAKT_S = 120                    # Heimat: hoechstens alle 2 min neu zusammenstellen (baut Details aus der Spur)
_ZULETZT = {"t": 0.0}
SEG_FELDER = ("type", "t_start_session_ms", "t_end_session_ms", "t_start_ms", "t_end_ms", "distance_m", "duration_s",
              "max_speed_mps", "avg_speed_mps", "pumps", "pg_pumps", "longest_glide_s", "pg_longest_glide_s")


class FedEventDaten(Base):
    """Gastgeber: versiegelt empfangene Event-Daten (geoeffnet), je Schluessel die neueste Fassung. Nur fuer das Event."""
    __tablename__ = "fed_event_daten"
    # R2-F22 (Review 2): eindeutig je (Heimat, Schluessel) — der Schluessel enthaelt die Heimat nicht, Nutzer 7 von A und
    # Nutzer 7 von B ueberschrieben sich sonst, und ein Partner konnte fremde Zeilen „an sich nehmen".
    __table_args__ = (UniqueConstraint("partner_id", "schluessel", name="uq_fed_event_daten_partner_schluessel"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schluessel: Mapped[str] = mapped_column(String(80), index=True)
    event_id: Mapped[int] = mapped_column(Integer, index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    art: Mapped[str] = mapped_column(String(16))                        # nutzer | session
    remote_user: Mapped[str] = mapped_column(String(40))
    session_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def schluessel(gastgeber: str, event_id: int, x: str) -> str:
    return "ev" + hashlib.sha256(f"{gastgeber}|{int(event_id)}|{x}".encode()).hexdigest()[:40]


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def _dt(v) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
    except ValueError:
        return None


def versiegelung(d: dict | None) -> str | None:
    """Oeffentlicher Versiegel-Schluessel des Gastgebers aus seinem (gepruefen) Paket-Inhalt."""
    v = (d or {}).get("versiegelung") or {}
    from .versiegeln import ALG
    return v.get("schluessel") if v.get("alg") == ALG else None


def mit_daten(d: dict | None) -> bool:
    """Enthalten die Bedingungen dieses Pakets den Baustein „daten"?"""
    return any(b.get("schluessel") == BAUSTEIN for b in ((d or {}).get("bedingungen") or {}).get("bausteine") or [])


def einwilligung_ok(db: Session, uid: int, gastgeber: str, event_id: int) -> bool:
    """Hat der Fahrer einer Fassung MIT Baustein „daten" zugestimmt (Register, fedweit.setzen)?"""
    from .register import letzter
    e = letzter(db, uid, f"event:{gastgeber}:{event_id}")
    if e is None or e.wert != "erteilt":
        return False
    try:
        return bool(json.loads(e.details_json or "{}").get(BAUSTEIN))
    except ValueError:
        return False


# ------------------------------------------------------------------ Heimat: zusammenstellen + ins Relay-Log
def _sport_passt(sport: str | None, d: dict) -> bool:
    from .bestenlisten import _sport_passt as passt
    tafeln = ((d.get("regeln") or {}).get("tafeln") or [])
    arten = {t.get("sportart") or "pumpfoil" for t in tafeln} or {"pumpfoil"}
    return any(passt(sport, a) for a in arten)


def ort_weg(db: Session, s: models.Session, nf: dict) -> bool:
    """Kein Ort fuer diese Session in den Event-Daten: Netz-Feld „Ort und Spot" aus (Knoten oder Fahrer, netzprivat) oder
    lokal „Ort verbergen" — wie im Stufe-1-Block (stufe1.aktueller_stand: verborgen -> kein Ort, kein Spot)."""
    from .. import ortverbergen
    if not nf.get("ort", True):
        return True
    return bool(ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(db.get(models.User, s.user_id))))


def _stunde(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.replace(minute=0, second=0, microsecond=0)


def _extra(db: Session, s: models.Session, ar: models.AnalysisResult, ohne_ort: bool = False,
           grob: bool = False, zaehlt: list[int] | None = None) -> dict:
    """`ohne_ort`: kein Spot, kein Spot-Name, keine Lage (Netz-Privatsphaere, 01.12.2026 Review B2). `grob`: Startzeit nur
    auf die volle Stunde, kein Ende — die Heimat hat geprueft, dass die Session GANZ im Event-Zeitraum liegt, und schickt
    in `zaehlt` die zaehlenden Laeufe (ohne Doppel-Aufnahmen; die Heimat kennt die genauen Zeiten)."""
    from .. import ortverbergen
    from .stufe1 import _utc
    u = db.get(models.User, s.user_id)
    verborgen = ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(u))
    lage = None
    if ohne_ort:
        pass
    elif s.spot_id and (sp := db.get(models.Spot, s.spot_id)) is not None and sp.lat is not None:
        lage = [round(float(sp.lat), 5), round(float(sp.lon), 5)]
    elif s.place_lat is not None and s.place_lon is not None:
        lage = [round(float(s.place_lat), 5), round(float(s.place_lon), 5)]
    try:
        segs = json.loads(ar.segments_json or "[]")
    except ValueError:
        segs = []
    try:
        spr = (json.loads(ar.sprint_json or "null") or {}).get("laeufe") or []
    except ValueError:
        spr = []
    x = {"start": _utc(_stunde(s.started_at) if grob else s.started_at), "ende": None if grob else _utc(s.ended_at),
         "spot": str(s.spot_id) if s.spot_id and not ohne_ort else None,
         "spot_name": (s.place_name or None) if not ohne_ort else None, "spot_lage": lage,
         "ort_verborgen": bool(verborgen or ohne_ort),
         "am_brett": s.placement == "board", "accel_hz": getattr(s, "accel_hz", None),
         "trim": getattr(s, "trim_start_ms", None), "detection": ar.detection,
         "segmente": [{k: g.get(k) for k in SEG_FELDER if g.get(k) is not None} for g in segs if isinstance(g, dict)],
         "sprints_laeufe": spr}
    if grob:
        x["zeit_grob"] = True
        x["zaehlt"] = sorted(int(k) for k in (zaehlt or []))
    if s.foil_id and (fo := db.get(models.Foil, s.foil_id)) is not None:
        x["foil"] = {"marke": fo.brand, "modell": fo.model, "groesse": fo.size, "flaeche_cm2": fo.area_cm2,
                     "spannweite_cm": fo.span_cm}
    return x


def _details(db: Session, s: models.Session, ar: models.AnalysisResult, verborgen: bool) -> dict:
    """Wie die Stufe-2-Details, ohne Puls — dieselben Regeln wie stufe2.ausgeben: Ersatzzeichnung der Plattform (mit
    gps=false OHNE Spur, Laufspuren, Punkte, Vorschau) und Geraet wie das Uhr-Abzeichen. Bis 03.12.2026 fehlte beides
    hier: eine „nur Zeichnung"-Session schickte ihre Spur bei Events trotzdem an den Gastgeber (Hinweis eines
    Plattform-Partners beim Lesen des Codes)."""
    from . import ersatzbild, nennung, stufe2
    d = stufe2.ohne_puls(stufe2._details(s, ar, verborgen))
    sid = getattr(s, "id", None)
    if sid is not None:
        d = ersatzbild.fuer_details(d, ersatzbild.je_session(db, [sid]).get(sid))
        nn = nennung.je_session(db, [sid]).get(sid) or {}
        d["geraet"] = nn.get("geraet") or nennung.geraete_abzeichen(db, [s]).get(sid)
        if nn.get("gps") is False:
            d = ersatzbild.ohne_spur(d)
    return {k: v for k, v in d.items() if k in stufe2.ERLAUBT_DETAILS}


def _teams(db: Session, uid: int) -> list[dict]:
    """Teams des Fahrers fuer die Team-Wertung beim Gastgeber (Jan 20.11.2026: alle Stufe-2-Verbindungen gleich, nicht nur
    direkte Partner): nur oeffentliche, freigegebene Teams, deren Leitung die Team-Bedingungen angenommen hat — wie
    stufe1.teams_stand, aber je Fahrer und ueber denselben versiegelten Weg wie seine Event-Daten."""
    from .. import teams as T
    from .fedweit import angenommene_teams
    from .stufe1 import _abs
    ok, og = angenommene_teams(db), T.offizielles_team_id(db)
    M, Tm = models.TeamMitglied, models.Team
    out = []
    for t, mt in (db.query(Tm, M).join(M, M.team_id == Tm.id)
                  .filter(M.user_id == uid, M.status == "aktiv", Tm.frei_am.isnot(None), Tm.geloescht_am.is_(None),
                          Tm.oeffentlich.is_(True)).all()):
        if t.id == og or t.id not in ok:
            continue
        a = T.auftritt(t, False)
        n = db.query(M).filter(M.team_id == t.id, M.status == "aktiv").count()
        out.append({"id": str(t.id), "name": a["name"], "logo": _abs(a.get("logo_url")), "farbe": a.get("farbe"),
                    "land": a.get("land"), "primaer": bool(mt.primaer), "seit": mt.seit.isoformat() if mt.seit else None,
                    "groesse": n})
    return out


def soll(db: Session) -> dict[str, tuple[str, dict, str, int]]:
    """Was jetzt beim Gastgeber liegen soll: {schluessel: (art, klartext, gastgeber, event_id)}. Nur eigene Fahrer mit
    Einwilligung (Baustein „daten") fuer nicht endgueltige Events anderer Gastgeber mit Versiegel-Schluessel."""
    from .fedweit import paket_lesen
    from .jugend import raus_ids
    from .modelle import FedEventTeilnahme, FedFremdEventPaket, FedFremdNutzer
    from . import stufe1
    from .. import teams as T
    ich = konfig.instanz()
    letzte: dict[tuple, object] = {}
    for t in db.query(FedEventTeilnahme).filter(FedEventTeilnahme.gastgeber != ich).order_by(FedEventTeilnahme.id):
        letzte[(t.gastgeber, t.event_id, t.user_id)] = t
    raus = raus_ids(db) | {u for (u,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    klassen = T.wertungsklassen(db)
    from .netzprivat import knoten, wirksam
    kn_ = knoten(db)
    nf_je: dict[int, dict] = {}
    pakete: dict[tuple, dict | None] = {}
    out: dict[str, tuple[str, dict, str, int]] = {}
    for (g, eid, uid), t in letzte.items():
        if t.wert != "an" or uid in raus:
            continue
        if (g, eid) not in pakete:
            pk = db.get(FedFremdEventPaket, (g, eid))
            pakete[(g, eid)] = paket_lesen(json.loads(pk.paket_json)) if pk else None
        d = pakete[(g, eid)]
        if not d or d.get("endgueltig_am") or not versiegelung(d) or not mit_daten(d):
            continue
        if not einwilligung_ok(db, uid, g, eid):
            continue
        u = db.get(models.User, uid)
        if u is None or u.blocked or u.hidden:      # R2-F16: versteckte Konten nicht ins Netz
            continue
        start, ende = _dt(d.get("start")), _dt(d.get("ende"))
        if start is None or ende is None:
            continue
        sessions, nutzer = stufe1.aktueller_stand(db, nur_nutzer={uid})
        fk = kennung.fahrer(uid)                  # Protokoll 9
        nb = nutzer.get(fk) or {"id": fk, "name": u.display_name or "Foiler", "land": stufe1._land(u),
                                      "avatar": stufe1._abs(u.avatar_url)}
        out[schluessel(g, eid, f"n{uid}")] = ("event_nutzer", {
            "art": "event_nutzer", "gastgeber": g, "event": int(eid), "nutzer": fk,
            "profil": {k: nb.get(k) for k in ("name", "land", "avatar", "supporter", "anbieter") if nb.get(k) is not None},
            "wertungsklasse": klassen.get(uid), "seit": stufe1._utc(t.zeit), "paket_hash": t.paket_hash,
            "teams": _teams(db, uid)}, g, int(eid))
        if not sessions:
            continue
        # Netz-Privatsphaere (01.12.2026, Review B2, Jan: „Ort aus gilt auch fuer Events (Spot-Events zaehlen dann
        # nicht)"): wirksam = Knoten UND Fahrer (netzprivat). Vorher gingen genauer Spot mit Lage, minutengenaue Zeit und
        # die echte Spur unabhaengig davon an den Gastgeber.
        #   * Ort aus (oder lokal verborgen): kein Spot, keine Lage, Spur formtreu versetzt (wie Stufe 2). Hat das Event
        #     eine Spot-Beschraenkung, gehen solche Sessions gar nicht erst hin — sie koennten dort nie zaehlen.
        #   * Startzeit aus (bzw. „Uhrzeit verbergen"): nur die volle Stunde, kein Ende. Dann gehen NUR Sessions, die ganz
        #     im Event-Zeitraum liegen (konservativ: eine Session ueber eine Grenze zaehlt nicht — sonst verrieten die
        #     zaehlenden/nicht zaehlenden Laeufe die genaue Zeit). Welche Laeufe zaehlen (Doppel-Aufnahmen einmal),
        #     rechnet die Heimat mit den genauen Zeiten (`zaehlt`).
        #   * Puls: nie in Event-Daten (unabhaengig vom Netz-Feld).
        if uid not in nf_je:
            from .. import zeitverbergen
            nf_je[uid] = wirksam(u, kn_)
            nf_je[uid]["_zeit_weg"] = bool(zeitverbergen.profil_verbirgt(u))
        nf = nf_je[uid]
        grob = not nf["uhrzeit"] or nf["_zeit_weg"]
        spot_regel = bool((d.get("regeln") or {}).get("spots"))
        S, AR = models.Session, models.AnalysisResult
        ids = [i for i in (kennung.lokal_id(k) for k in sessions) if i is not None]
        kandidaten = []
        from .. import garmin_teilbar as _gt        # Garmin Connect (09.12.2026): Zahlen der eigenen Aufnahme, sonst nicht
        _drei = _gt.paare_ersetzen(db, db.query(S, AR).join(AR, AR.session_id == S.id)
                                   .filter(S.id.in_(ids or [-1]), S.started_at < ende).all())
        _daten = {s.id: sd for s, sd, _a in _drei}
        for s, ar in [(s, a) for s, _sd, a in _drei]:
            if (s.ended_at or s.started_at) < start or not _sport_passt(s.sport_class, d):
                continue
            if grob and not (_aware(s.started_at) >= start and _aware(s.ended_at or s.started_at) < ende):
                continue                        # ueber eine Grenze des Zeitraums: mit grober Zeit nicht pruefbar
            ohne_ort = ort_weg(db, s, nf)
            if ohne_ort and spot_regel:
                continue                        # Spot-Event ohne Ort: zaehlt nicht, also nicht hinschicken
            kandidaten.append((s, ar, ohne_ort))
        zaehl = _zaehlende_heimat(kandidaten, uid, start, ende) if grob else {}
        for s, ar, ohne_ort in kandidaten:
            kn = kennung.netz(s.id)
            block = sessions.get(kn)
            if block is None:
                continue                        # nicht im Grundaustausch (z. B. Garmin Connect ohne eigene Aufnahme)
            x = _extra(db, s, ar, ohne_ort=ohne_ort, grob=grob, zaehlt=zaehl.get(s.id))
            out[schluessel(g, eid, kn)] = ("event_session", {
                "art": "event_session", "gastgeber": g, "event": int(eid), "nutzer": kennung.fahrer(uid),
                "session_uuid": kn, "block": block, "beleg": stufe1.beleg(kn, block),
                "extra": x, "details": {**_details(db, _daten.get(s.id, s), ar, x["ort_verborgen"]), "session_uuid": kn}}, g, int(eid))
    return out


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _zaehlende_heimat(kandidaten: list, uid: int, start: datetime, ende: datetime) -> dict[int, list[int]]:
    """Zaehlende Laeufe je Session mit den GENAUEN Zeiten (event_laeufe.zaehlende: Start im Fenster, Doppel-Aufnahmen
    einmal) — fuer Fahrer mit grober Zeit, bei denen der Gastgeber das nicht selbst rechnen kann."""
    from .. import event_laeufe as EL
    els = [{"id": s.id, "user_id": uid, "started_at": _aware(s.started_at), "segments_json": ar.segments_json,
            "detection": ar.detection, "accel_hz": getattr(s, "accel_hz", None), "trim": getattr(s, "trim_start_ms", None)}
           for s, ar, _o in kandidaten]
    return EL.zaehlende(els, (start, ende)) if els else {}


def _fp(klartext: dict) -> str:
    """Fingerabdruck ohne Zeitstempel der Belege (die aendern sich bei jedem Bau)."""
    from .kanon import jcs
    k = {x: v for x, v in klartext.items() if x != "beleg"}
    return hashlib.sha256(jcs(k).encode()).hexdigest()


def ausgeben(db: Session, sofort: bool = False) -> int:
    """Im Abgleich-Takt: neue/geaenderte Event-Daten versiegelt ins eigene Relay-Log, Loeschmarken fuer weggefallene.
    Gibt die Zahl der neuen Eintraege zurueck."""
    if not konfig.aktiv():
        return 0
    if not sofort and time.time() - _ZULETZT["t"] < TAKT_S:
        return 0
    _ZULETZT["t"] = time.time()
    from .fedweit import paket_lesen
    from .modelle import FedFremdEventPaket
    from .relay2 import FedRelayLog, _letzter, anhaengen
    from .stufe1 import beleg_art
    from .versiegeln import versiegeln
    ich, n = konfig.instanz(), 0
    ziel = soll(db)
    for k, (art, klar, g, eid) in ziel.items():
        fp = _fp(klar)
        alt = _letzter(db, ich, art, k)
        if alt is not None and alt.art == art and json.loads(alt.daten_json).get("fp") == fp:
            continue
        pk = db.get(FedFremdEventPaket, (g, eid))
        key = versiegelung(paket_lesen(json.loads(pk.paket_json))) if pk else None
        if not key:
            continue
        siegel = versiegeln(key, json.dumps(klar, default=str, separators=(",", ":")).encode())
        sh = hashlib.sha256(json.dumps(siegel, sort_keys=True).encode()).hexdigest()
        # `nutzer` (nur event_nutzer): damit die Kontoloeschung (loeschung_konto) auch den Weg zum Gastgeber nimmt
        anhaengen(db, ich, art, k, {"netzweit": True, "gastgeber": g, "event": eid, "fp": fp, "siegel": siegel,
                                    **({"nutzer": klar["nutzer"]} if art == "event_nutzer" else {}),
                                    "beleg": beleg_art(art, k, {"gastgeber": g, "event": eid, "siegel_hash": sh})})
        n += 1
    # Weggefallen (abgemeldet, Session geloescht/verschoben, Einwilligung zurueck) -> Loeschmarke, ausser nach „endgueltig"
    endg: dict[tuple, bool] = {}
    for z in (db.query(FedRelayLog).filter(FedRelayLog.herkunft == ich, FedRelayLog.art.in_(("event_nutzer", "event_session")))):
        if z.schluessel in ziel:
            continue
        neuer = _letzter(db, ich, z.art, z.schluessel)
        if neuer is None or neuer.id != z.id:
            continue                   # es gibt schon einen neueren Eintrag (z. B. die Loeschmarke)
        dd = json.loads(z.daten_json)
        g, eid = str(dd.get("gastgeber") or ""), int(dd.get("event") or 0)
        if (g, eid) not in endg:
            pk = db.get(FedFremdEventPaket, (g, eid))
            p = paket_lesen(json.loads(pk.paket_json)) if pk else None
            endg[(g, eid)] = bool(p and p.get("endgueltig_am"))
        if endg[(g, eid)]:
            continue
        la = "loeschung_" + z.art
        anhaengen(db, ich, la, z.schluessel, {"netzweit": True, "gastgeber": g, "event": eid,
                                             "beleg": beleg_art(la, z.schluessel, {"gastgeber": g, "event": eid,
                                                                                   "at": _jetzt().isoformat(timespec="seconds")})})
        n += 1
    db.commit()
    return n


# ------------------------------------------------------------------ Relay: pruefen, (beim Gastgeber) ablegen
def herkunft_fuer(db: Session, instanz: str):
    """Partner-Eintrag der Heimat: direkter Partner oder Relay-Herkunft (Schluessel selbst geholt)."""
    from .modelle import FedPartner
    from .relay2 import _relay_herkunft
    p = db.query(FedPartner).filter_by(instanz=instanz, aktiv=True).first()
    if p is not None and not p.nur_relay:
        return p
    return _relay_herkunft(db, instanz)


def einspielen(db: Session, p, art: str, k: str, d: dict | None) -> bool:
    """Ein Event-Eintrag aus dem Relay-Log. True = gueltig (weiterreichen); beim Gastgeber zusaetzlich geoeffnet und
    abgelegt. Der Beleg der Heimat muss passen, sonst wird nichts weitergereicht."""
    from .details_netz import beleg_ok
    inhalt = beleg_ok((d or {}).get("beleg"), p.instanz, p.schluessel, art, k)
    if not inhalt:
        log.info("Event-Daten %s/%s ohne gueltigen Heimat-Beleg verworfen", p.instanz, k)
        return False
    g, eid = str(inhalt.get("gastgeber") or ""), int(inhalt.get("event") or 0)
    if g != str((d or {}).get("gastgeber") or "") or eid != int((d or {}).get("event") or 0):
        return False
    from .reihenfolge import pruefen as reihe
    if not reihe(db, p, art, k, d):
        return False                    # aelter oder schon bekannt
    if g != konfig.instanz():
        return True                     # nur weiterreichen
    e = db.get(models.TeamEvent, eid)
    from .fedweit import ist_fed_weit
    if e is None or not ist_fed_weit(db, e) or e.eingefroren_am is not None:
        return True                     # Event weg oder eingefroren: nichts mehr aendern
    alt = db.query(FedEventDaten).filter_by(schluessel=k, partner_id=p.id).first()
    if art.startswith("loeschung_"):
        if alt is not None:
            db.delete(alt)
            _cache_leeren()
        return True
    from .versiegeln import oeffnen
    siegel = (d or {}).get("siegel")
    if not isinstance(siegel, dict):            # R2-F23: Fremddaten, Typ pruefen
        return False
    if hashlib.sha256(json.dumps(siegel, sort_keys=True).encode()).hexdigest() != inhalt.get("siegel_hash"):
        return False
    roh = oeffnen(siegel)
    if roh is None:
        log.warning("Event-Daten %s/%s: Siegel laesst sich nicht oeffnen", p.instanz, k)
        return True
    try:
        klar = json.loads(roh)
    except ValueError:
        return True
    if not isinstance(klar, dict):
        return True
    if klar.get("art") != art or klar.get("gastgeber") != g or int(klar.get("event") or 0) != eid:
        return True
    remote = str(klar.get("nutzer") or "")[:40]
    if art == "event_session":
        from .stufe1 import beleg_pruefen
        b = beleg_pruefen(klar.get("beleg"), p.schluessel)
        if not b or b.get("heimat") != p.instanz or b.get("session_uuid") != klar.get("session_uuid"):
            log.warning("Event-Daten %s/%s: Session-Beleg ungueltig", p.instanz, k)
            return True
        if schluessel(g, eid, str(klar.get("session_uuid"))) != k:
            return True
    elif schluessel(g, eid, f"n{remote}") != k:
        return True
    if alt is None:
        alt = FedEventDaten(schluessel=k, partner_id=p.id)
        db.add(alt)
    alt.event_id, alt.partner_id, alt.art, alt.remote_user = eid, p.id, art.replace("event_", ""), remote
    alt.session_uuid = str(klar.get("session_uuid"))[:64] if art == "event_session" else None
    alt.started_at = _dt((klar.get("extra") or {}).get("start")) if art == "event_session" else None
    alt.daten_json, alt.at = json.dumps(klar, default=str), _jetzt()
    _cache_leeren()
    return True


def _cache_leeren() -> None:
    from .fedweit import _cache_leeren as leeren
    leeren()


# ------------------------------------------------------------------ Gastgeber: lesen fuer die Wertung
def teilnehmer(db: Session, event_id: int) -> list[SimpleNamespace]:
    """Teilnehmer mit Event-Daten — Form wie FedFremdNutzer (partner_id, remote_id, display_name, avatar_url, land,
    anbieter, user_id) plus `wertungsklasse` und `event_daten=True`."""
    from .modelle import FedPartner
    aktiv = {p.id for p in db.query(FedPartner).filter_by(aktiv=True)}
    out = []
    for z in db.query(FedEventDaten).filter_by(event_id=event_id, art="nutzer"):
        if z.partner_id not in aktiv:
            continue
        d = json.loads(z.daten_json)
        pr = d.get("profil") or {}
        out.append(SimpleNamespace(partner_id=z.partner_id, remote_id=z.remote_user, user_id=None, id=None,
                                   display_name=pr.get("name"), avatar_url=pr.get("avatar"), land=pr.get("land"),
                                   anbieter=pr.get("anbieter"), wertungsklasse=d.get("wertungsklasse"),
                                   paket_hash=d.get("paket_hash"), teams=d.get("teams") or [], event_daten=True))
    return out


def sessions_von(db: Session, event_id: int, n) -> list[dict]:
    """Geoeffnete Session-Pakete eines Teilnehmers (Klartext: block, beleg, extra, details)."""
    return [json.loads(z.daten_json) for z in db.query(FedEventDaten).filter_by(
        event_id=event_id, art="session", partner_id=n.partner_id, remote_user=n.remote_id)]


def session_fuer_anzeige(db: Session, session_uuid: str) -> tuple[dict, object, SimpleNamespace | None] | None:
    """Fuer die Session-Seite beim Gastgeber (Link aus der Event-Bestenliste): (Klartext, Partner, Fahrer)."""
    from .modelle import FedPartner
    z = db.query(FedEventDaten).filter_by(session_uuid=session_uuid, art="session").order_by(FedEventDaten.id.desc()).first()
    if z is None:
        return None
    p = db.get(FedPartner, z.partner_id)
    if p is None or not p.aktiv:
        return None
    n = next((x for x in teilnehmer(db, z.event_id) if x.partner_id == p.id and x.remote_id == z.remote_user), None)
    return json.loads(z.daten_json), p, n


def el_session(klar: dict, sid: int, user_key) -> dict | None:
    """Form fuer event_laeufe (zaehlende/werte) aus einem geoeffneten Session-Paket. Grobe Zeit (`zeit_grob`, Startzeit
    im Netz aus): `zaehlt_heimat` = die von der Heimat mit genauen Zeiten bestimmten zaehlenden Laeufe (zaehlende())."""
    x = klar.get("extra") or {}
    t = _dt(x.get("start"))
    if t is None:
        return None
    out = {"id": sid, "user_id": user_key, "started_at": t, "segments_json": x.get("segmente") or [],
           "sprint_json": json.dumps({"laeufe": x.get("sprints_laeufe") or []}), "detection": x.get("detection"),
           "accel_hz": x.get("accel_hz"), "spot_id": x.get("spot"), "trim": x.get("trim")}
    if x.get("zeit_grob"):
        z = x.get("zaehlt")
        out["zaehlt_heimat"] = [k for k in z if isinstance(k, int) and not isinstance(k, bool)] if isinstance(z, list) else []
    return out


def zaehlende(els: list[dict], fenster) -> dict[int, list[int]]:
    """event_laeufe.zaehlende fuer Event-Daten (01.12.2026, Review B2): Sessions mit genauer Zeit rechnet der Gastgeber
    selbst; bei grober Zeit (volle Stunde) liegen die Laeufe nicht mehr genau — dort gilt, was die Heimat mit den genauen
    Zeiten bestimmt hat (sie schickt nur Sessions ganz im Zeitraum). Ein Fahrer hat entweder nur genaue oder nur grobe
    Sessions (seine Einstellung), Doppel-Aufnahmen zwischen beiden Arten kommen so nicht vor."""
    from .. import event_laeufe as EL
    fein = [s for s in els if "zaehlt_heimat" not in s]
    out = EL.zaehlende(fein, fenster) if fein else {}
    for s in els:
        if "zaehlt_heimat" in s and s["zaehlt_heimat"]:
            out[s["id"]] = list(s["zaehlt_heimat"])
    return out
