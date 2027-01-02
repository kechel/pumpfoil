"""Community: Feed, Rekorde, Bestenlisten, Spots, Likes/Votes.

Sichtbar sind nur „community-eligible" Sessions: präzise erkannt (detection=model),
Pumpfoilen (is_pumpfoil), nicht gelöscht/versteckt, Besitzer nicht gesperrt.
Aggregate laufen über denormalisierte Spalten (AnalysisResult.best_*/num_runs/
detection) -> reines SQL, keine Full-Scans/JSON-Parsing.
"""
from __future__ import annotations

from urllib.parse import unquote

import json
import logging
import threading
import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy import Float, Integer, Numeric, String, and_, case, cast, false, func, literal, not_, or_, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, joinedload

from .. import blocks, models, perf_frist, perf_sperre, sportmix, sportprofil, zeitverbergen
from ..suche import bedingung_oder_alles as _such_alles, wort_bedingung as _such
from ..accounts import is_new_account
from ..db import get_db
from ..media import inhalt_hash, thumb_url as _thumb
from ..naming import geraete_label, owner_label, owner_label_sql
from .. import ortverbergen
from .. import regionen
from .. import pumpgleit_anzeige as PA
from ..freunde import freund_ids, nur_freunde
from ..tzlookup import tz_name, tz_of
from ..videos import client_wants_all_videos, filter_videos
from ..medienfreigabe import sichtbar
from ..weather import spot_water_temp, spot_weather
from .deps import current_user, require_social

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/community", tags=["community"])
# Historisch getrennt (Spot-Lese-Endpunkte). Inzwischen sind BEIDE Router ungegatet — Age-Gate sperrt
# nur Chat + Schreiben (Like/Vote via require_social an den POSTs). Bleibt als eigener Router bestehen.
spot_router = APIRouter(prefix="/api/community", tags=["community"])

PERIODS = {"yesterday": 1, "today": 1, "10d": 10, "30d": 30, "365d": 365, "all": None, "year": 366, "lastyear": 366}
# Kalenderjahre (Vorschlag eines Fahrers 18.12.2026, Jan: „direkt so implementieren"): „year" = laufendes Jahr ab 1.1.,
# „lastyear" = das ganze Vorjahr (Zeitfenster mit Obergrenze). Neue Clients zeigen sie statt „365d"; „365d" bleibt fuer die
# Apps im Feld. Ohne `period` liefern die Rekorde weiter nur die alten sechs (PERIODS_ALT) — alte Clients kennen nur die.
PERIODS_ALT = ("yesterday", "today", "10d", "30d", "365d", "all")
METRICS = ("distance", "duration", "speed", "runs", "glide",
           "session_distance", "session_time", "session_pumps", "max_hr", "early_bird", "night_owl",
           # Einziger Rekord, der einem NUTZER gehört statt einer Session: Summe der Carves > 180°
           # im Zeitraum (s. _carve_record).
           "carves180")
VOTE_KINDS = ("fake", "inappropriate")

AR = models.AnalysisResult
S = models.Session
U = models.User
NAME = owner_label_sql(U)  # display_name mit Fallback "User #<id>"


def _verborgen_cond(db: Session):
    """SQL-Bedingung „diese Aufnahme hat den Ort verborgen".

    Dieselbe Regel wie `ortverbergen.ist_verborgen`, nur in SQL: die Aufnahme entscheidet, sonst
    das Profil des Besitzers. Beide Fassungen muessen zusammenpassen — sie stehen deshalb
    nebeneinander in den Tests.
    """
    verbergende = _verbergende_nutzer(db)
    # `coalesce` ist hier KEIN Schoenheitsfehler, sondern der Kern: `ort_sichtbarkeit` ist meistens
    # NULL, und in SQL ist `NULL = 'hide'` weder wahr noch falsch, sondern NULL. Ein `NOT (…)`
    # darueber bleibt NULL, und eine Zeile mit NULL-Bedingung faellt aus JEDEM Filter heraus.
    # Beim ersten Anlauf lieferte die Spot-Liste deshalb gar nichts mehr — auch die offenen
    # Aufnahmen nicht. Mit dem Ersatzwert ist die Bedingung immer wahr oder falsch.
    zustand = func.coalesce(S.ort_sichtbarkeit, "")
    eigen_an = zustand == "hide"
    folgt_profil = and_(zustand == "",
                        S.user_id.in_(verbergende) if verbergende else false())
    return or_(eigen_an, folgt_profil)


def _spot_cond(spot: str, db: Session | None = None):
    """Filter für den spot-Param: numerisch -> spot_id (neue Clients/PWA), sonst
    place_name (Rückwärtskompat für released Apps). Namen sind eindeutig -> korrekt.

    „ORT VERBERGEN" (Jan, 25.09.2026): „alle Location-anonymisierten Sessions sollen nur fuer
    diesen Spot zaehlen und nicht da, wo sie eigentlich waren." Also gehoert eine verborgene
    Aufnahme zu Point Nemo und zu KEINEM anderen Spot mehr:

      * Filtert jemand auf den echten Spot, faellt sie heraus. Sonst waere die Filterung selbst
        der Verrat — man sucht „Jettkofen" und bekommt eine Aufnahme, die ihren Ort verbirgt.
        Das ist die gefaehrlichste Stelle des ganzen Features.
      * Filtert jemand auf „Point Nemo", bekommt er GENAU die verborgenen. So entsteht die
        gemeinsame Seite, die Jan wollte, ohne dass irgendwo ein Spot-Eintrag angelegt wird.

    `db` ist optional, damit alte Aufrufer nicht brechen — ohne `db` gibt es keine Verbergung
    (und kein Point Nemo), das ist das Verhalten von vorher.
    """
    if db is not None and str(spot) == ortverbergen.NEMO_NAME:
        return _verborgen_cond(db)
    sid = int(spot) if str(spot).isdigit() else None
    # NAME -> SPOT-NUMMER, wenn genau ein Spot so heisst (Jan, 29.10.2026: „nur Spot-Zuordnung"). Die Apps
    # fragen die Spot-Seite per Namen ab, die PWA per Nummer. Per Name kamen auch Sessions OHNE Spot-
    # Zuordnung mit (keine Foil-Zeit, nur der Ortsname passt) — in Illmensee 10 neben 374, darunter eine
    # Lowkite-Session, die in den Apps einen Parawing-Knopf und Parawing-Rekorde erzeugte, in der PWA
    # nicht. Jetzt meinen beide dieselbe Menge. Namen ohne (oder mit mehreren) Spot-Zeilen bleiben beim
    # Ortsnamen — alte Ortsgruppen ohne Spot.
    if sid is None and db is not None:
        treffer = [i for (i,) in db.query(models.Spot.id).filter(
            models.Spot.name == spot, models.Spot.merged_into.is_(None)).limit(2)]
        if len(treffer) == 1:
            sid = treffer[0]
    basis = S.spot_id == sid if sid is not None else S.place_name == spot
    if db is None:
        return basis
    return and_(basis, not_(_verborgen_cond(db)))

# Rekord-Kennzahl -> (Wert-Spalte, Lauf-Index-Spalte | None)
# Max-Puls steckt (nur) in metrics_json -> JSONB-Extraktion; Tabelle ist klein, kein Index nötig.
_MAX_HR = cast(func.nullif(func.jsonb_extract_path_text(cast(AR.metrics_json, JSONB), "max_hr"), ""), Float)

def _sprint_col(teil: str, kz: str, typ):
    return cast(func.nullif(func.jsonb_extract_path_text(cast(func.nullif(AR.sprint_json, ""), JSONB), teil, kz), ""), typ)


def _sprint_plausibel(kz: str):
    """Sprint-Wert nur, wenn er nicht ueber dem Hoechsttempo der Session liegt — sonst NULL. Plausibilitaet nur fuer die
    ANZEIGE (17.11.2026): ein Sprint-Mittel ueber Vmax ist ein GPS-Sprung (18 Sessions, fast alle GPS-only-Importe mit bis
    zu 58 km/h auf 100 m). Die Auswertung selbst bleibt (Pipeline, s. TODO)."""
    v = _sprint_col("best", kz, Float)
    return case((v <= AR.best_speed_mps * 1.02, v), else_=None)


class _RecCol(dict):
    """Rekord-Spalten. Mit dem pg-1-Anzeige-Schalter (app/pumpgleit_anzeige.py) liefern „glide" und
    „session_pumps" die pg-Spalten mit Rueckfall auf die alten (coalesce) — zur Abfragezeit entschieden,
    damit Rekorde, Snapshot (records.py) und Statistik immer dieselbe Quelle sehen wie die Detailseite."""

    def __getitem__(self, k):
        if PA.an():
            if k == "glide":
                return (PA.col_best_glide_s(), PA.col_best_glide_idx())
            if k == "session_pumps":
                return (PA.col_pump_count(), None)
        return super().__getitem__(k)


REC_COL = _RecCol({
    "distance": (AR.best_distance_m, AR.best_distance_idx),
    "duration": (AR.best_duration_s, AR.best_duration_idx),
    "speed": (AR.best_speed_mps, AR.best_speed_idx),
    "glide": (AR.best_glide_s, AR.best_glide_idx),
    "runs": (AR.num_runs, None),
    "session_distance": (AR.foiling_distance_m, None),   # weiteste On-Foil-Distanz einer Session
    "session_time": (AR.foiling_time_s, None),           # meiste On-Foil-Zeit einer Session
    "session_pumps": (AR.pump_count, None),              # meiste Pumps einer Session
    "max_hr": (_MAX_HR, None),                           # höchster Puls
    # Laengste Fahrt als GESAMTSTRECKE (19.10.2026) — nur fuer Wind-Sportarten abgefragt (s.
    # community_records), dort zaehlt die ganze Fahrt, nicht nur das On-Foil-Stueck.
    "session_total": (AR.total_distance_m, None),
    # Wave (20.10.2026): jeder Lauf ist eine Welle -> dieselben Spalten unter eigenem Namen.
    "waves": (AR.num_runs, None),
    "wave_longest": (AR.best_duration_s, AR.best_duration_idx),
    # Fliegende Sprints (Jan, 17.11.2026, Wunsch aus der Community): bestes 100-m- bzw. 60-s-Fenster einer Session in
    # m/s, aus sprint_json (app/analysis/sprint.py, nur echtes Uhr-Tempo); Lauf-Index aus `lauf` (Link ?run=&sprint=).
    "sprint_100m": (_sprint_col("best", "sprint_100m", Float), _sprint_col("lauf", "sprint_100m", Integer)),
    "sprint_60s": (_sprint_col("best", "sprint_60s", Float), _sprint_col("lauf", "sprint_60s", Integer)),
})
# Zusaetzliche Rekord-Arten je Sportart-Gruppe (app/sportprofil.py). Alte Clients ignorieren den
# zusaetzlichen Schluessel im Zeitraum-Objekt; Pumpfoil bekommt nichts Neues.
METRICS_JE_GRUPPE = {"wind": ("session_total",), "schnee": ("session_total",)}
# Je Sportart (20.10.2026): Spalten-Rekorde einzelner Sportarten.
# Surffoil (Welle): seit 28.11.2026 aus den Anzeige-Caches (sportrekorde.WELLE, echte Wellen statt Laeufe).
METRICS_JE_SPORT: dict = {}
# Fliegende Sprints bei JEDER Sportart (Jan 02.12.2026: „flying sprints ueberall anzeigbar machen"; vorher seit 17.11.
# nur Pumpfoil/Foil Scoot). Nicht bei „all": dort stuenden Tempo-Werte verschiedener Sportarten in einer Liste.
SPRINT_METRIKEN = ("sprint_100m", "sprint_60s")
# Zeit-Rekorde (Early Bird / Night Owl) laufen NICHT über REC_COL, sondern Python-seitig
# über die echte Spot-Zeitzone (inkl. Sommerzeit) — siehe _time_record().
TIME_METRICS = ("early_bird", "night_owl")
BRIEF_COLS = (AR.foiling_distance_m, AR.max_speed_mps, AR.num_runs,
              S.id, S.started_at, NAME, S.place_name, U.avatar_url, S.caption, AR.track_preview,
              S.foil_id, U.created_at, S.device_id, S.ended_at, S.youtube_url,
              # Restliches Setup + Besitzer, in _attach_social zu Labels aufgeloest (Batch).
              S.stab_id, S.board_id, S.mast_len_cm, S.user_id, S.sport_class,
              # Wo das Geraet lag ("board" = Handy am Brett) — die Liste schreibt das an die
              # Geraete-Bezeichnung. Bewusst HIER und nicht am Ende eingefuegt, s. naechster Satz.
              S.placement,
              # „Ort verbergen" je Aufnahme (None = folgt dem Profil des Besitzers, das `_brief`
              # ueber `_verbergende_nutzer` nachschlaegt).
              S.ort_sichtbarkeit,
              # Gesamtstrecke der ganzen Fahrt (19.10.2026): Wind-Sportarten zeigen sie auf der Karte
              # zuerst (Sportart-Profil). Vor place_lat/place_lon, s. naechster Satz.
              AR.total_distance_m,
              # place_lat/place_lon MUESSEN die letzten beiden bleiben: sessions-grouped greift
              # positionsbasiert darauf zu (r[nb-2], r[nb-1]).
              S.place_lat, S.place_lon)


# Wer hat „Ort verbergen" im Profil stehen? Einmal je Anfrage statt je Zeile — `settings_json` ist
# ein grosser Textblock, den man nicht in jede Feed-Zeile ziehen will. Die Menge ist klein (nur
# wer den Schalter umgelegt hat), und der Vorfilter im SQL haelt sie klein.
_VERBERGER_CACHE: dict[str, object] = {"zeit": 0.0, "ids": frozenset()}


def _verbergende_nutzer(db: Session) -> frozenset:
    import time
    jetzt = time.time()
    if jetzt - float(_VERBERGER_CACHE["zeit"]) < 60:
        return _VERBERGER_CACHE["ids"]
    ids = set()
    for uid, roh in db.query(models.User.id, models.User.settings_json).filter(
            models.User.settings_json.ilike("%hide_location%")).all():
        try:
            if json.loads(roh or "{}").get("hide_location"):
                ids.add(uid)
        except ValueError:
            continue
    _VERBERGER_CACHE.update({"zeit": jetzt, "ids": frozenset(ids)})
    return _VERBERGER_CACHE["ids"]


def _ist_verborgen(ort_sichtbarkeit, owner_id, verbergende) -> bool:
    """`ortverbergen.ist_verborgen` fuer eine Ergebniszeile (ohne Session-Objekt)."""
    return ort_sichtbarkeit == "hide" or (ort_sichtbarkeit != "show" and owner_id in verbergende)


def _ort(db: Session, ort_sichtbarkeit, owner_id, place, lat, lon) -> tuple[str | None, str | None]:
    """(Spotname, Zeitzone) einer Ergebniszeile fuer die Ausgabe — bei „Ort verbergen" Point Nemo/UTC.
    Security-Review 29.10.2026: Rekorde, Fotos und Spot-Vergleich gaben beides roh aus."""
    return ortverbergen.ort_fuer_ausgabe(
        _ist_verborgen(ort_sichtbarkeit, owner_id, _verbergende_nutzer(db)), place, lat, lon)


class Zeitfenster(datetime):
    """Untergrenze eines Zeitraums MIT Obergrenze `bis` (Jan, 02.11.2026: Zeitraum „Gestern"). Alle anderen Zeitraeume
    reichen bis jetzt und sind einfache datetimes; wer einen Zeitraum filtert, nimmt `_ab` bzw. `_drin`, dann gilt die
    Obergrenze automatisch mit."""
    bis: datetime | None = None


def _cutoff(period: str) -> datetime | None:
    days = PERIODS.get(period)
    if days is None:
        return None
    now = datetime.now(timezone.utc)
    mitternacht = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "today":
        return mitternacht
    if period == "yesterday":
        v = mitternacht - timedelta(days=1)
        f = Zeitfenster(v.year, v.month, v.day, tzinfo=v.tzinfo)
        f.bis = mitternacht
        return f
    if period == "year":
        return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    if period == "lastyear":
        f = Zeitfenster(now.year - 1, 1, 1, tzinfo=now.tzinfo)
        f.bis = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        return f
    return now - timedelta(days=days)


def _rein(cut: datetime) -> datetime:
    """Als einfaches datetime fuer die Datenbank (der Treiber muss die Unterklasse nicht kennen)."""
    return datetime(cut.year, cut.month, cut.day, cut.hour, cut.minute, cut.second, cut.microsecond, cut.tzinfo)


def _ab(q, cut: datetime | None, spalte=None):
    """Zeitraum-Filter: ab `cut`, bei einem Zeitfenster („Gestern") auch vor dessen Ende."""
    if cut is None:
        return q
    sp = S.started_at if spalte is None else spalte
    q = q.filter(sp >= _rein(cut))
    bis = getattr(cut, "bis", None)
    return q.filter(sp < bis) if bis is not None else q


def _drin(t: datetime | None, cut: datetime | None) -> bool:
    """Dasselbe in Python: liegt `t` im Zeitraum?"""
    if cut is None:
        return True
    if t is None:
        return False
    bis = getattr(cut, "bis", None)
    return t >= cut and (bis is None or t < bis)


def _sport_bedingung(sport: str):
    """Sportart-Filter: „pumpfoil" mit NULL-Altbestand, Mischungen (app/sportmix.py, 08.11.2026) als Summe ihrer Teile."""
    if sport == "all":
        return true()
    teile = sportmix.teile(sport) or (sport,)
    bed = [S.sport_class.in_(teile)]
    if "pumpfoil" in teile:
        bed.append(S.sport_class.is_(None))
    return or_(*bed)


def mix_abzeichen(db: Session, sport: str, zeilen, nutzer_q=None) -> None:
    """Abzeichen der Sportart je Zeile, NUR in gemischten Ansichten (app/sportmix.py, Jan 08.11.2026: „bei jedem Fahrer
    ein Badge … um welche Sportart es sich handelt"). Setzt `sportarten` (Liste, Reihenfolge der Sportarten-Liste):
    Zeilen mit `session_id` bekommen deren Sportart, reine Summen-Zeilen (`user_id`) die Sportarten, die der Fahrer in
    `nutzer_q` (Abfrage auf S.user_id, S.sport_class mit denselben Filtern wie die Liste) gefahren ist."""
    if not sportmix.ist_mix(sport):
        return
    zeilen = [z for z in zeilen if isinstance(z, dict)]
    reihe = {sp: i for i, sp in enumerate(sportmix.teile(sport))}
    sids = {z["session_id"] for z in zeilen if z.get("session_id")}
    je_s = {sid: (sc or "pumpfoil") for sid, sc in db.query(S.id, S.sport_class).filter(S.id.in_(sids)).all()} if sids else {}
    uids = {z["user_id"] for z in zeilen if not z.get("session_id") and z.get("user_id")}
    je_u: dict[int, set] = {}
    if uids and nutzer_q is not None:
        for uid, sc in nutzer_q.filter(S.user_id.in_(uids)).distinct().all():
            je_u.setdefault(uid, set()).add(sc or "pumpfoil")
    for z in zeilen:
        if z.get("session_id") in je_s:
            z["sportarten"] = [je_s[z["session_id"]]]
        elif z.get("user_id") in je_u:
            z["sportarten"] = sorted(je_u[z["user_id"]], key=lambda x: reihe.get(x, 99))


def _community(query, viewer_id: int | None = None, accel_only: bool = True,
               sport: str = "pumpfoil", nur_foiling: bool = True, nur_gps: bool = False):
    """Joins + Filter für community-sichtbare Sessions. query selektiert beliebige Spalten.

    Versteckte Konten (hidden, App-Store-Tester) werden für alle ANDEREN ausgeblendet;
    der Besitzer selbst (viewer_id) sieht seine Inhalte weiter.

    accel_only=True (Default): nur präzise Accel-/Modell-Läufe. False: auch GPS-only-Läufe.

    nur_foiling=True (Default): es muss überhaupt Foiling erkannt worden sein — die Session zählt
    als Pumpfoil-Aufnahme (`is_pumpfoil`), ist einer Sportart zugeordnet und hat mindestens einen
    Lauf bzw. Accel-Erkennung. Das ist richtig für Rekorde, Spots, Foil-Stats.
    nur_foiling=False: NUR die Integritäts-Filter (gelöscht, gemeldet, blockiert/versteckt,
    laufende Aufnahme, Datenmüll). Für Auswertungen, bei denen die AUFNAHME zählt und nicht ihr
    Inhalt — die Uhren-Statistik: dort interessiert, welche Uhr wie oft benutzt wurde, egal welcher
    Sport und egal ob Accel-Daten dabei waren (Jan, 28.08.)."""
    q = (
        query.select_from(AR)
        .join(S, AR.session_id == S.id)
        .join(U, S.user_id == U.id)
        .filter(S.deleted.isnot(True), S.flagged.isnot(True), U.blocked.isnot(True),
                or_(U.hidden.isnot(True), U.id == viewer_id),
                # NUR fertige Sessions: recording/live (In-Progress bzw. gps_only-Vorabanalyse aus
                # der Detail-Ansicht) NIE in Community/Rekorde — auch wenn is_pumpfoil schon gesetzt.
                S.status.notin_(("recording", "live")),
                (S.is_pumpfoil.is_(True) if nur_foiling else true()),
                # Menschliche Klassifikation (docs/sport-classification.md): unklassifizierte
                # Sessions (zwei Melder, noch nicht zugeordnet) erscheinen in KEINER Kategorie,
                # andere Sportarten und Datenmüll nicht in den Pumpfoil-Auswertungen.
                (S.needs_classification.isnot(True) if nur_foiling else true()),
                # Sportart: für „pumpfoil" zählen auch Altbestände mit NULL mit (die Spalte kam erst
                # 2026-07-27); für jede ANDERE Sportart muss sie ausdrücklich gesetzt sein, sonst
                # rutschten unklassifizierte Sessions in fremde Rekorde.
                # sport="all" = KEINE Einschränkung auf die Sportart. Das ist die Liste „was ist neu"
                # (Sessions-Seite): dort sollen alle Aufnahmen auftauchen, egal welcher Sport. Die
                # sportgetrennten Ansichten und alle Rekorde/Bestenlisten fragen weiterhin EINE
                # Sportart ab — hier faellt also nur die Sport-Bedingung weg, alle anderen Filter
                # (gelöscht, gemeldet, unklassifiziert, Datenmüll, laufende Aufnahme) bleiben.
                _sport_bedingung(sport),
                or_(S.data_quality.is_(None), S.data_quality == "ok"))
    )
    # Ansicht „Freunde" (?friends=1, s. app/freunde.py): nur ich + meine bestaetigten Freunde. Ein
    # reiner Filter auf ohnehin sichtbare Sessions — er gibt nichts frei, er grenzt nur ein. Ohne
    # Betrachter (Statistikzeile, viewer_id=None) bleibt alles wie es ist.
    if viewer_id and nur_freunde():
        q = q.filter(S.user_id.in_(freund_ids(query.session, viewer_id) | {viewer_id}))
    # Regions-Filter (?region=, app/regionen.py): nur Fahrer dieser Nationalitaet bzw. dieses Kontinents.
    region = regionen.aktuell()
    if region != "all":
        q = q.filter(S.user_id.in_(regionen.fahrer_ids(query.session, region) or {-1}))
    if not nur_foiling:
        pass          # keine Bedingung an den INHALT der Aufnahme
    elif nur_gps:
        # Dritter Modus (08.09.2026, fuer die Foiler-Seite): NUR Aufnahmen OHNE Bewegungssensor.
        # `accel_only=False` ist naemlich nicht das Gegenteil von `True`, sondern die Summe aus
        # beidem — fuer einen fairen Vergleich („nur GPS" gegen „nur GPS") braucht es die
        # disjunkte Haelfte. NULL zaehlt dazu: Altbestaende ohne gesetztes `detection` sind
        # keine Modell-Erkennung. Foiling muss erkannt sein (mind. ein Lauf), sonst wuerden
        # reine GPS-Fahrten ohne Foilen die Rekorde verwaessern.
        q = q.filter(or_(AR.detection.is_(None), AR.detection != "model"), AR.num_runs > 0)
    elif accel_only:
        # Ski/Snowboard (Gruppe schnee): Fahrten/Lifte/Schwuenge kommen dort aus dem GPS, „genau" heisst nichts. Die
        # eingebaute Garmin-Aktivitaet liefert keine Beschleunigung (gps_only) -> fiel sonst aus der Standardansicht
        # (Rueckmeldung eines Fahrers 17.12.2026).
        schnee = [k for k, g in sportprofil.GRUPPE.items() if g == "schnee"]
        q = q.filter(or_(AR.detection == "model", and_(S.sport_class.in_(schnee), AR.num_runs > 0)))
    else:
        # Auch GPS-only, aber nur wenn On-Foil erkannt wurde (mind. ein Lauf) —
        # reine GPS-Fahrten ohne Foiling sollen Rekorde/Spots nicht verwässern.
        q = q.filter(or_(AR.detection == "model", AR.num_runs > 0))
    return q


def _brief(fdist, max_speed, num_runs, sid, ts, uname, place, avatar, caption=None, track_preview=None,
           foil_id=None, author_created_at=None, device_id=None, ended=None, youtube=None,
           stab_id=None, board_id=None, mast_len_cm=None, owner_id=None, sport_class=None,
           placement=None, ort_sichtbarkeit=None, gesamt_m=None, lat=None, lon=None,
           verbergende=frozenset()) -> dict:
    # „Ort verbergen": die Aufnahme entscheidet, sonst das Profil des Besitzers. Im Feed faellt
    # damit der Spotname weg — die Zeitzone ebenfalls, denn eine Ortszeit IST eine Ortsangabe
    # (wer die Uhrzeit einer verborgenen Aufnahme in Spot-Zeit liest, kennt grob den Laengengrad).
    verborgen = _ist_verborgen(ort_sichtbarkeit, owner_id, verbergende)
    return {
        "session_id": sid,
        "ort_verborgen": verborgen,
        "started_at": ts.isoformat() if ts else None,
        "ended_at": ended.isoformat() if ended else None,
        "tz": ("UTC" if verborgen else tz_name(lat, lon)),   # Uhrzeiten in Spot-Ortszeit anzeigen
        "youtube_url": youtube or None,
        "name": uname,
        "user_id": owner_id,   # fuer den Online-Punkt am Profilbild (additiv)
        "author_new": is_new_account(author_created_at),
        "avatar_url": avatar,
        "spot": (ortverbergen.NEMO_NAME if verborgen else (place or None)),
        "caption": caption or None,
        "track_preview": track_preview or None,
        "runs": int(num_runs or 0),
        "foiling_km": round((fdist or 0) / 1000.0, 2),
        # Zusaetzlich (19.10.2026): Gesamtstrecke + Anzeige-Profil der Sportart; aeltere Apps ignorieren es.
        "gesamt_km": round(gesamt_m / 1000.0, 2) if gesamt_m is not None else None,
        "sport_profil": sportprofil.profil(sport_class),
        "max_speed_mps": max_speed,
        "foil_id": foil_id,
        "foil": None,  # in _attach_social aufgelöst (nur wenn foil_id gesetzt)
        "device_id": device_id,
        "device_label": None,  # in _attach_social aufgelöst (Uhr-Bezeichnung)
        # "board" = Handy war am Brett; die Oberflaeche haengt das an die Geraete-Bezeichnung
        # ("Phone · am Brett"). null = Uhr oder Handy am Koerper.
        "placement": placement,
        # Setup der Session; None-Werte heissen "nicht gesetzt" -> dann greift der Standard des
        # BESITZERS, den _attach_social nachlaedt. Ergebnis steht in "setup" (None = nichts da).
        "stab_id": stab_id, "board_id": board_id, "mast_len_cm": mast_len_cm, "owner_id": owner_id,
        # Sportart der Session — die Liste "was ist neu" zeigt alle Sportarten, die Karte
        # kennzeichnet daher, wenn es KEIN Pumpfoilen war. None/pumpfoil = kein Hinweis.
        "sport_class": sport_class,
        "setup": None,
        "video_url": None,     # erstes Video jeder Plattform (nur anzeige-fähige Clients, _attach_first_video)
    }


def _attach_first_video(db: Session, items: list[dict], request: Request) -> list[dict]:
    """Setzt item['video_url'] = erstes Video (JEDE Plattform) der Session — nur für anzeige-
    fähige Clients (Web/App>=Min). YouTube liegt ohnehin im youtube_url-Spiegel; das hier
    liefert dem Listen-Indikator auch IG/TikTok. Batch, kein N+1."""
    if not items or not client_wants_all_videos(request):
        return items
    ids = [it["session_id"] for it in items]
    first: dict[int, str] = {}
    for sid, vurl in (db.query(models.SessionVideo.session_id, models.SessionVideo.youtube_url)
                      .filter(models.SessionVideo.session_id.in_(ids), models.SessionVideo.blocked.isnot(True),
                              sichtbar(models.SessionVideo))
                      .order_by(models.SessionVideo.id).all()):
        first.setdefault(sid, vurl)
    for it in items:
        it["video_url"] = first.get(it["session_id"])
    return items


# ----------------------------------------------------------------- Feed/Spots ----
def _brett(q, board: bool):
    """Dritter Filter der Sessions-Seite neben „nur Accel" / „alle" (Jan, 08.10.2026): nur Aufnahmen
    mit dem HANDY AM BRETT (`placement = 'board'`, gesetzt vom Handy-Recorder). Die Liste der
    Wahrheit fuer die Uhr (docs/GROUND-TRUTH.md) — so findet man sie, ohne zu suchen."""
    return q.filter(S.placement == "board") if board else q


def _ohne_gesperrte(db: Session, q, user: models.User):
    """06.12.2026 „blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren": Sessions von Konten, mit
    denen eine Sperre besteht (beide Richtungen), aus Feeds und Listen nehmen. NUR fuer Feeds/Listen — `_community`
    selbst bleibt unveraendert, weil es auch Rekorde und Bestenlisten speist (die bleiben fuer alle gleich)."""
    return blocks.ohne(q, S.user_id, blocks.ids_fuer(db, user))



NAMENSSUCHE_PRO_NUTZER = 5     # wie die Foiler-Seite (Memory no-per-user-session-lists)
NAMENSSUCHE_VORRAT = 300       # so viele neueste Treffer werden fuer die Kappung gelesen
S_USER_ID_IDX = next(i for i, c in enumerate(BRIEF_COLS) if c is S.user_id)   # Besitzer in einer Zeile
S_STARTED_IDX = next(i for i, c in enumerate(BRIEF_COLS) if c is S.started_at)


@router.get("/sessions")
def community_sessions(
    request: Request,
    limit: int = 20, offset: int = 0,
    name: str | None = Query(None), spot: str | None = Query(None), accel_only: bool = True,
    sport: str = "pumpfoil", foil_id: int | None = None, board: bool = False,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Feed: community-sichtbare Sessions, neueste zuerst, echte SQL-Paginierung.
    Optional gefiltert nach Anzeigename (Teiltreffer), Spot und/oder Foil.

    `foil_id` = genau dieses Foil, fuer die Foil-Detailseite. Bewusst ALLE Fahrer und nicht nur
    die eigenen (Jan, 04.09.: „sonst sind ja 99 % der Listen fuer mich leer") — der
    Nutzer-Vorschlag lautete ja „all sessions recorded with that specific front wing".
    """
    q = _ohne_gesperrte(db, _brett(_community(db.query(*BRIEF_COLS), user.id, accel_only, sport), board), user)
    if name:
        q = q.filter(_such_alles(name, [U.display_name]))
    if spot:
        q = q.filter(_spot_cond(spot, db))
    if foil_id:
        q = q.filter(S.foil_id == foil_id)
    limit = min(max(limit, 1), 100)
    if name:
        # Keine Sessionliste je Nutzer ueber die Namenssuche (S-043, Jan 29.10.2026): sonst blaettert
        # man mit `offset` durch ALLE Sessions einer Person, obwohl die Foiler-Seite bewusst nur 5
        # zeigt. Also: kein Weiterblaettern, und hoechstens PRO_NUTZER je fremdem Fahrer.
        if offset > 0:
            return []
        je: dict[int, int] = {}
        rows = []
        for r in q.order_by(_feed_ordnung(db).desc()).limit(NAMENSSUCHE_VORRAT).all():
            owner = r[S_USER_ID_IDX]
            if owner != user.id:
                je[owner] = je.get(owner, 0) + 1
                if je[owner] > NAMENSSUCHE_PRO_NUTZER:
                    continue
            rows.append(r)
            if len(rows) >= limit:
                break
    else:
        rows = q.order_by(_feed_ordnung(db).desc()).offset(max(offset, 0)).limit(limit).all()
    return _attach_first_video(db, _attach_social(db, user, [_brief(*r, verbergende=_verbergende_nutzer(db)) for r in rows]), request)


@router.get("/friends-latest")
def friends_latest(request: Request, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Je bestaetigtem Freund GENAU die letzte Session, als Feed-Karte (Home-Uebersicht, Jan 02.11.2026). Eine je Person
    ist kein Archiv (s. Memory „keine Sessionliste je Nutzer"); alle Sportarten, auch GPS-only. Zuletzt aktive zuerst,
    hoechstens 10. Sichtbarkeit und „Ort verbergen" wie im Feed."""
    from ..freunde import darf_freunde_haben
    if not darf_freunde_haben(user):
        return []
    rows = []
    _gesperrt = blocks.ids_fuer(db, user)   # 06.12.2026: gesperrte Konten auch unter Freunden nicht
    for fid in [f for f in freund_ids(db, user.id) if f not in _gesperrt][:200]:
        r = (_community(db.query(*BRIEF_COLS), user.id, accel_only=False, sport="all")
             .filter(S.user_id == fid).order_by(S.started_at.desc()).first())
        if r is not None:
            rows.append(r)
    # Reihenfolge wie die Feeds (R2-G4): bei „Uhrzeit verbergen" zaehlt der Tag (Mittag UTC), nicht die Uhrzeit.
    _zv = zeitverbergen.nutzer_ids(db)

    def _schluessel(r):
        t = r[S_STARTED_IDX] or datetime.min.replace(tzinfo=timezone.utc)
        if r[S_USER_ID_IDX] in _zv and r[S_USER_ID_IDX] != user.id and r[S_STARTED_IDX]:
            t = t.astimezone(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
        return t
    rows.sort(key=_schluessel, reverse=True)
    verb = _verbergende_nutzer(db)
    return _attach_first_video(db, _attach_social(db, user, [_brief(*r, verbergende=verb) for r in rows[:10]]), request)


AKTIVITAET_TAGE = 14
AKTIVITAET_ANZAHL = 5


@router.get("/my-activity")
def my_activity(user: models.User = Depends(require_social), db: Session = Depends(get_db)) -> list[dict]:
    """„Neu bei deinen Sessions" (Home-Uebersicht, Nutzer/Jan 03.11.2026): die letzten Kommentare und Likes ANDERER an
    den eigenen Sessions, neueste zuerst, hoechstens 5 aus den letzten 14 Tagen. Likes je Session zusammengefasst
    (der neueste Liker + Anzahl), Kommentare einzeln. Nicht dabei: eigene Aktionen, gesperrte/versteckte Konten,
    Sperren in beide Richtungen, ausgeblendete Kommentare, geloeschte Sessions, Kommentare bei abgeschalteten
    Kommentaren (`comments_off`).

    Dazu ANTWORTEN auf eigene Kommentare, auch unter fremden Sessions (Nutzerwunsch 10.12.2026: „nicht nur likes und
    Erstkommentare … sondern auch Antworten auf Kommentare"). Sie kommen als typ "comment" mit `antwort: true` — aeltere
    Apps kennen nur comment/like und zeigen sie dann als Kommentar statt als Like."""
    from .. import kommentare
    cut = datetime.now(timezone.utc) - timedelta(days=AKTIVITAET_TAGE)
    gesperrt = {b for (a, b) in db.query(models.UserBlock.blocker_id, models.UserBlock.blocked_id)
                .filter(models.UserBlock.blocker_id == user.id).all()}
    gesperrt |= {a for (a, b) in db.query(models.UserBlock.blocker_id, models.UserBlock.blocked_id)
                 .filter(models.UserBlock.blocked_id == user.id).all()}
    sichtbar = (U.id != user.id, U.blocked.isnot(True), U.hidden.isnot(True))
    ereignisse: list[dict] = []
    sessions: dict[int, models.Session] = {}

    # Likes: je Session der neueste Liker und die Zahl der Likes im Zeitraum.
    likes: dict[int, list] = {}
    for sid, uid, name, av, at in (db.query(models.SessionLike.session_id, U.id, NAME, U.avatar_url,
                                            models.SessionLike.created_at)
                                   .join(U, U.id == models.SessionLike.user_id)
                                   .join(S, S.id == models.SessionLike.session_id)
                                   .filter(S.user_id == user.id, S.deleted.isnot(True),
                                           models.SessionLike.created_at >= cut, *sichtbar)
                                   .order_by(models.SessionLike.created_at.desc()).all()):
        if uid in gesperrt:
            continue
        likes.setdefault(sid, []).append((uid, name, av, at))
    for sid, ls in likes.items():
        uid, name, av, at = ls[0]
        ereignisse.append({"typ": "like", "at": at, "session_id": sid, "anzahl": len(ls),
                           "user": {"id": uid, "name": name, "avatar_url": av}})

    # Kommentare: erst die juengsten in Session-Raeumen, dann auf eigene Sessions eingrenzen (wenige Zeilen).
    if not kommentare.aus(user):
        M = models.ChatMessage
        zeilen = (db.query(M.id, M.scope, M.text, U.id, NAME, U.avatar_url, M.created_at, M.reply_to_id)
                  .join(U, U.id == M.user_id)
                  .filter(M.scope.like(kommentare.PRAEFIX + "%"), M.created_at >= cut,
                          M.hidden.isnot(True), *sichtbar)
                  .order_by(M.created_at.desc()).limit(500).all())
        ziele = {z[7] for z in zeilen if z[7]}
        meine = {i for (i,) in db.query(M.id).filter(M.id.in_(ziele), M.user_id == user.id)} if ziele else set()
        for mid, sc, text, uid, name, av, at, antwort_auf in zeilen:
            if uid in gesperrt:
                continue
            sid = kommentare.session_id(sc)
            if sid is None:
                continue
            if sid not in sessions:
                sessions[sid] = db.get(S, sid)
            s = sessions[sid]
            antwort = antwort_auf in meine
            if s is None or s.deleted or (s.user_id != user.id and not antwort):
                continue
            # Fremde Session (Antwort auf meinen Kommentar): dieselben Riegel wie beim Oeffnen (Security-Review 22.12.2026)
            if s.user_id != user.id and (s.user_id in gesperrt or kommentare.aus(s.user)
                                         or kommentare.session_fuer(db, sc, user) is None):
                continue
            ereignisse.append({"typ": "comment", "at": at, "session_id": sid, "message_id": mid,
                               "text": (text or "")[:140], "user": {"id": uid, "name": name, "avatar_url": av},
                               **({"antwort": True} if antwort else {})})

    ereignisse.sort(key=lambda e: e["at"], reverse=True)
    ereignisse = ereignisse[:AKTIVITAET_ANZAHL]
    for e in ereignisse:
        s = sessions.get(e["session_id"]) or db.get(S, e["session_id"])
        # „Ort verbergen" und „Uhrzeit verbergen" gelten auch hier (fremde Sessions kommen ueber Antworten herein)
        from .. import ortverbergen, zeitverbergen
        from .sessions import _ort_verborgen, _sieht_echten_ort
        if s is not None:
            verborgen = _ort_verborgen(s, _sieht_echten_ort(db, s, user.id))
            name, tz = ortverbergen.ort_fuer_ausgabe(verborgen, s.place_name, s.place_lat, s.place_lon)
            zd = zeitverbergen.verschiebung(s.started_at, tz) if zeitverbergen.gilt(s.user, user.id) else timedelta(0)
            start = zeitverbergen.schieben(s.started_at, zd)
        e["started_at"] = start.isoformat() if s and s.started_at else None
        e["spot"] = (name or None) if s else None
        e["at"] = e["at"].isoformat()
    return ereignisse


@router.get("/team-latest")
def team_latest(team: str, request: Request, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Die letzten 10 Sessions der Mitglieder (Home › Team, Jan 02.11.2026); `team` = „alle" (alle eigenen Teams) oder
    eine Team-ID. Nur fuer aktive Mitglieder; alle Sportarten, auch GPS-only, Sichtbarkeit und „Ort verbergen" wie im
    Feed. Je Mitglied hoechstens drei, damit niemandes Liste daraus wird."""
    ids = _team_mitglieder(db, team, user)
    if not ids:
        return []
    je: dict[int, int] = {}
    rows = []
    for r in (_ohne_gesperrte(db, _community(db.query(*BRIEF_COLS), user.id, accel_only=False, sport="all"), user)
              .filter(S.user_id.in_(ids)).order_by(_feed_ordnung(db).desc()).limit(60).all()):   # R2-G4
        je[r[S_USER_ID_IDX]] = je.get(r[S_USER_ID_IDX], 0) + 1
        if je[r[S_USER_ID_IDX]] > 3:
            continue
        rows.append(r)
        if len(rows) >= 10:
            break
    verb = _verbergende_nutzer(db)
    return _attach_first_video(db, _attach_social(db, user, [_brief(*r, verbergende=verb) for r in rows]), request)


@router.get("/sessions-today")
def sessions_today(
    since_ms: int, spot: str | None = Query(None), accel_only: bool = True, sport: str = "pumpfoil",
    mine: bool = False, board: bool = False,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Wie viele Sessions seit `since_ms` (Mitternacht beim BETRACHTER, vom Client geschickt) —
    fuer „X new sessions so far today" auf der Sessions-Seite (Jan, 04.10.2026). Dieselben Regeln
    wie die Liste darunter: `_community` (+ Spot), bei „Meine" nur die eigenen."""
    seit = datetime.fromtimestamp(since_ms / 1000.0, tz=timezone.utc)
    q = _ohne_gesperrte(db, _brett(_community(db.query(func.count(S.id)), user.id, accel_only, sport), board), user
                        ).filter(S.started_at >= seit)   # 06.12.2026: zaehlt wie die Liste darunter
    # „Uhrzeit verbergen": `since_ms` waehlt der Client frei — mit verbergenden Nutzern liesse sich die Startzeit per
    # Intervallschachtelung ermitteln. Ihre Sessions zaehlen hier deshalb nicht mit (die eigenen schon).
    _zv_ids = [i for i in zeitverbergen.nutzer_ids(db) if i != user.id]
    if _zv_ids:
        q = q.filter(not_(S.user_id.in_(_zv_ids)))
    if mine:
        q = q.filter(S.user_id == user.id)
    if spot:
        q = q.filter(_spot_cond(spot, db))
    out = {"n": int(q.scalar() or 0)}
    # „Gerade pumpt hier jemand" (Jan, 14.10.2026): GENAU die Regel der gruenen Spots — nur ein
    # Spot, der einzeln gruen werden darf (>= 4 Fahrer in 180 Tagen), und nur ja/nein, keine Zahl.
    # Entschieden hier auf dem Server; fuer kleine Spots kommt nie etwas beim Client an.
    if spot and spot.isdigit() and not mine:
        from .devices import aktive_spots
        try:
            out["pumping_here"] = int(spot) in aktive_spots(db)["spots"]
        except Exception:   # noqa: BLE001 - die Zeile darf daran nie scheitern
            log.exception("pumping_here")
        # Freunde gerade an DIESEM Spot, mit Namen (s. app/freunde.py) — je Betrachter.
        try:
            from ..freunde import aktive_freunde
            hier = [{"user_id": f["user_id"], "name": f["name"]}
                    for f in aktive_freunde(db, user.id) if f["spot_id"] == int(spot)]
            if hier:
                out["friends_here"] = hier
                out["pumping_here"] = True
        except Exception:   # noqa: BLE001
            log.exception("friends_here")
    return out


@spot_router.get("/spot-sessions")
def spot_sessions(
    request: Request,
    spot: str, limit: int = 50, offset: int = 0, accel_only: bool = True,
    sport: str = "pumpfoil", board: bool = False,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        _ohne_gesperrte(db, _brett(_community(db.query(*BRIEF_COLS), user.id, accel_only, sport), board), user)
        .filter(_spot_cond(spot, db))
        .order_by(_feed_ordnung(db).desc())
        .offset(max(offset, 0)).limit(min(max(limit, 1), 100)).all()
    )
    return _attach_first_video(db, _attach_social(db, user, [_brief(*r, verbergende=_verbergende_nutzer(db)) for r in rows]), request)


# Extra-Spalten fürs Tages-Gruppen-Aggregat (Σ On-Foil-Zeit + Σ Pumps): _brief liefert die
# nicht mit, darum hinten anhängen und beim Entpacken abschneiden.
def _group_extra():
    return (S.user_id, AR.foiling_time_s, PA.col_pump_count())
# Sicherheits-Obergrenze fürs Voll-Scannen beim Gruppieren (Python-seitig, s.u.).
_GROUP_SCAN_CAP = 6000


def _local_date(ts, lat, lon) -> str:
    """Kalendertag der Session in SPOT-Ortszeit (Gruppen-Schlüssel). '' wenn ts fehlt."""
    if ts is None:
        return ""
    return ts.astimezone(tz_of(lat, lon)).date().isoformat()


TEAM_FEED_TAGE = 30


def _team_mitglieder(db: Session, team: str, user: models.User) -> list[int]:
    """Mitglieder fuer die Team-Auswahl (Jan, 02.11.2026): „alle" = alle eigenen aktiven Teams zusammen, sonst eine
    Team-ID, in der man aktives Mitglied sein muss (sonst 404 — wie ein Team, das es nicht gibt)."""
    from .. import teams as _teams
    if team == "alle":
        ids: set[int] = set()
        for tid in _teams.mitglieder_team_ids(db, user.id):
            ids |= set(_teams.mitglieder_ids(db, tid))
        return sorted(ids)
    try:
        tid = int(team)
    except (TypeError, ValueError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found") from None
    if not _teams.aktiv(_teams.mitglied(db, tid, user.id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    return _teams.mitglieder_ids(db, tid)


def _team_filter(db: Session, q, team: str, user: models.User):
    """Reiter „Team" der Sessions-Seite (Jan, 02.11.2026): Sessions der Mitglieder, nur fuer Mitglieder und nur die
    letzten 30 Tage („im team ist das auch in ordnung, letzte 30 tage reicht aber") — eine kurze Spanne statt eines
    Archivs je Person (Memory „keine Sessionliste je Nutzer")."""
    seit = datetime.now(timezone.utc) - timedelta(days=TEAM_FEED_TAGE)
    return q.filter(S.user_id.in_(_team_mitglieder(db, team, user)), S.started_at >= seit)


@router.get("/sessions-grouped")
def sessions_grouped(
    request: Request,
    limit: int = 20, offset: int = 0,
    name: str | None = Query(None), spot: str | None = Query(None), accel_only: bool = True,
    sport: str = "pumpfoil", board: bool = False, team: str | None = None, foil_id: int | None = None,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Feed/Spot mit TAGES-GRUPPIERUNG (rein anzeige-seitig, ändert keine Daten/Rekorde):
    Sessions eines Nutzers am selben Kalendertag (Spot-Ortszeit) + selben Spot werden zu EINER
    Gruppe gebündelt. Paginierung erfolgt in GRUPPEN (limit/offset = Gruppen).

    Sortierung: nach der jeweils spätesten Session der Gruppe absteigend — ergibt „neuester Tag
    oben, darin Nutzer-Cluster nach letzter Session" (weil started_at desc gescannt wird, ist die
    Einfüge-Reihenfolge bereits genau diese). Einzel-Session-Gruppen (count=1) rendert der Client
    als normale Kachel mit Direkt-Link; ab count≥2 als aufklappbares Akkordeon."""
    q = _ohne_gesperrte(db, _brett(_community(db.query(*BRIEF_COLS, *_group_extra()), user.id, accel_only, sport), board), user)
    if team is not None:
        q = _team_filter(db, q, team, user)
    if foil_id:   # Filter-Knopf in Sessions (Nutzerwunsch 17.11.2026: „all runs with brand XXX wing YYY")
        q = q.filter(S.foil_id == foil_id)
    if name:
        q = q.filter(_such_alles(name, [U.display_name]))
    if spot:
        q = q.filter(_spot_cond(spot, db))
    if name and offset > 0:
        return []   # S-043/R2-G5: keine Sessionliste je Nutzer ueber die Namenssuche, wie /community/sessions
    rows = q.order_by(_feed_ordnung(db).desc()).limit(_GROUP_SCAN_CAP + 1).all()
    truncated = len(rows) > _GROUP_SCAN_CAP
    if truncated:
        rows = rows[:_GROUP_SCAN_CAP]
        log.warning("sessions-grouped: Scan-Cap %d erreicht (name=%r spot=%r) — älteste Gruppen fehlen evtl.",
                    _GROUP_SCAN_CAP, name, spot)
    if name:
        # hoechstens NAMENSSUCHE_PRO_NUTZER Sessions je fremdem Fahrer (R2-G5, gleiche Regel wie community_sessions)
        _je: dict[int, int] = {}
        _rest = []
        for r in rows:
            o = r[S_USER_ID_IDX]
            if o != user.id:
                _je[o] = _je.get(o, 0) + 1
                if _je[o] > NAMENSSUCHE_PRO_NUTZER:
                    continue
            _rest.append(r)
        rows = _rest

    nb = len(BRIEF_COLS)
    groups: dict[tuple, dict] = {}
    for r in rows:
        brief = _brief(*r[:nb], verbergende=_verbergende_nutzer(db))
        uid, ftime, pumps = r[nb], r[nb + 1], r[nb + 2]
        ts = r[4]                      # S.started_at (Position in BRIEF_COLS)
        lat, lon = r[nb - 2], r[nb - 1]  # place_lat, place_lon (letzte zwei BRIEF_COLS)
        # Schlüssel = (Nutzer, Kalendertag in Ortszeit) — bewusst OHNE Spot: alle Sessions eines
        # Nutzers an einem Tag ergeben EINE Zeile, auch über mehrere Spots hinweg (Jans Vorgabe).
        key = (uid, _local_date(ts, lat, lon))
        g = groups.get(key)
        if g is None:
            g = {
                "kind": "group", "user_id": uid, "name": brief["name"],
                "avatar_url": brief["avatar_url"], "author_new": brief["author_new"],
                "date": key[1], "spot": None, "tz": brief["tz"],
                "count": 0, "foiling_km": 0.0, "foiling_time_s": 0.0,
                "pump_count": 0, "max_speed_mps": None, "track_previews": [],
                "_spots": [], "sessions": [],
            }
            groups[key] = g
        g["sessions"].append(brief)
        if brief["spot"] and brief["spot"] not in g["_spots"]:
            g["_spots"].append(brief["spot"])
        g["count"] += 1
        g["foiling_km"] = round(g["foiling_km"] + (brief["foiling_km"] or 0), 2)
        g["foiling_time_s"] += float(ftime or 0)
        g["pump_count"] += int(pumps or 0)
        if brief["max_speed_mps"] is not None:
            g["max_speed_mps"] = max(g["max_speed_mps"] or 0, brief["max_speed_mps"])

    alle = list(groups.values())
    try:  # Federation: Stufe-1-Sessions der Partner als eigene Tages-Gruppen
        from ..federation.bestenlisten import feed_gruppen_dazu
        alle = feed_gruppen_dazu(db, alle, sport, accel_only, name, spot, team, board, user)
    except Exception:  # noqa: BLE001 — der Feed darf daran nie scheitern
        log.exception("Federation: Partner-Sessions im Feed")
    page = alle[max(offset, 0): max(offset, 0) + min(max(limit, 1), 100)]
    # Spot-Label finalisieren: ein Spot -> Name; mehrere -> mit „ · " verkettet; keiner -> None.
    for g in page:
        spots = g.pop("_spots", [])
        g["spot"] = spots[0] if len(spots) == 1 else (" · ".join(spots) if spots else None)
    # Social/Video nur für die tatsächlich ausgelieferten Sessions dieser Seite anheften.
    flat = [s for g in page for s in g["sessions"] if not s.get("heimat")]
    _attach_first_video(db, _attach_social(db, user, flat), request)
    _attach_group_preview(db, [g for g in page if not g.get("heimat")])
    return page


def _attach_group_preview(db: Session, groups: list[dict]) -> None:
    """Setzt g['track_previews'] für Mehrfach-Gruppen = Kombi-Minimap(s) der Läufe.

    EINE Karte je Spot der Gruppe (jeweils für sich normalisiert). Bei einem Spot (Normalfall)
    also genau eine Karte; bei mehreren Spots eine pro Spot — sonst würden weit auseinander-
    liegende Spots in einem gemeinsamen Rahmen zu unsichtbaren Klecksen kollabieren.
    Quelle: gespeichertes track_geojson + segments_json je Session (kein GPS-Datei-Load)."""
    import json as _json
    from ..analysis.preview import build_multi_track_preview

    multi = [g for g in groups if g["count"] >= 2]
    if not multi:
        return
    ids = [s["session_id"] for g in multi for s in g["sessions"]]
    geo: dict[int, tuple] = {}
    for sid, tgj, segs in (db.query(AR.session_id, AR.track_geojson, AR.segments_json)
                           .filter(AR.session_id.in_(ids)).all()):
        coords = None
        if tgj:
            try:
                coords = (_json.loads(tgj) or {}).get("geometry", {}).get("coordinates")
            except ValueError:
                coords = None
        segments = None
        if segs:
            try:
                segments = _json.loads(segs)
            except ValueError:
                segments = None
        geo[sid] = (coords, segments)
    for g in multi:
        # Sessions nach Spot bündeln (Reihenfolge des ersten Auftretens beibehalten).
        by_spot: dict[str, list] = {}
        for s in g["sessions"]:
            by_spot.setdefault(s["spot"] or "", []).append(s)
        previews = []
        for sess in by_spot.values():
            pairs = [geo.get(s["session_id"], (None, None)) for s in sess]
            p = build_multi_track_preview([q for q in pairs if q[0] and q[1]])
            if p:
                previews.append(p)
        g["track_previews"] = previews


# --------------------------------------------------------------------- Records ----
_EMPTY_REC = {"session_id": None, "value": 0.0, "started_at": None, "run_idx": None,
              "name": None, "avatar_url": None, "spot": None, "track_preview": None, "tz": None}


def _record_entry(db: Session, metric: str, cut: datetime | None, spot: str | None = None, viewer_id: int | None = None, accel_only: bool = True, sport: str = "pumpfoil", cache: dict | None = None, foil_band: str = "all", nur_gps: bool = False) -> dict:
    if metric in TIME_METRICS:
        return _time_record(db, metric, cut, spot=spot, viewer_id=viewer_id, accel_only=accel_only, sport=sport,
                            cache=cache, foil_band=foil_band, nur_gps=nur_gps)
    if metric == "carves180":
        return _carve_record(db, cut, spot=spot, viewer_id=viewer_id, accel_only=accel_only, sport=sport,
                             cache=cache, foil_band=foil_band, nur_gps=nur_gps)
    valcol, idxcol = REC_COL[metric]
    idx_sel = idxcol if idxcol is not None else literal(None)
    q = _community(db.query(valcol, idx_sel, S.id, S.started_at, NAME, S.place_name, U.avatar_url, AR.track_preview,
                            S.place_lat, S.place_lon, U.id, S.ort_sichtbarkeit), viewer_id, accel_only, sport,
                   nur_gps=nur_gps)
    q = _band_filter(db, q, foil_band, viewer_id or 0)
    q = q.filter(valcol > 0)
    if metric.startswith("sprint_"):
        q = q.filter(_sprint_plausibel(metric).isnot(None))
    if cut is not None:
        q = _ab(q, cut, S.started_at)
    if spot is not None:
        q = q.filter(_spot_cond(spot, db))
    # Gleichstand: wer den Wert ZUERST gefahren ist, haelt den Rekord. Ohne zweites Sortierkriterium
    # waehlte Postgres beliebig — der volle Satz und `period=X` lieferten verschiedene Halter
    # (CI rot am 23.10.2026, test_einzelner_zeitraum_ist_inhaltlich_derselbe, zwei Sessions mit 3 Laeufen).
    # Seit 21.11.2026 global eindeutig (Jan: „ueberall auf global eindeutige sortierung achten"): Wert so genau wie
    # angezeigt (2 Stellen), dann der fruehere TAG (UTC — die Uhrzeit kann verborgen sein), dann der Name; erst danach
    # Uhrzeit und ID. So ist der Halter immer eindeutig und nachvollziehbar.
    row = q.order_by(func.round(cast(valcol, Numeric), 2).desc(), func.date(func.timezone("UTC", S.started_at)).asc(),
                     func.lower(NAME).asc(), S.started_at.asc(), S.id.asc()).first()
    if row is None:
        return dict(_EMPTY_REC)
    val, idx, sid, ts, name, place, avatar, preview, lat, lon, uid, sicht = row
    spot_aus, tz_aus = _ort(db, sicht, uid, place, lat, lon)
    return _zeit_zeile(db, {
        "session_id": sid, "value": round(float(val), 2),
        "started_at": ts.isoformat() if ts else None, "run_idx": idx,
        "name": name, "avatar_url": avatar, "user_id": uid, "spot": spot_aus, "track_preview": preview or None,
        "tz": tz_aus,
    }, viewer_id)


# Erster Lauf-Start / letztes Lauf-Ende je Session, aus `segments_json` (03.11.2026). Die Foiler-Seite rechnet fuer
# „haelt diese Rekorde" alle Community-Rekorde, und Early Bird/Nachteule dekodierten dabei JEDES Mal die Laeufe aller
# Sessions: 10 614 `json.loads` = 0,7 s von 1,2 s (Jans Messung: 1,32 s fuer /foiler/2). Gemerkt je Session und
# Fingerabdruck (gespeicherte Groesse von segments_json + Laufzahl + On-Foil-Zeit + Trim — billig, ohne den Text zu
# entpacken; eine Reanalyse oder ein neuer Zuschnitt aendert ihn); je Worker, ohne Ablauf,
# bei zu vielen Eintraegen einmal geleert.
_SPANNEN: dict[tuple[int, str], tuple[float, float] | None] = {}
_SPANNEN_MAX = 200_000


def _spanne_merken(sid: int, pruef: str, segs_json: str) -> None:
    try:
        segs = json.loads(segs_json)
    except (ValueError, TypeError):
        segs = None
    if len(_SPANNEN) >= _SPANNEN_MAX:
        _SPANNEN.clear()
    _SPANNEN[(sid, pruef)] = ((min(float(x.get("t_start_ms") or 0) for x in segs),
                               max(float(x.get("t_end_ms") or 0) for x in segs)) if segs else None)


def _time_rows(db: Session, spot: str | None, viewer_id: int | None, accel_only: bool, sport: str,
               cache: dict | None, foil_band: str = "all", nur_gps: bool = False) -> list[tuple]:
    """Basisdaten fuer Early Bird / Night Owl: je Community-Session EINE Zeile mit den beiden
    Sekundenwerten seit lokaler Mitternacht, fertig gerechnet.

    Hier lag die Bremse des Rekord-Endpunkts (Jans Messung 18.08.: 747 ms): `_time_record` zog
    fuer JEDE Session den kompletten `segments_json`-Blob und dekodierte ihn in Python -- und das
    zehnmal, weil zwei Zeit-Metriken ueber fuenf Zeitraeume je einzeln liefen. Nachgemessen mit
    cProfile: 3520 `json.loads` = 197 ms, ein Drittel des ganzen Endpunkts, plus zehnmal dieselbe
    schwere Abfrage (12,9 ms/Stk). Der Zeitraum aendert an den Sekundenwerten nichts, nur an der
    Auswahl -- also einmal alles laden und je Zeitraum in Python filtern (Schluessel `cache`).
    """
    # `foil_band` MUSS im Schluessel stehen: sonst liefert eine zweite Abfrage im selben Request
    # die Zeilen des ersten Bandes zurueck. Heute ist das Band je Request konstant, aber genau so
    # entstehen stille Fehler, sobald jemand mehrere Baender in einem Aufruf rechnet.
    key = ("time_rows", spot, viewer_id, accel_only, sport, foil_band, nur_gps)
    if cache is not None and key in cache:
        return cache[key]
    # Nur einen Fingerabdruck der Laeufe holen; den Text selbst nur fuer Sessions, deren Spanne noch nicht gemerkt ist
    # (`_SPANNEN`) — die Uebertragung aller segments_json war nach dem Merken der groesste Rest (03.11.2026).
    q = _community(db.query(S.id, S.started_at, S.trim_start_ms, S.place_lat, S.place_lon,
                            NAME, S.place_name, U.avatar_url, AR.track_preview,
                            func.concat_ws(":", func.pg_column_size(AR.segments_json), AR.num_runs,
                                           AR.foiling_time_s, S.trim_start_ms),
                            AR.lauf_start_at, AR.lauf_ende_at),
                   viewer_id, accel_only, sport, nur_gps=nur_gps)
    q = _band_filter(db, q, foil_band, viewer_id or 0)
    # „Ort verbergen" (Security-Review 29.10.2026): Early Bird/Night Owl SIND Ortszeit — der Wert neben
    # der UTC-Startzeit verraet den Laengengrad. Verborgene Aufnahmen halten deshalb keinen Zeit-Rekord.
    q = q.filter(not_(_verborgen_cond(db)))
    # „Uhrzeit verbergen" (17.11.2026): Early Bird/Night Owl SIND die Uhrzeit — wer sie verbirgt, haelt keinen Zeit-Rekord.
    _zv_ids = zeitverbergen.nutzer_ids(db)
    if _zv_ids:
        q = q.filter(not_(S.user_id.in_(list(_zv_ids))))
    if spot is not None:
        q = q.filter(_spot_cond(spot, db))
    rows: list[tuple] = []
    alle = q.all()
    # Seit 03.11.2026 stehen die Lauf-Zeitpunkte in analysis_results (app/laufzeiten.py, von run_analysis gesetzt).
    # Nur wo sie fehlen (noch nicht nachgetragen), wird wie bisher aus segments_json gerechnet.
    pruef_je = {r[0]: r[9] for r in alle if r[9] and r[10] is None}
    fehlt = [sid for sid, p in pruef_je.items() if (sid, p) not in _SPANNEN]
    for i in range(0, len(fehlt), 1000):
        for sid, segs_json in (db.query(AR.session_id, AR.segments_json)
                               .filter(AR.session_id.in_(fehlt[i:i + 1000])).all()):
            if segs_json:
                _spanne_merken(sid, pruef_je[sid], segs_json)
    for sid, st, trim0, lat, lon, name, place, avatar, preview, pruef, lauf_a, lauf_e in alle:
        if st is None:
            continue
        if lauf_a is not None and lauf_e is not None:
            a_utc, e_utc = lauf_a, lauf_e
        else:
            spanne = _SPANNEN.get((sid, pruef)) if pruef else None
            if spanne is None:
                continue
            # Segment-Zeiten sind auf den Trim-Beginn re-based -> Offset zurueckrechnen.
            off_ms = (trim0 or 0)
            a_utc = st + timedelta(milliseconds=off_ms + spanne[0])
            e_utc = st + timedelta(milliseconds=off_ms + spanne[1])
        tz = tz_of(lat, lon)
        start_loc = a_utc.astimezone(tz)
        mitternacht = start_loc.replace(hour=0, minute=0, second=0, microsecond=0)
        end_loc = e_utc.astimezone(tz)
        rows.append((
            st, sid, name, place, avatar, preview, tz_name(lat, lon),
            (start_loc - mitternacht).total_seconds(),
            # Night Owl ueber Mitternacht bleibt >24 h (27:04 schlaegt 23:30, zaehlt zum Vortag).
            min(max((end_loc - mitternacht).total_seconds(), 0.0), 2 * 86400.0),
        ))
    if cache is not None:
        cache[key] = rows
    return rows


def _time_record(db: Session, metric: str, cut: datetime | None, spot: str | None = None, viewer_id: int | None = None, accel_only: bool = True, sport: str = "pumpfoil", cache: dict | None = None, foil_band: str = "all", nur_gps: bool = False) -> dict:
    """Early Bird / Night Owl in echter Spot-ORTSZEIT (inkl. Sommerzeit), Python-seitig.

    Wert = Sekunden seit lokaler Mitternacht des Starts. Gerechnet wird auf den LAUF-Zeiten
    (erster Lauf-Start bzw. letztes Lauf-Ende), NICHT auf started_at/ended_at der Aufnahme:
    die Rohzeiten enthalten Anfahrt/Heimweg und ignorieren Trim, ausgeschlossene Fenster und
    die Fremdkraft-Abtrennung — Session A stand als "Nachteule" da, weil die Aufnahme bis in die (Fall 2026-08-03-b)
    Nacht lief, obwohl der letzte echte Lauf Stunden frueher endete (Befund Jan, 03.08.).
    Sessions ohne Laeufe halten keinen Zeit-Rekord. Die Sekundenwerte kommen aus _time_rows().

    Gleichstand behaelt die ERSTE Zeile (strikter Vergleich) -- dieselbe Reihenfolge wie vorher,
    weil _time_rows die Zeilen in Abfragereihenfolge sammelt und hier nur gefiltert wird.
    """
    best: tuple | None = None
    for st, sid, name, place, avatar, preview, tzn, eb_val, no_val in _time_rows(
            db, spot, viewer_id, accel_only, sport, cache, foil_band, nur_gps):
        if cut is not None and st < cut:
            continue
        val = eb_val if metric == "early_bird" else no_val
        better = best is None or (val < best[0] if metric == "early_bird" else val > best[0])
        if better:
            best = (val, sid, st, name, place, avatar, preview, tzn)
    if best is None:
        return dict(_EMPTY_REC)
    val, sid, ts, name, place, avatar, preview, tzn = best
    return {
        "session_id": sid, "value": round(val, 2),
        "started_at": ts.isoformat() if ts else None, "run_idx": None,
        "name": name, "avatar_url": avatar, "spot": place or None, "track_preview": preview or None,
        "tz": tzn,
    }


def _fill_carve_cache(db: Session) -> None:
    """Fehlende `AnalysisResult.carve_*` einmalig nachrechnen — Voraussetzung für den Carve-Rekord.

    Der Cache wurde bisher NUR gefüllt, wenn der Besitzer seine eigene Startseite öffnete
    (`/carve-stats`). Für einen Community-Rekord reicht das nicht: er zählte sonst nur die Nutzer,
    die zufällig eingeloggt waren, und läge systematisch zu niedrig. Gemessen 16.08.: 628 von 1453
    community-sichtbaren Sessions ohne Cache, Nachrechnen 2,3 s für alle 628 (3,6 ms/Session).
    Danach bleibt nur der Zuwachs — `run_analysis` setzt den Cache bei Reanalyse/Trim auf NULL.

    Absichtlich NICHT nach Sportart/Zeitraum gefiltert: der Cache gehört zur Session, nicht zur
    Abfrage, sonst rechnet jede Filterkombination ihren eigenen Teil nach.
    """
    rows = (db.query(S.session_uuid, S.trim_start_ms, S.trim_end_ms, AR)
            .join(AR, AR.session_id == S.id)
            .filter(AR.carve_s.is_(None), S.deleted.isnot(True), S.flagged.isnot(True))
            .all())
    if not rows:
        return
    dirty = False
    for uuid, tstart, tend, ar in rows:
        counts = _count_carves(uuid, tstart, tend, ar.segments_json)
        if counts is None:
            continue
        ar.carve_s, ar.carve_m, ar.carve_l = counts
        dirty = True
    if dirty:
        db.commit()


def _carve_record(db: Session, cut: datetime | None, spot: str | None = None, viewer_id: int | None = None,
                  accel_only: bool = True, sport: str = "pumpfoil", cache: dict | None = None,
                  foil_band: str = "all", nur_gps: bool = False) -> dict:
    """Meiste Carves über 180° im Zeitraum — je NUTZER, nicht je Session (Jans Vorgabe 16.08.).

    „Über 180°" = die gespeicherten Kategorien m (180–360°) + l (>360°); s (90–180°) bleibt draußen.
    Anders als alle übrigen Rekorde ist das eine Summe über den Zeitraum und hängt an keiner
    einzelnen Session — deshalb ohne `session_id`, Datum, Spot und Streckenvorschau. Die Kachel
    zeigt nur Zahl und Nutzer; ohne `session_id` verlinkt sie auch nicht.
    """
    # Einmal je Request statt einmal je Zeitraum: der Cache gehoert zur Session, nicht zur Abfrage,
    # und der Aufruf ist idempotent. Er lief bisher fuenfmal pro Rekord-Seite und stellte viermal
    # nur dieselbe Frage „fehlt noch was?" — gemessen 5x 5,5 ms.
    if cache is None or "carve_cache" not in cache:
        _fill_carve_cache(db)
        if cache is not None:
            cache["carve_cache"] = True
    total = func.coalesce(func.sum(AR.carve_m + AR.carve_l), 0)
    q = _community(db.query(NAME, U.avatar_url, total, U.id), viewer_id, accel_only, sport, nur_gps=nur_gps)
    q = _band_filter(db, q, foil_band, viewer_id or 0)
    q = q.filter(AR.carve_m.isnot(None))
    if cut is not None:
        q = _ab(q, cut, S.started_at)
    if spot is not None:
        q = q.filter(_spot_cond(spot, db))
    row = q.group_by(U.id, U.display_name, U.avatar_url).order_by(total.desc(), func.lower(NAME).asc(), U.id.asc()).first()
    if row is None or not row[2]:
        return dict(_EMPTY_REC)
    name, avatar, val, uid = row
    return {**_EMPTY_REC, "value": float(int(val)), "name": name, "avatar_url": avatar, "user_id": uid}


# Ab so vielen Fahrern bzw. Teams steht eine Region zur Wahl. Zuerst 3 bzw. 2 wie die Foil-Baender; Jan, 05.11.2026:
# „ich denke 1 reicht immer" — Deutschland fehlte mit zwei Fahrern, und solange erst wenige ihre Nationalitaet angeben,
# soll jedes Land mit jemandem darin wählbar sein.
REGION_MIN_FAHRER = 1
REGION_MIN_TEAMS = 1


@router.get("/regionen")
def community_regionen(period: str = "10d", sport: str = "pumpfoil",
                       user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Waehlbare Regionen fuer die Rangliste (05.11.2026, app/regionen.py): Kontinente und Laender, in denen im
    Zeitraum mindestens REGION_MIN_FAHRER Fahrer mit dieser Nationalitaet eine Session haben oder mindestens
    REGION_MIN_TEAMS Teams dieser Herkunft in der Team-Bestenliste stehen. Dazu die eigene Nationalitaet (fuer den
    Hinweis „gib deine Nationalitaet an")."""
    from collections import Counter
    from .. import teams as T
    # Immer Allzeit (Jan, 05.11.2026: „warum nicht immer allzeit im laenderfilter?"): sonst verschwand ein Land aus der
    # Auswahl, sobald dort im gewaehlten Zeitraum niemand gefahren war. `period` bleibt als Parameter fuer alte Clients.
    period = "all"
    q = _community(db.query(S.user_id), user.id, False, sport).distinct()
    cut = _cutoff(period)
    if cut is not None:
        q = _ab(q, cut, S.started_at)
    laender = regionen.laender(db)
    fahrer: Counter = Counter()
    for (uid,) in q.all():
        land = laender.get(uid)
        if land:
            fahrer[land] += 1
            if regionen.KONTINENT.get(land):
                fahrer[regionen.KONTINENT[land]] += 1
    teams: Counter = Counter()
    for z in T.vergleich(db, period, 5, sport):
        land = (z.get("land") or "")
        if not land or land == "k:earth":
            continue
        teams[land] += 1
        if not land.startswith("k:") and regionen.KONTINENT.get(land):
            teams[regionen.KONTINENT[land]] += 1
    keys = [k for k in (*regionen.KONTINENTE, *sorted(set(fahrer) | set(teams)))
            if (k.startswith("k:") or k in regionen.KONTINENT)
            and (fahrer[k] >= REGION_MIN_FAHRER or teams[k] >= REGION_MIN_TEAMS)]
    return {"regionen": [{"key": k, "fahrer": fahrer[k], "teams": teams[k]} for k in dict.fromkeys(keys)],
            "ich": laender.get(user.id)}


@router.get("/sports")
def community_sports(
    accel_only: bool = False, spot: str | None = None, mix: bool = False,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Sportarten, für die es überhaupt etwas zu zeigen gibt: mindestens EIN Lauf, all time
    (Jans Vorgabe — „nur die mit mind. einem lauf all time in der selectbox mit anzeigen").

    Ohne diese Einschränkung stünden neun Kategorien in der Auswahl, von denen acht leer sind.
    Gezählt wird über denselben Community-Filter wie die Rekorde, damit die Auswahl nicht Sportarten
    anbietet, deren Sessions gar nicht sichtbar sind (versteckte Konten, unklassifiziert, Datenmüll).
    """
    # Stillgelegte Kategorien mitzaehlen: sonst verschwinden deren Altbestaende aus jeder
    # Kategorie-Ansicht, sobald eine Kategorie umbenannt/aufgeteilt wird (05.08.: wake ->
    # wakethief/towed/surf_wave). Sie stehen weiter zur Auswahl, solange es dort Laeufe gibt.
    from .sessions import SPORTS, SPORTS_LEGACY
    out = []
    if spot:
        # `spot` (28.10.2026): die Sportarten DIESES Spots fuer die Filter-Knoepfe der Spot-Seite (Jan:
        # „die buttons sind ja jetzt die generellen filter"). Gezaehlt werden SESSIONS ueber denselben
        # Community-Filter und dieselbe Spot-Bedingung wie die Rekorde am Spot — nicht Laeufe: eine
        # Lowkite-Session ohne Foil-Zeit hat 0 Laeufe, steht aber in den Rekorden (Puls, Fahrt) und
        # soll sich filtern lassen.
        cond = _spot_cond(spot, db)
        for sp in (*SPORTS, *SPORTS_LEGACY):
            n = (_community(db.query(func.count(S.id)), user.id, accel_only, sp).filter(cond).scalar() or 0)
            if int(n) > 0:
                out.append({"sport": sp, "runs": 0, "sessions": int(n)})
        return _mixe_dazu(out, mix, "sessions")
    for sp in (*SPORTS, *SPORTS_LEGACY):
        n = (_community(db.query(func.coalesce(func.sum(AR.num_runs), 0)), user.id, accel_only, sp)
             .scalar() or 0)
        if int(n) > 0:
            out.append({"sport": sp, "runs": int(n)})
    return _mixe_dazu(out, mix, "runs")


def _mixe_dazu(out: list[dict], mix: bool, feld: str) -> list[dict]:
    """`mix=1` (08.11.2026): gemischte Ansichten (app/sportmix.py) anhaengen, wenn ALLE Teile vorkommen — nur auf
    Anfrage, aeltere Apps kennen den Schluessel `pumpfoil+foil_scoot` nicht und zeigten ihn roh."""
    if not mix:
        return out
    je = {x["sport"]: x for x in out}
    for m in sportmix.angeboten(je):
        teile = sportmix.teile(m)
        out.append({"sport": m, "teile": list(teile), "runs": sum(je[t]["runs"] for t in teile),
                    **({"sessions": sum(je[t].get("sessions", 0) for t in teile)} if feld == "sessions" else {})})
    return out


# --- Foil-Baender: „vergleichbare Foils" fuer Rekorde und Bestenlisten -----------------------
#
# Warum es diese Baender GIBT und warum sie so aussehen (gemessen am Bestand, 01.09.2026, 1043
# Sessions mit hinterlegtem Foil):
#
#   * **Flaeche und Streckungsverhaeltnis (AR) sind UNABHAENGIG voneinander: r = -0,12.** Aus der
#     Flaeche folgt praktisch nichts ueber die AR. Innerhalb von 1800–2000 cm² laeuft die AR von
#     4,4 bis 20,1 — ein 1500er mit AR 17,5 und ein 1450er mit AR 7,1 sind bei fast gleicher
#     Flaeche voellig verschiedene Fluegel. Nur nach Flaeche zu gruppieren wirft also Dinge
#     zusammen, die nichts miteinander zu tun haben.
#   * **Feste AR-Baender funktionieren trotzdem nicht:** unter 9 -> 46 Sessions, 9–13 -> 822,
#     13–16 -> 70, ueber 16 -> 105. Ein Riesen-Eimer und drei Kruemel.
#   * Deshalb ist das Kernstueck **`mine`**: ±15 % Flaeche UND ±2 AR um das eigene Foil. Fuer die
#     acht meistgefahrenen Fluegel ergibt das Gruppen von 317–466 Sessions aus 10–25 Varianten —
#     gross genug fuer Rekorde, eng genug fuer Vergleichbarkeit. Ohne die AR-Bedingung wachsen
#     dieselben Gruppen auf 468–761 Sessions mit AR 4,4–21,0, also auf Beliebigkeit.
#     Das sind gleichzeitig die „ueberlappenden Baender" — pro Nutzer gerechnet statt aus einer
#     Liste gewaehlt, damit niemand am Rand eines festen Bandes haengt.
#   * Die festen Klassen sind nur zum Stoebern da (und fuer Nutzer ohne hinterlegtes Foil). Sie
#     liegen bei 1600–2400 cm², weil DORT die Flotte faehrt: 81 % aller Sessions, Median 1800 cm².
#   * `ar16` steht bewusst QUER zu den Flaechenklassen — High Aspect ist eine eigene Art zu fahren
#     (Gleiten, Downwind) und kommt in allen Groessen vor.
#
# ACHTUNG bei Aenderungen: die Grenzen wandern mit der Flotte. Die heute gefahrenen Fluegel sind
# nicht die von 2027 — die Zahlen oben also nachrechnen (`scripts/foil-bands-check.py`), bevor
# jemand hier Grenzen verschiebt.
#
# Sessions OHNE hinterlegtes Foil fallen aus JEDEM Band ausser `all` heraus (der Join ist ein
# INNER JOIN). Das ist so gewollt und mit Jan abgesprochen — ohne Foil gibt es nichts zu
# vergleichen. Aktuell betrifft das 36 % der Sessions, deshalb nennt `/foil-bands` je Band die
# Sessionzahl, damit die Oberflaeche nicht in eine leere Auswahl fuehrt.
F = models.Foil
_AR = F.span_cm * F.span_cm / func.nullif(F.area_cm2, 0)

# Reihenfolge = Reihenfolge im Dropdown: das Nuetzlichste oben, Nischen unten.
FOIL_BANDS: list[dict] = [
    {"key": "all",  "art": "alle"},
    {"key": "mine", "art": "eigenes"},
    {"key": "a1600_2000", "art": "flaeche", "von": 1600, "bis": 2000},
    {"key": "a2000_2400", "art": "flaeche", "von": 2000, "bis": 2400},
    {"key": "a1200_1600", "art": "flaeche", "von": 1200, "bis": 1600},
    {"key": "ar16",       "art": "ar", "von": 16, "bis": None},
    {"key": "a0_1200",    "art": "flaeche", "von": None, "bis": 1200},
    {"key": "ar0_9",      "art": "ar", "von": None, "bis": 9},
]
_BANDS_BY_KEY = {b["key"]: b for b in FOIL_BANDS}

# Fenster fuer „wie mein Foil".
MINE_FLAECHE_REL = 0.15
MINE_AR_ABS = 2.0


def _eigenes_foil(db: Session, user_id: int):
    """Das Referenz-Foil fuer `mine`: das Standard-Foil aus den Einstellungen, sonst das am
    haeufigsten gefahrene. Liefert die Foil-Zeile oder None."""
    u = db.get(models.User, user_id)
    if u is not None and u.settings_json:
        try:
            fid = (json.loads(u.settings_json) or {}).get("foil_id")
        except ValueError:
            fid = None
        if fid:
            f = db.get(models.Foil, int(fid))
            if f is not None and f.area_cm2 and f.span_cm:
                return f
    # Rueckfall: das meistgefahrene eigene Foil mit vollstaendigen Massen.
    row = (db.query(models.Foil, func.count(S.id).label("n"))
           .join(S, S.foil_id == models.Foil.id)
           .filter(S.user_id == user_id, S.deleted.isnot(True), S.is_pumpfoil.is_(True),
                   models.Foil.area_cm2.isnot(None), models.Foil.span_cm.isnot(None))
           .group_by(models.Foil.id).order_by(func.count(S.id).desc()).first())
    return row[0] if row else None


def _band_filter(db: Session, query, band: str, viewer_id: int):
    """Ein Foil-Band auf eine mit `_community()` gebaute Query legen. `all`/unbekannt = unveraendert.

    Zusaetzlich zu den festen Baendern versteht `band` die Form **`foil:<id>`** = genau DIESES
    Foil. Damit bekommt die Foil-Detailseite ihre Rekorde ohne einen zweiten Endpunkt: alle
    Rekord-Abfragen laufen ohnehin durch diese Funktion (`_record_entry`, `_time_record`,
    `_carve_record`), ein neuer Parameter haette drei Signaturen geaendert (Nutzer-Vorschlag
    04.09.: „make the foil model clickable" + Jan: die Rekord-Tabs fuer genau dieses Foil).
    """
    roh = (band or "all").strip()
    if roh.startswith("foil:"):
        try:
            fid = int(roh.split(":", 1)[1])
        except ValueError:
            return query
        return query.join(F, S.foil_id == F.id).filter(F.id == fid)
    b = _BANDS_BY_KEY.get(roh)
    if b is None or b["art"] == "alle":
        return query
    q = query.join(F, S.foil_id == F.id).filter(F.area_cm2.isnot(None), F.span_cm.isnot(None))
    if b["art"] == "flaeche":
        if b.get("von") is not None:
            q = q.filter(F.area_cm2 >= b["von"])
        if b.get("bis") is not None:
            q = q.filter(F.area_cm2 < b["bis"])
        return q
    if b["art"] == "ar":
        if b.get("von") is not None:
            q = q.filter(_AR >= b["von"])
        if b.get("bis") is not None:
            q = q.filter(_AR < b["bis"])
        return q
    # `mine`
    f = _eigenes_foil(db, viewer_id)
    if f is None:
        # Kein eigenes Foil hinterlegt: NICHTS zurueckgeben statt heimlich alles — sonst stuende
        # unter „wie mein Foil" die Rekordliste aller Fluegel.
        return q.filter(F.id.is_(None))
    a, ar = float(f.area_cm2), float(f.span_cm) ** 2 / float(f.area_cm2)
    return q.filter(F.area_cm2 >= a * (1 - MINE_FLAECHE_REL), F.area_cm2 <= a * (1 + MINE_FLAECHE_REL),
                    _AR >= ar - MINE_AR_ABS, _AR <= ar + MINE_AR_ABS)


@router.get("/foil-bands")
def foil_bands(accel_only: bool = True, sport: str = "pumpfoil",
               _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Die Baender fuer das Dropdown — MIT Sessionzahl und Fahrerzahl je Band.

    Die Oberflaeche soll nicht in eine leere Auswahl fuehren: ein Rekord aus zwei Fahrern ist
    keiner. Die Zahlen kommen deshalb vom Server und nicht aus fest verdrahteten Annahmen.
    `von`/`bis` und das aufgeloeste `mine`-Fenster gehen mit, damit die Beschriftung die echten
    Grenzen nennen kann.
    """
    eigen = _eigenes_foil(db, _user.id)
    out = []
    for b in FOIL_BANDS:
        q = _band_filter(db, _community(db.query(func.count(S.id), func.count(func.distinct(S.user_id))),
                                        _user.id, accel_only, sport), b["key"], _user.id)
        n, fahrer = q.first() or (0, 0)
        e = {"key": b["key"], "art": b["art"], "sessions": int(n or 0), "fahrer": int(fahrer or 0),
             "von": b.get("von"), "bis": b.get("bis")}
        if b["key"] == "mine" and eigen is not None:
            a = float(eigen.area_cm2)
            ar = float(eigen.span_cm) ** 2 / a
            e["foil"] = f"{eigen.brand} {eigen.model} {eigen.size}".strip()
            e["von"] = round(a * (1 - MINE_FLAECHE_REL))
            e["bis"] = round(a * (1 + MINE_FLAECHE_REL))
            e["ar_von"] = round(ar - MINE_AR_ABS, 1)
            e["ar_bis"] = round(ar + MINE_AR_ABS, 1)
        out.append(e)
    return out


_rec_lock = threading.Lock()
_rec_cache: dict[tuple, tuple[float, dict]] = {}
_REC_TTL = 300.0   # 5 min, wie bei /stats
_REC_MAX = 64      # Deckel: Spot-Rekorde koennen sonst beliebig viele Schluessel erzeugen


@router.get("/records")
@zeitverbergen.antwort
def community_records(accel_only: bool = True, sport: str = "pumpfoil", foil_band: str = "all",
                      spot: str | None = None, period: str | None = None,
                      _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """`spot`: Rekorde NUR an diesem Spot (numerisch = `spot_id`, sonst `place_name`, s.
    `_spot_cond`). Serverseitig war dafuer nichts zu bauen — `_record_entry`, `_time_record` und
    `_carve_record` kennen den Parameter seit jeher, nur dieser Endpunkt reichte ihn nicht durch
    (Nutzer-Idee aus dem Feedback, Jan 06.09.2026: dieselben Rekorde je Spot).

    `period`: NUR diesen Zeitraum berechnen. Die Antwort behaelt die Form `{zeitraum: {...}}`,
    enthaelt dann aber nur den einen Schluessel. Ohne Angabe kommen weiter alle fuenf — alte
    Clients merken nichts.

    Zwei Sparmassnahmen, beide am 16.09.2026 nachgemessen (Jan: „dieser Aufruf dauert 1,25s"):

    1. NUR DER ANGEZEIGTE ZEITRAUM. Die Seite zeigt immer genau einen (`data[period]`), geliefert
       wurden alle fuenf — 268 KB roh / 50 KB gzip / 254 ms, davon vier Fuenftel ungesehen.
       Nebenbei: `365d` und `all` sind Byte fuer Byte gleich, solange das Projekt juenger als ein
       Jahr ist.
    2. SERVER-CACHE, 5 Minuten. Vorher rechnete jeder Request alles neu, fuer jeden Nutzer
       einzeln. Der Schluessel enthaelt alle Filter; `viewer_id` NICHT — es beeinflusst das
       Ergebnis nur bei versteckten Konten (`or_(U.hidden.isnot(True), U.id == viewer_id)`),
       und die gehen deshalb am Cache vorbei statt ihn zu vergiften.
    """
    zeitraeume = [period] if period in PERIODS else list(PERIODS_ALT)
    key = (accel_only, sport, foil_band, spot, tuple(zeitraeume), regionen.aktuell())
    # Versteckte Konten und die Ansicht „Freunde" (haengt am Betrachter) gehen am Cache vorbei.
    versteckt = bool(getattr(_user, "hidden", False)) or nur_freunde()
    jetzt = time.monotonic()
    if not versteckt:
        with _rec_lock:
            treffer = _rec_cache.get(key)
            if treffer and jetzt - treffer[0] < _REC_TTL:
                return treffer[1]

    # EIN Cache fuer den ganzen Request: die Zeit-Metriken teilen sich damit ihre Basisdaten
    # ueber alle fuenf Zeitraeume (s. _time_rows).
    cache: dict = {}
    extra = _extra_metriken(sport)
    out = {p: {m: _record_entry(db, m, _cutoff(p), spot=spot, viewer_id=_user.id,
                                accel_only=accel_only, sport=sport,
                                cache=cache, foil_band=foil_band) for m in METRICS + tuple(extra)}
           for p in zeitraeume}
    _sport_rekorde_dazu(db, out, sport, spot, _user.id, accel_only, foil_band)
    try:  # Federation: hoehere Partner-Werte ersetzen den Eintrag
        from ..federation.bestenlisten import rekorde_dazu as _fed_rekorde
        _fed_rekorde(db, out, sport, accel_only, spot, foil_band)
    except Exception:  # noqa: BLE001 — Partner-Daten duerfen die eigenen Rekorde nie kosten
        logging.getLogger(__name__).exception("Federation: Rekorde der Partner nicht eingerechnet")
    mix_abzeichen(db, sport, [v for rek in out.values() if isinstance(rek, dict) for v in rek.values()])
    # Quellen klein unter den Kacheln (s. quellen): aus welchen Geraeten/Diensten die gezeigten Rekorde stammen.
    for p, rek in out.items():
        if isinstance(rek, dict):
            rek["quellen"] = quellen(db, session_ids=[v.get("session_id") for v in rek.values() if isinstance(v, dict)])

    if not versteckt:
        with _rec_lock:
            if len(_rec_cache) >= _REC_MAX:
                for k, (t0, _v) in list(_rec_cache.items()):
                    if jetzt - t0 >= _REC_TTL:
                        _rec_cache.pop(k, None)
                if len(_rec_cache) >= _REC_MAX:
                    _rec_cache.clear()
            _rec_cache[key] = (jetzt, out)
    return out


def _extra_metriken(sport: str) -> tuple:
    """Spalten-Rekorde, die nur fuer eine Sportart-Gruppe bzw. Sportart gelten (session_total, Wellen)."""
    if sport == "all":
        return ()
    return (tuple(METRICS_JE_GRUPPE.get(sportprofil.profil(sport)["gruppe"], ()))
            + tuple(METRICS_JE_SPORT.get(sportmix.gueltig(sport, sport), ())) + SPRINT_METRIKEN)


def _sport_rekorde_dazu(db: Session, out: dict, sport: str, spot: str | None, viewer_id: int,
                        accel_only: bool, foil_band: str, perioden: dict | None = None) -> None:
    """Rekorde je Sportart aus den Anzeige-Caches (app/sportrekorde.py) in `out[periode]` einhaengen.
    Dieselben Sichtbarkeits-Filter wie alle Rekorde (`_community`), dieselben Zeitraeume und Spots."""
    from .. import sportrekorde
    metriken = sportrekorde.JE_SPORT.get(sport)
    if not metriken:
        return
    q = _community(db.query(S.id, S.started_at, NAME, S.place_name, U.avatar_url, AR.track_preview,
                            S.place_lat, S.place_lon, U.id, S.ort_sichtbarkeit), viewer_id, accel_only, sport)
    q = _band_filter(db, q, foil_band, viewer_id or 0)
    if spot is not None:
        q = q.filter(_spot_cond(spot, db))
    zeilen = q.all()
    merk: dict = {}
    for p in out:
        cut = (perioden or {}).get(p, _cutoff(p)) if perioden else _cutoff(p)
        auswahl = [z for z in zeilen if _drin(z[1], cut)]
        for m in metriken:
            b = sportrekorde.bestes(db, m, auswahl, merk)
            if b is None:
                out[p][m.key] = dict(_EMPTY_REC)
                continue
            (wert, n), (sid, ts, name, place, avatar, preview, lat, lon, uid, sicht) = b
            spot_aus, tz_aus = _ort(db, sicht, uid, place, lat, lon)
            out[p][m.key] = {"session_id": sid, "value": round(float(wert), 3),
                             # Quoten: Anzahl der Manoever/Versuche dazu („100 % von 146", 20.10.2026)
                             "anzahl": int(n) if m.quote else None,
                             "started_at": ts.isoformat() if ts else None, "run_idx": None,
                             "name": name, "avatar_url": avatar, "user_id": uid, "spot": spot_aus,
                             "track_preview": preview or None, "tz": tz_aus}


@router.get("/start-success")
def start_success(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """PERSÖNLICH: Start-Erfolgsquote je Zeitfenster, ausgerichtet an den TATSÄCHLICH aufgezeichneten
    Läufen: **Erfolg = ein Startversuch, der es als echter Lauf in die Session geschafft hat.**
    total = Zahl der Startversuche (attempts-Preset, start_attempts_json: lockere Erkennung ab ~8 km/h,
    keine Landgänge, erfasst auch kurze Fehlstarts); success = Zahl der kanonischen Läufe (segments_json,
    deckt sich mit dem, was der Nutzer in der Session sieht), gedeckelt auf total. So z. B. 3 Läufe von
    6 Versuchen = 3/6 (nicht 5/6). Fallback ohne attempts-Daten: attempts = Läufe (-> 100 %). Keine
    DB-Writes, beeinflusst keine anderen Stats."""
    import json as _json
    cuts = {p: _cutoff(p) for p in PERIODS}
    agg = {p: [0, 0] for p in PERIODS}   # [total_attempts, success_runs]
    # NUR Pumpfoil-Sessions. Startversuche gibt es sonst nicht: die Erkennung sucht das
    # Anschieben und Aufsteigen aus eigener Kraft, und beim Wingfoilen oder am Seil ist ein Start
    # etwas voellig anderes — ein langer Lauf sieht fuer sie wie ein langer Startversuch aus.
    # Anlass: Feedback von Fahrer A zu Session A (08.09.2026), die sport_class="wingfoil" traegt und (Fall 2026-09-08-e)
    # deren Laeufe in seine persoenliche Quote gezaehlt haben. Dieselbe Bedingung wie bei den
    # Rekorden und Bestenlisten oben (Zeile 135): NULL gilt als Pumpfoil, und Datenmuell
    # (data_quality != ok) zaehlt ohnehin nirgends.
    rows = (db.query(S.started_at, AR.start_attempts_json, AR.segments_json)
            .join(AR, AR.session_id == S.id)
            .filter(S.user_id == user.id, S.deleted.isnot(True),
                    or_(S.sport_class.is_(None), S.sport_class == "pumpfoil"),
                    or_(S.data_quality.is_(None), S.data_quality == "ok")).all())
    for started_at, attempts_json, segs_json in rows:
        try:
            n_run = len(_json.loads(segs_json) or []) if segs_json else 0
            n_att = len(_json.loads(attempts_json) or []) if attempts_json else n_run  # Fallback: = Läufe
        except Exception:
            continue
        if n_att <= 0:
            continue
        n_succ = n_run if n_run < n_att else n_att   # Erfolg = echte Läufe (auf Versuche gedeckelt)
        sa = started_at
        if sa is not None and sa.tzinfo is None:
            sa = sa.replace(tzinfo=timezone.utc)
        for p, cut in cuts.items():
            if _drin(sa, cut):
                agg[p][0] += n_att
                agg[p][1] += n_succ
    windows = {}
    for p in PERIODS:
        tot, succ = agg[p]
        windows[p] = {"total": tot, "success": succ, "failed": tot - succ,
                      "rate": round(100 * succ / tot) if tot else None}
    # threshold_m nur noch für Client-Kompat (die neue Quote ist lauf-/versuchszahlbasiert, nicht
    # distanzschwellenbasiert). Kann später aus der UI raus.
    return {"threshold_m": 0, "windows": windows}


def _count_carves(uuid: str, tstart, tend, segs_json) -> tuple[int, int, int] | None:
    """Carves einer Session je Kategorie (s=90–180°, m=180–360°, l=>360°) aus GPS zählen.
    Gleiche Erkennung wie /sessions/{id}/carves (getrimmt + Segment-gebunden + Speed-Gate 2,2 m/s).

    `(0, 0, 0)` = sicher keine Carves, `None` = nicht ermittelbar (nicht cachebar). Der Unterschied
    zählt: OHNE SEGMENTE gibt es definitionsgemäß keine Carves — die Erkennung läuft ausschließlich
    innerhalb der Läufe. Das ist kein fehlender Wert, sondern eine 0, und sie gehört in den Cache.
    Gemessen 16.08. über den Bestand: von 628 ungecachten Community-Sessions sind 337 genau dieser
    Fall (0 Segmente), 291 zählbar, KEINE mit fehlendem GPS. Gäbe man dafür None zurück, würden
    diese 337 bei jedem Aufruf neu geprüft und blieben ewig ungecacht."""
    import json as _json
    import numpy as np
    from .. import storage
    from .sessions import _turn_events, _hav_m
    if not segs_json:
        return (0, 0, 0)
    try:
        segs = _json.loads(segs_json)
    except Exception:
        return None
    if not segs:
        return (0, 0, 0)
    try:
        gps = storage.load_gps(uuid)
    except Exception:
        return None
    lo = tstart if tstart is not None else (gps[0][0] if gps else 0)
    hi = tend if tend is not None else (gps[-1][0] if gps else 0)
    gps = [r for r in gps if lo <= r[0] <= hi]
    if len(gps) < 4:
        return None
    lat = np.array([r[1] for r in gps]); lon = np.array([r[2] for r in gps])
    t = np.array([r[0] for r in gps], dtype=float)
    nlast = len(gps) - 1

    def mps(a, b):
        dt = (t[b] - t[a]) / 1000.0
        return sum(_hav_m(lat, lon, x, x + 1) for x in range(a, b)) / dt if dt > 0 else 0.0
    sc = mc = lc = 0
    for sg in segs:
        r0 = max(0, sg["i_start"]); r1 = min(sg["i_end"], nlast)
        if r1 - r0 < 2:
            continue
        for c0, c1, rot in _turn_events(lat, lon, r0, r1):
            if mps(c0, c1) < 2.2:
                continue
            m = abs(rot)
            if m < 180:
                sc += 1
            elif m < 360:
                mc += 1
            else:
                lc += 1
    return sc, mc, lc


@router.get("/carve-stats")
def carve_stats(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """PERSÖNLICH: Carve-Anzahl je Grad-Kategorie (s=90–180°, m=180–360°, l=>360°) je Zeitfenster.
    Die drei Zahlen je Session werden gecacht (AnalysisResult.carve_*), NULL = einmalig aus GPS
    berechnet + gespeichert (Kategorien sind fix, kein User-Setting). run_analysis/Trim setzt den
    Cache zurück. Nicht in Community-Rekorde."""
    cuts = {p: _cutoff(p) for p in PERIODS}
    agg = {p: [0, 0, 0] for p in PERIODS}
    rows = (db.query(S.started_at, S.session_uuid, S.trim_start_ms, S.trim_end_ms,
                     AR.segments_json, AR)
            .join(AR, AR.session_id == S.id)
            .filter(S.user_id == user.id, S.deleted.isnot(True)).all())
    dirty = False
    for started_at, uuid, tstart, tend, segs_json, ar in rows:
        if ar.carve_s is None:
            counts = _count_carves(uuid, tstart, tend, segs_json)
            if counts is None:
                continue
            ar.carve_s, ar.carve_m, ar.carve_l = counts
            dirty = True
        sc, mc, lc = ar.carve_s, ar.carve_m, ar.carve_l
        if sc + mc + lc == 0:
            continue
        sa = started_at
        if sa is not None and sa.tzinfo is None:
            sa = sa.replace(tzinfo=timezone.utc)
        for p, cut in cuts.items():
            if _drin(sa, cut):
                agg[p][0] += sc; agg[p][1] += mc; agg[p][2] += lc
    if dirty:
        db.commit()
    return {"windows": {p: {"s": agg[p][0], "m": agg[p][1], "l": agg[p][2]} for p in PERIODS}}


@spot_router.get("/spot-records")
@zeitverbergen.antwort
def spot_records(
    spot: str, period: str = "all", accel_only: bool = True, sport: str = "pumpfoil",
    _user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    cut = _cutoff(period)
    cache: dict = {}   # s. _time_rows: Early Bird + Night Owl teilen sich die Basisdaten
    out = {m: _record_entry(db, m, cut, spot=spot, viewer_id=_user.id, accel_only=accel_only, sport=sport, cache=cache)
           for m in METRICS + tuple(_extra_metriken(sport))}
    # Rekorde je Sportart auch am Spot (20.10.2026), gleiche Form wie /records ohne Zeitraum-Ebene.
    tmp = {period: out}
    _sport_rekorde_dazu(db, tmp, sport, spot, _user.id, accel_only, "all", perioden={period: cut})
    mix_abzeichen(db, sport, list(tmp[period].values()))
    return tmp[period]


# Quellen einer Anzeige (Jan, 05.11.2026): klein unter Rekorden und Bestenlisten „Daten von Garmin · Apple Watch · …",
# wie die Quelle unter den Wetterdaten. Erfuellt Garmins Markenvorgabe fuer abgeleitete Daten (Garmin muss genannt sein,
# wenn Garmin-Daten drinstecken) und zeigt nebenbei, womit alles aufgezeichnet wird. Codes, die Oberflaeche uebersetzt
# nur „phone" und „file"; die Reihenfolge ist fest.
QUELLEN_REIHENFOLGE = ("garmin", "apple", "wear", "amazfit", "huawei", "polar", "suunto", "coros", "phone", "file")
_PLATTFORM_QUELLE = {"garmin": "garmin", "apple": "apple", "wear": "wear", "zepp": "amazfit", "huawei": "huawei",
                     "ios": "phone"}
_PRAEFIX_QUELLE = {"garmin": "garmin", "polar": "polar", "suunto": "suunto", "coros": "coros",
                   "fit": "file", "imp": "file", "gpx": "file", "tcx": "file"}


def quellen(db: Session, session_ids=None, user_ids=None, viewer_id=None, accel_only: bool = False,
            sport: str = "pumpfoil", cut=None, spot: str | None = None, foil_band: str = "all") -> list[str]:
    """Woher die Daten einer Anzeige stammen. `session_ids`: genau diese Sessions (Rekord-Kacheln). `user_ids`: diese
    Fahrer mit denselben Filtern wie die Bestenliste (welche ihrer Sessions zaehlen dort mit?)."""
    D = models.DeviceToken
    praefix = case((S.session_uuid.op("~")("^[a-z]+-"), func.split_part(S.session_uuid, "-", 1)), else_="")
    if session_ids is not None:
        ids = [i for i in session_ids if i]
        if not ids:
            return []
        q = db.query(D.platform, D.label, praefix).select_from(S).outerjoin(D, D.id == S.device_id).filter(S.id.in_(ids))
    else:
        if not user_ids:
            return []
        q = _community(db.query(D.platform, D.label, praefix), viewer_id, accel_only, sport).outerjoin(
            D, D.id == S.device_id).filter(S.user_id.in_(list(user_ids)))
        q = _band_filter(db, q, foil_band, viewer_id)
        if cut is not None:
            q = _ab(q, cut, S.started_at)
        if spot:
            q = q.filter(_spot_cond(spot, db))
    gefunden: set[str] = set()
    for plattform, label, pf in q.distinct().all():
        if plattform in _PLATTFORM_QUELLE:
            gefunden.add(_PLATTFORM_QUELLE[plattform])
        elif plattform is None and label and "phone" in label.lower():
            gefunden.add("phone")                     # Android-Handy-Recorder: Geraet ohne Plattform, Label „Phone"
        elif pf in _PRAEFIX_QUELLE:
            gefunden.add(_PRAEFIX_QUELLE[pf])
    return [k for k in QUELLEN_REIHENFOLGE if k in gefunden]


def import_geraet(session_uuid, device_model):
    """Wie sessions.import_geraet (dort die Begruendung); hier verzoegert importiert, sessions importiert community."""
    from .sessions import import_geraet as _f
    return _f(session_uuid, device_model)


def _laender(db: Session, uids: set[int]) -> dict[int, str]:
    """Nationalitaet (ISO-Code aus den Einstellungen) je Nutzer — nur gesetzte."""
    if not uids:
        return {}
    aus: dict[int, str] = {}
    for uid, sj in db.query(U.id, U.settings_json).filter(U.id.in_(uids)).all():
        try:
            land = (json.loads(sj) if sj else {}).get("land") or ""
        except (ValueError, TypeError):
            land = ""
        if land:
            aus[uid] = land
    return aus


# ------------------------------------------------------------------- Leaders ----
def rang_tag(t) -> str:
    """Gleichstand-Schluessel der Bestenlisten: der TAG der Session (UTC). Nur der Tag, weil die Uhrzeit verborgen sein
    kann (zeitverbergen) und Partner-Knoten fremde Startzeiten nur grob kennen — so rechnet jeder Knoten gleich."""
    if t is None:
        return "9999"
    if isinstance(t, str):
        return t[:10]
    if t.tzinfo is not None:
        t = t.astimezone(timezone.utc)
    return t.strftime("%Y-%m-%d")


def rang_schluessel(x: dict, key: str) -> tuple:
    """Sortierung einer Bestenlisten-Zeile: Wert absteigend, dann Tag (frueher zuerst), dann Name ohne Gross/klein."""
    return (-(x.get(key) or 0), x.get("_tag") or "9999", (x.get("name") or "").casefold())


FREUNDE_MAX = 10      # Freunde unter Platz 10 je Liste (04.12.2026)


@router.get("/leaders")
def leaders(period: str = "all", accel_only: bool = True, sport: str = "pumpfoil", foil_band: str = "all",
            spot: str | None = Query(None),
            _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """`spot`: dieselben Bestenlisten nur an einem Spot (Spot-Seite, Jan 02.11.2026)."""
    cut = _cutoff(period)
    q = _community(db.query(
        NAME, U.avatar_url, U.id,
        func.count(S.id), func.coalesce(func.sum(AR.num_runs), 0),
        func.count(func.distinct(func.nullif(S.place_name, ""))),
        func.coalesce(func.sum(PA.col_pump_count()), 0),
        # On-Foil-Strecke und -Zeit (Jan, 01.11.2026) — zaehlen auch GPS-only-Fahrten, die keine Pumps haben. Je
        # zweimal: der beste EINZELNE Lauf (dieselben Spalten wie die Rekorde) und die Summe ueber den Zeitraum.
        func.coalesce(func.sum(AR.foiling_distance_m), 0), func.coalesce(func.sum(AR.foiling_time_s), 0),
        func.coalesce(func.max(REC_COL["distance"][0]), 0), func.coalesce(func.max(REC_COL["duration"][0]), 0),
        # Laengste ganze Fahrt (Gesamtstrecke) — bei Wind/Paddeln die Hauptzahl, wie der erste Rekord dort.
        func.coalesce(func.max(REC_COL["session_total"][0]), 0),
        # Fliegende Sprints (17.11.2026), Plausibilitaet wie bei den Rekorden (s. _sprint_plausibel).
        func.coalesce(func.max(_sprint_plausibel("sprint_100m")), 0),
        func.coalesce(func.max(_sprint_plausibel("sprint_60s")), 0),
        func.max(S.started_at),
    ), _user.id, accel_only, sport)
    q = _band_filter(db, q, foil_band, _user.id)
    if cut is not None:
        q = _ab(q, cut, S.started_at)
    if spot:
        q = q.filter(_spot_cond(spot, db))
    rows = q.group_by(U.id, U.display_name, U.avatar_url).all()
    flat = [{"name": name or "—", "avatar_url": av, "user_id": uid, "sessions": int(ns), "runs": int(nr or 0),
             "spots": int(nsp or 0), "pumps": int(np or 0),
             "distance_m": round(float(dm or 0), 1), "time_s": round(float(ts or 0), 1),
             "run_distance_m": round(float(rd or 0), 1), "run_time_s": round(float(rt or 0), 1),
             "ride_total_m": round(float(gt or 0), 1),
             "sprint_100m_mps": round(float(s1 or 0), 3), "sprint_60s_mps": round(float(s6 or 0), 3),
             "_tag": rang_tag(zuletzt)}
            for name, av, uid, ns, nr, nsp, np, dm, ts, rd, rt, gt, s1, s6, zuletzt in rows]

    def mit_session(zeilen: list[dict], col) -> list[dict]:
        """Bester EINZELNER Lauf: die Session dazu, damit die Zeile direkt dorthin fuehrt (Jan, 01.11.2026). Dieselben
        Filter wie oben; je Zeile eine kleine Abfrage (hoechstens 10)."""
        aus = []
        for x in zeilen:
            qq = _band_filter(db, _community(db.query(S.id, S.started_at), _user.id, accel_only, sport), foil_band, _user.id)
            if cut is not None:
                qq = _ab(qq, cut, S.started_at)
            if spot:
                qq = qq.filter(_spot_cond(spot, db))
            # bei gleichem Bestwert die frueheste Session — ihr Tag ist der Gleichstand-Schluessel
            r = (qq.filter(S.user_id == x["user_id"])
                 .order_by(col.desc().nullslast(), S.started_at.asc().nullslast(), S.id.asc()).first())
            aus.append({**x, "session_id": r[0] if r else None, "_tag": rang_tag(r[1] if r else None)})
        return aus

    def top(key: str, col) -> list[dict]:
        """Top 10 mit fester Reihenfolge bei Gleichstand (Jan 21.11.2026: auf jedem Knoten dieselbe): Wert, dann wer ihn
        zuerst hatte (Tag: bei Summen die letzte Session im Zeitraum, beim Bestwert dessen Session), dann Name. Beim
        Bestwert steht die Session erst nach der Auswahl fest — darum alle Kandidaten bis zum Wert von Platz 10."""
        z = sorted((x for x in flat if x[key] > 0), key=lambda y: y[key], reverse=True)
        if col is not None:
            z = mit_session([x for x in z if len(z) <= 10 or x[key] >= z[9][key]], col)
        return sorted(z, key=lambda y: rang_schluessel(y, key))[:10]

    listen = {"sessions": ("sessions", None), "runs": ("runs", None), "spots": ("spots", None),
              "pumps": ("pumps", None), "distance": ("distance_m", None), "time": ("time_s", None),
              "run_distance": ("run_distance_m", REC_COL["distance"][0]),
              "run_time": ("run_time_s", REC_COL["duration"][0]),
              "ride_total": ("ride_total_m", REC_COL["session_total"][0])}
    # Sprints bei jeder Sportart (02.12.2026), nicht bei „all" — wie die Rekord-Kacheln (SPRINT_METRIKEN).
    if sport != "all":
        listen["sprint_100m"] = ("sprint_100m_mps", _sprint_plausibel("sprint_100m"))
        listen["sprint_60s"] = ("sprint_60s_mps", _sprint_plausibel("sprint_60s"))
    out: dict = {}
    for name, (key, col) in listen.items():
        out[name] = top(key, col)
    # Die eigene Zeile unter Platz 10 (Wunsch eines Nutzers, 01.11.2026): wer nicht unter den ersten 10 steht, sieht trotzdem
    # Rang und Wert. Rang = 1 + Zahl derer mit MEHR, damit Gleichstand ehrlich gezaehlt wird (heute 1 Session haben
    # oft Dutzende; die Stelle in der Sortierung waere dann Zufall, etwa 39). Steht man gleichauf mit der Liste,
    # zeigt die Zeile 11 statt eines kleinen Platzes, der unter Platz 10 wie ein Fehler aussaehe. Getrennter
    # Schluessel, damit aeltere Apps die Listen unveraendert lesen.
    ich = next((x for x in flat if x["user_id"] == _user.id), None)
    me: dict = {}
    for name, (key, col) in listen.items():
        if ich is None or ich[key] <= 0 or any(x["user_id"] == _user.id for x in out[name]):
            me[name] = None
            continue
        zeile = {**ich, "rank": max(11, 1 + sum(1 for x in flat if x[key] > ich[key]))}
        me[name] = mit_session([zeile], col)[0] if col is not None else zeile
    out["me"] = me
    # Freunde unter Platz 10 (Idee Jan, 04.12.2026): wie die eigene Zeile, mit echtem Rang — man sieht die, mit denen man
    # sich vergleicht, ohne dass lange Listen aller Fahrer herausgehen. Hoechstens FREUNDE_MAX je Liste (die besten).
    # Eigener Schluessel (aeltere Apps lesen die Listen unveraendert); in der Ansicht „Freunde" leer (dort stehen sie oben).
    freunde: dict = {}
    fids = set() if (nur_freunde() or not _user.id) else (freund_ids(db, _user.id) - {_user.id})
    for name, (key, col) in listen.items():
        oben = {x["user_id"] for x in out[name]}
        kand = sorted((x for x in flat if x["user_id"] in fids and x["user_id"] not in oben and x[key] > 0),
                      key=lambda y: rang_schluessel(y, key))[:FREUNDE_MAX]
        zeilen = [{**x, "rank": max(11, 1 + sum(1 for y in flat if y[key] > x[key]))} for x in kand]
        freunde[name] = mit_session(zeilen, col) if (col is not None and zeilen) else zeilen
    out["freunde"] = freunde
    # Flagge je Eintrag (Nationalitaet im Profil, Jan 02.11.2026) — nur wer sie selbst eingestellt hat.
    uids = {x["user_id"] for liste in out.values() if isinstance(liste, list) for x in liste}
    uids |= {x["user_id"] for x in me.values() if x}
    uids |= {x["user_id"] for zs in freunde.values() for x in zs}
    laender = _laender(db, uids)
    for liste in list(out.values()) + [list(me.values())] + list(freunde.values()):
        if isinstance(liste, list):
            for x in liste:
                if x:
                    x["land"] = laender.get(x["user_id"])
    if sportmix.ist_mix(sport):
        nq = _band_filter(db, _community(db.query(S.user_id, S.sport_class), _user.id, accel_only, sport), foil_band, _user.id)
        if cut is not None:
            nq = _ab(nq, cut, S.started_at)
        if spot:
            nq = nq.filter(_spot_cond(spot, db))
        # Bestenlisten mit bestem Einzellauf: die Sportart DIESER Session; Summen: alle gefahrenen.
        for name in listen:
            mix_abzeichen(db, sport, out[name] + ([me[name]] if me.get(name) else []) + freunde.get(name, []), nq)
    try:  # Federation: Partner-Fahrer in die Top-10, Rang/Freunde darunter mit Partnern gerechnet
        from ..federation.bestenlisten import ranglisten_dazu as _fed_ranglisten
        _fed_ranglisten(db, out, period, accel_only, sport, foil_band, spot, flat=flat, ich_id=_user.id)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Federation: Ranglisten der Partner nicht eingerechnet")
    out["quellen"] = quellen(db, user_ids=uids, viewer_id=_user.id, accel_only=accel_only, sport=sport,
                             cut=cut, spot=spot, foil_band=foil_band)
    for liste in list(out.values()) + [list(me.values())] + list(freunde.values()):    # Gleichstand-Schluessel nur intern
        if isinstance(liste, list):
            for x in liste:
                if isinstance(x, dict):
                    x.pop("_tag", None)
    return out


# ----------------------------------------------------------- Neueste Medien ----
@router.get("/latest-photos")
@zeitverbergen.antwort
def latest_photos(
    limit: int = 5, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Neueste Community-Medien (Fotos UND verlinkte Videos), neueste zuerst.
    Pro Session höchstens ein Foto- und ein Video-Eintrag; dasselbe Bild (gleicher Datei-Hash)
    an mehreren Sessions nur einmal. Inkl. Like-/Melde-Status."""
    P = models.SessionPhoto
    lim = min(max(limit, 1), 40)        # Home zeigt seit 03.11.2026 eine wischbare Zeile mit 30 (Jan)
    items: list[dict] = []
    _vis = (S.deleted.isnot(True), S.flagged.isnot(True), U.blocked.isnot(True),
            or_(U.hidden.isnot(True), U.id == user.id), S.is_pumpfoil.is_(True))
    if nur_freunde():   # Ansicht „Freunde": wie in `_community`
        _vis = _vis + (S.user_id.in_(freund_ids(db, user.id) | {user.id}),)
    _gesperrt = blocks.ids_fuer(db, user)   # 06.12.2026 („blockieren soll alles, auch rueckwirkend …")
    _vis = _vis + (blocks.bedingung(S.user_id, _gesperrt),)

    # Fotos: je Session das neueste, nach Upload-Zeit.
    prows = (
        db.query(P.id, P.url, P.created_at, P.session_id, S.started_at, NAME, U.avatar_url, S.place_name, S.caption,
                 S.place_lat, S.place_lon, U.id, S.ort_sichtbarkeit)
        .select_from(P).join(S, P.session_id == S.id).join(U, S.user_id == U.id)
        .filter(P.blocked.isnot(True), sichtbar(P), *_vis)
        .order_by(P.id.desc()).limit(80).all()
    )
    seenp: set[int] = set()
    seenh: set[str] = set()   # gleiches Bild an mehreren Sessions nur einmal (neueste gewinnt)
    for pid, url, cts, sid, sts, name, avatar, place, caption, lat, lon, uid, sicht in prows:
        if sid in seenp:
            continue
        h = inhalt_hash(_thumb(url)) or inhalt_hash(url)
        if h and h in seenh:
            continue
        seenp.add(sid)
        if h:
            seenh.add(h)
        items.append({"kind": "photo", "_ts": cts or sts, "photo_id": pid, "url": url,
                      "thumb_url": _thumb(url), "youtube_url": None,
                      "session_id": sid, "started_at": sts.isoformat() if sts else None, "name": name,
                      "avatar_url": avatar, "user_id": uid, "caption": caption or None,
                      **dict(zip(("spot", "tz"), _ort(db, sicht, uid, place, lat, lon)))})

    # Videos: je Session das neueste verlinkte YouTube-Video, nach Verlink-Zeit.
    V = models.SessionVideo
    vrows = (
        db.query(V.youtube_url, V.created_at, V.session_id, V.id, S.started_at, NAME, U.avatar_url, S.place_name, S.caption,
                 S.place_lat, S.place_lon, U.id, S.ort_sichtbarkeit)
        .select_from(V).join(S, V.session_id == S.id).join(U, S.user_id == U.id)
        # Nur YouTube im „Neueste Medien"-Feed: nur die haben ein einbettbares Vorschaubild
        # (img.youtube.com). Instagram/TikTok werden auf der Session verlinkt, aber nicht als
        # Feed-Kachel gezeigt (kein Thumbnail ohne Dritt-Skript). *_vis + blocked wie gehabt.
        .filter(V.blocked.isnot(True), sichtbar(V), V.youtube_url.op("~*")("youtube|youtu\\.be"), *_vis)
        .order_by(V.id.desc()).limit(80).all()
    )
    seenv: set[int] = set()
    for yturl, cts, sid, vid, sts, name, avatar, place, caption, lat, lon, uid, sicht in vrows:
        if sid in seenv:
            continue
        seenv.add(sid)
        items.append({"kind": "video", "_ts": cts or sts, "video_id": vid, "url": None, "youtube_url": yturl,
                      "session_id": sid, "started_at": sts.isoformat() if sts else None, "name": name,
                      "avatar_url": avatar, "user_id": uid, "caption": caption or None,
                      **dict(zip(("spot", "tz"), _ort(db, sicht, uid, place, lat, lon)))})

    _floor = datetime.min.replace(tzinfo=timezone.utc)
    items.sort(key=lambda x: x["_ts"] or _floor, reverse=True)
    out = items[:lim]
    for x in out:
        x.pop("_ts", None)
    ids = [o["session_id"] for o in out]
    if ids:
        likes, mine = blocks.session_likes(db, ids, user, _gesperrt)   # 06.12.2026: ohne Likes gesperrter Konten
        myrep = {sid for (sid,) in db.query(models.SessionVote.session_id)
                 .filter(models.SessionVote.session_id.in_(ids), models.SessionVote.kind == "inappropriate",
                         models.SessionVote.user_id == user.id).all()}
        from .. import kommentare
        kanz = kommentare.anzahl(db, ids, user)
        for o in out:
            sid = o["session_id"]
            o["comment_count"] = kanz.get(sid, 0)
            o["like_count"] = int(likes.get(sid, 0))
            o["liked"] = sid in mine
            o["my_inappropriate"] = sid in myrep
    return out


@spot_router.get("/spots")
def spots(accel_only: bool = True, sport: str = "pumpfoil", user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    has_place = (S.place_name.isnot(None), S.place_name != "")
    # Verborgene Orte zaehlen als Point Nemo (R2-G7): sonst stand ein Ort in der Liste, den nur eine verborgene Aufnahme
    # kennt. Die eigenen bleiben unten in `mine` mit echtem Namen (der Besitzer sieht seinen Ort immer).
    _ort = case((_verborgen_cond(db), literal(ortverbergen.NEMO_NAME)), else_=S.place_name)
    qual = sorted({p for (p,) in _community(db.query(_ort), user.id, accel_only, sport).filter(*has_place).distinct().all()})
    mine_rows = (
        _community(db.query(S.place_name), user.id, accel_only, sport).filter(S.user_id == user.id, *has_place)
        .order_by(S.started_at.desc()).all()
    )
    mine: list[str] = []
    for (p,) in mine_rows:     # schon durch _community gefiltert; eigene verborgene Orte mit echtem Namen
        if p not in mine:
            mine.append(p)
        if len(mine) >= 3:
            break
    return {"mine": mine, "all": qual}


# --- NOTBEHELF fuer ausgelieferte iOS-Apps (30.08.2026) -------------------------------------
# Die iOS-App baut aus ALLEN Spots eine MapKit-Region und legt 40 % Rand drauf. MapKit wirft ab
# 180°/360° eine NSException — das beendet die App sofort, abfangen kann man das nicht. Und weil
# die ausgelieferten Versionen beim Start ALLE Tabs bauen (auch den nie geoeffneten Spots-Tab),
# heisst das: Absturz beim Start, fuer jeden eingeloggten Nutzer.
# Ausgeloest hat es die erste Session aus Japan (30.08. 07:55): Alaska −135,1° bis 三浦市 139,6°
# = 274,7° Spreizung, mal 1,4 = 384,6°. Tags zuvor waren es 351,3° — keine 9° unter der Kante.
# Fuer alte iOS-Clients kappen wir deshalb die aeussersten Spots, bis die Bounding-Box wieder in
# eine gueltige Region passt. Web und Android bekommen unveraendert alles.
#
# Ab 1.1.26 kappt die App selbst (SpotsView.sichereRegion) und ist hier ausgenommen — sie bekommt
# alle Spots. Das hier BLEIBT trotzdem stehen, solange aeltere Installationen im Feld sind: fuer
# die ist es der einzige Schutz, und wer nicht aktualisiert, wuerde sonst wieder beim Start
# abstuerzen. Kostet nichts (ein Header-Vergleich) und wirkt nur, wenn die Box zu breit ist.
# Die App rechnet (max−min) × 1,4. MapKit erlaubt 360°/180° -> erlaubte Spreizung 257,1°/128,6°.
# Mit etwas Luft: 256 und 127 (ergibt 358,4° bzw. 177,8°).
MAX_LON_SPREIZUNG = 256.0
MAX_LAT_SPREIZUNG = 127.0


def _alte_ios_app(request: Request) -> bool:
    c = (request.headers.get("X-Pumpfoil-Client") or "").strip().lower()
    if not c.startswith("ios/"):
        return False
    try:
        ver = tuple(int(x) for x in c.split("/", 1)[1].split(".")[:3])
    except (ValueError, IndexError):
        return True          # unlesbare Version -> lieber absichern
    return ver < (1, 1, 26)


def _eigene_spots(db: Session, user_id: int) -> set:
    """Schluessel der Spots, an denen dieser Nutzer selbst gefahren ist (spot_id, sonst Name)."""
    rows = (db.query(S.spot_id, S.place_name)
            .filter(S.user_id == user_id, S.deleted.isnot(True)).distinct().all())
    return {(sid if sid else nm) for sid, nm in rows if sid or nm}


def _kappe_ausreisser(rows: list[dict], eigene: set | None = None) -> list[dict]:
    """Entfernt die aeussersten Spots, bis die Bounding-Box in eine MapKit-Region passt.

    Reihenfolge beim Wegnehmen: FREMDE Spots vor eigenen, dann die mit den wenigsten Sessions.
    Der eigene Spot ist der Grund, warum jemand die Karte ueberhaupt oeffnet — und der Ausreisser
    ist oft genau seiner: der Fahrer aus Miura sitzt selbst auf einer alten iOS-Version, ihm
    wuerde sonst als Einzigem sein eigener Spot fehlen."""
    eigen = eigene or set()

    def rang(r: dict) -> tuple:
        # klein = fliegt zuerst
        return (1 if (r.get("spot_id") or r.get("spot")) in eigen else 0, r["sessions"])

    out = list(rows)
    for schluessel, grenze in (("lon", MAX_LON_SPREIZUNG), ("lat", MAX_LAT_SPREIZUNG)):
        # Bis 1 herunter, nicht bis 2: zwei Spots koennen allein schon 358° auseinander liegen
        # (−179° und +179°), und dann waere die Region wieder ungueltig. Bei einem Spot ist die
        # Spreizung 0. In der Praxis greift das nie — es ist die Garantie, dass die Schleife
        # IMMER mit einer gueltigen Box endet.
        while len(out) > 1:
            werte = [r[schluessel] for r in out]
            lo, hi = min(werte), max(werte)
            if hi - lo <= grenze:
                break
            links = min((r for r in out if r[schluessel] == lo), key=rang)
            rechts = min((r for r in out if r[schluessel] == hi), key=rang)
            # Zuerst zaehlt, wo weniger Sessions dranhaengen. Bei Gleichstand die Seite nehmen, die
            # die Spreizung wirklich verkleinert: an einem Ende koennen mehrere Spots dicht
            # beieinander liegen (Whitehorse/Haines, alle um −135°), dort bringt ein Entfernen
            # 0,04° — waehrend ein einzelner Ausreisser am anderen Ende 24° bringt.
            def _wirkung(weg: dict) -> float:
                rest = [r[schluessel] for r in out if r is not weg]
                return (hi - lo) - (max(rest) - min(rest)) if rest else 0.0
            if rang(links) != rang(rechts):
                out.remove(links if rang(links) < rang(rechts) else rechts)
            else:
                out.remove(links if _wirkung(links) >= _wirkung(rechts) else rechts)
    return out


def _spot_eintraege(db: Session, viewer_id: int | None, accel_only: bool, sport: str) -> list[dict]:
    """Die Spot-Eintraege der Karte — EINE Quelle fuer Karte UND Banner-Zahl (Jans Befund 06.10.2026:
    Banner 546, Spots-Seite 514; schon am 26.08. einmal auseinandergelaufen). Der Banner rechnete
    mit einer eigenen Abfrage und zaehlte drei Dinge anders: Spots, deren Aufnahmen alle „Ort
    verbergen" haben, Namensgruppen ohne Spot-Zuordnung, die die Karte in den gleichnamigen Spot
    einfaltet, und Spots ohne jeden Namen (die die Karte nicht zeigen kann)."""
    mit_id = (
        _community(db.query(S.spot_id, func.avg(S.place_lat), func.avg(S.place_lon), func.count()),
                   viewer_id, accel_only, sport)
        # ORT VERBERGEN: verborgene Aufnahmen zaehlen NICHT zu ihrem echten Spot — weder in der
        # Zahl am Marker noch im Mittelwert seiner Koordinaten (Jan, 25.09.2026). Auf der
        # Uebersichtskarte tauchen sie auch nicht als eigener Marker auf: ein Pin mitten im
        # Pazifik wuerde den Kartenausschnitt ueber den halben Globus ziehen. Erreichbar sind
        # sie ueber den Spot-Filter „Point Nemo", z. B. vom Spotnamen einer Aufnahme aus.
        .filter(S.spot_id.isnot(None), S.place_lat.isnot(None), not_(_verborgen_cond(db)))
        .group_by(S.spot_id).all()
    )
    ohne_id = (
        _community(db.query(S.place_name, func.avg(S.place_lat), func.avg(S.place_lon), func.count()),
                   viewer_id, accel_only, sport)
        .filter(S.spot_id.is_(None), S.place_name.isnot(None), S.place_name != "",
                S.place_lat.isnot(None), not_(_verborgen_cond(db)))
        .group_by(S.place_name).all()
    )
    # Name UND Gewaesser: viele Spots heissen nach der Ortschaft und bekommen bei mehreren
    # Stellen am selben Ort einen Zaehler („Berlin 3", „Berlin 4"). Im Dropdown sind die nicht
    # auseinanderzuhalten — mit dem Gewaesser als zweiter Zeile schon (Jan, 24.08.).
    stamm, marker = {}, {}
    if mit_id:
        for sid, nm, wa, ar, mla, mlo in db.query(
                models.Spot.id, models.Spot.name, models.Spot.water_name, models.Spot.area_name,
                models.Spot.marker_lat, models.Spot.marker_lon).filter(models.Spot.id.in_([sid for sid, *_ in mit_id])).all():
            stamm[sid] = (nm, wa, ar)
            if mla is not None and mlo is not None:
                marker[sid] = (mla, mlo)   # von Hand gesetzt (models.Spot.marker_lat)
        mit_id = [(sid, *marker.get(sid, (lat, lon)), n) for sid, lat, lon, n in mit_id]
    # Beschriftung: Spot-Name, sonst Gewaesser, sonst Ortslage. Ohne diesen Rueckfall fielen
    # Spots, die vom Geocoder KEINEN Ortsnamen bekommen haben, komplett aus der Karte — sie
    # wurden unten per `namen.get(sid)` weggefiltert. Real betroffen am 26.08.: Spot 339
    # (Haines Borough, Alaska) und 373 (Einfeld) mit zusammen drei gueltigen Sessions. Die waren
    # nirgends sichtbar und auch nicht benennbar. Kein DB-Schreiben hier: nur die Anzeige.
    namen = {sid: ((v[0] or "").strip() or (v[1] or "").strip() or (v[2] or "").strip())
             for sid, v in stamm.items()}

    def _zusatz(sid: int) -> str | None:
        """Zweite Zeile: Gewaesser, sonst die Ortslage/der Steg (s. models.Spot.area_name).

        Zwei Faelle bleiben draussen, weil sie nichts unterscheiden:
          * identisch mit dem Spot-Namen ("Olbrychski Sport" / "Olbrychski Sport"),
          * derselbe Namensstamm mit Zahl — Prags Stadtteil heisst "Praha 5", und neben unserem
            eigenen Zaehler-Spot "Praha 3" liest sich das wie eine dritte Spot-Nummer.
        """
        from ..spots import namensstamm
        nm, wa, ar = stamm.get(sid) or (None, None, None)
        for kand in (wa, ar):
            k = (kand or "").strip()
            if not k:
                continue
            if k.lower() == (nm or "").strip().lower():
                continue
            if namensstamm(k) == namensstamm(nm):
                continue
            return k
        return None

    out = [
        {"spot": namen.get(sid) or "", "spot_id": sid, "water": _zusatz(sid),
         "lat": float(lat), "lon": float(lon), "sessions": int(n)}
        for sid, lat, lon, n in mit_id if lat is not None and lon is not None and namen.get(sid)
    ]
    out += [
        {"spot": name, "spot_id": None, "water": None,
         "lat": float(lat), "lon": float(lon), "sessions": int(n)}
        for name, lat, lon, n in ohne_id if lat is not None and lon is not None
    ]
    # --- Namens-Gruppen in den echten Spot einfalten (2026-08-31) ---------------------------
    # Sessions OHNE `spot_id` bilden oben eine eigene Gruppe nach `place_name`. Steht derselbe
    # Name aber schon als richtiger Spot in der Liste, lagen bisher ZWEI Markierungen am selben
    # Fleck — Jan sah zwei "Illmensee" (279 + 1). Ursache ist nicht die Karte allein: eine Session
    # bekommt planmaessig KEINEN Spot, wenn sie kein erkanntes Foilen hat (`assign_one`, "nur Name,
    # kein Spot") oder wenn sie als Traverse zwischen zwei Spots startet — den Ortsnamen behaelt
    # sie aber. Jede solche Session erzeugte hier eine Dublette.
    # Deshalb an der Wurzel: gleicher Name -> dieselbe Markierung, die Sessions werden dazugezaehlt.
    # Eine eigene Gruppe bleibt nur, wenn es zu dem Namen wirklich keinen Spot gibt.
    nach_name = {}
    for e in out:
        if e["spot_id"]:
            nach_name.setdefault((e["spot"] or "").strip().lower(), e)
    zusammengefaltet = 0
    behalten = []
    for e in out:
        if e["spot_id"] is None:
            ziel = nach_name.get((e["spot"] or "").strip().lower())
            if ziel is not None:
                ziel["sessions"] += e["sessions"]
                zusammengefaltet += 1
                continue
        behalten.append(e)
    if zusammengefaltet:
        log.info("spot-map: %d namenlose Gruppe(n) in den gleichnamigen Spot eingefaltet",
                 zusammengefaltet)
    return behalten


@spot_router.get("/spot-map")
def spot_map(request: Request, accel_only: bool = True, sport: str = "all",
             _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Spots mit repräsentativen Koordinaten (Mittel) + Session-Zahl — für die Karte.

    Gruppiert nach **spot_id**, nicht nach `place_name` (2026-08-20). Vorher lieferte die Karte
    Namens-Gruppen und als Ziel `max(spot_id)` — Etikett und Klickziel meinten damit
    verschiedene Mengen: gemessen gingen bei 19 von 174 Markern Tooltip-Zahl und Klick-Ergebnis
    auseinander. Krassester Fall: eine einzelne Session, deren `place_name` nach einem Rename
    "Kaukajärvi 3" hiess, erschien als EIGENER Marker (Tooltip 1), fuehrte beim Klick aber in den
    Spot "Kaukajärvi" mit 52 Sessions. Der Name eines Spots ist jetzt der Name der Spot-Zeile,
    und der Klick filtert auf dieselbe id.

    Sessions ohne `spot_id` (Altbestand/nicht zugeordnet) behalten eine Namens-Gruppe; ihr Klick
    filtert dann auf `place_name` — dafuer versteht `_spot_cond` beide Formen.
    """
    # `sport="all"` als Default (2026-08-20): alle drei Clients navigieren vom Marker in die
    # Sessions-Liste mit sport=all, die Karte zaehlte aber nur Pumpfoil -> die Tooltip-Zahl war
    # bei sechs Markern kleiner als das, was der Klick zeigte (Bönigen 7 gegen 13). Die Karte ist
    # ausdruecklich Uebersicht ueber alle Aufnahmen, nicht nach Sportart getrennt.
    out = _spot_eintraege(db, _user.id, accel_only, sport)
    try:  # Federation: Spots der Partner dazu (nahe zusammengefuehrt)
        from ..federation.bestenlisten import spots_zusammen
        out, _ = spots_zusammen(db, out)
    except Exception:  # noqa: BLE001 — die Karte darf daran nie scheitern
        log.exception("Federation: Partner-Spots")

    # Anzahl der SICHTBAREN Spot-Beschreibungen je Spot mitgeben — daraus baut die Oberflaeche
    # den Filter „nur mit Beschreibung". Absichtlich hier und nicht als Extra-Abfrage je Marker:
    # die Karte laedt einmal, ein Aufruf je Spot waeren ueber 160.
    notes = dict(db.query(models.SpotNote.spot_id, func.count(models.SpotNote.id))
                 .filter(models.SpotNote.hidden.is_(False))
                 .group_by(models.SpotNote.spot_id).all())
    for eintrag in out:
        eintrag["notes"] = int(notes.get(eintrag["spot_id"], 0)) if eintrag["spot_id"] else 0
    if _alte_ios_app(request):
        vorher = len(out)
        out = _kappe_ausreisser(out, _eigene_spots(db, _user.id))
        if len(out) < vorher:
            log.info("spot-map: %d Randspot(s) fuer alte iOS-App weggelassen (MapKit-Regionsgrenze)",
                     vorher - len(out))
    return out


@spot_router.get("/spot-active")
def spot_active(_user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Gruene Spots fuer die Karte (nur eingeloggt): `spots` = einzeln gruen, `area` = kleine Spots
    in einer aktiven Kachel (faerben nur Buendel). Regeln und Grenzen: `devices.aktive_spots`."""
    from .devices import aktive_spots
    from ..freunde import aktive_freunde
    try:
        # NEUES dict: `aktive_spots` liefert den 60-s-Cache fuer alle — nie hineinschreiben.
        raus = dict(aktive_spots(db))
    except Exception:   # noqa: BLE001 - die Karte darf daran nie scheitern
        log.exception("spot-active")
        raus = {"spots": [], "area": []}
    try:  # Federation: gerade gruene Spots der Partner
        from ..federation.bestenlisten import gruene_partner_spots
        lage = [(i, a, b) for i, a, b in db.query(models.Spot.id, models.Spot.lat, models.Spot.lon)
                .filter(models.Spot.lat.isnot(None), models.Spot.merged_into.is_(None))]
        f_ids, f_lagen = gruene_partner_spots(db, lage)
        if f_ids or f_lagen:
            raus["spots"] = sorted(set(raus.get("spots") or []) | set(f_ids))
            raus["fed_gruen"] = f_lagen
    except Exception:   # noqa: BLE001
        log.exception("spot-active federation")
    # Freunde, die gerade pumpen (Jan, 15.10.2026): ihr Spot wird gruen, auch unter der Schwelle
    # und auch mit „auf der Spot-Karte zeigen" aus — je Betrachter, nie im Cache.
    try:
        raus["friends"] = [f for f in aktive_freunde(db, _user.id) if f["spot_id"] is not None]
    except Exception:   # noqa: BLE001
        log.exception("spot-active friends")
        raus["friends"] = []
    return raus


@spot_router.get("/spot-compare")
@zeitverbergen.antwort
def spot_compare(period: str = "all", accel_only: bool = False,
                 _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Kennzahlen JE SPOT (für den Spot-Vergleich unter der Karte). Aggregate: Sessions, Läufe,
    Pumps, unterschiedliche Foiler, Foil-Distanz, On-Foil-Zeit. Einzel-Rekorde (von EINER Session/
    einem Lauf gewonnen -> inkl. Rekordhalter): weitester Lauf + Topspeed. Zeitfenster wie die
    Community-Rekorde. accel_only=False (Default) = inkl. GPS-only, passend zur Spot-Karte."""
    cut = _cutoff(period)
    # Aggregate je Spot.
    aq = _community(db.query(
        S.place_name, func.max(S.spot_id),
        func.count(S.id),
        func.coalesce(func.sum(AR.num_runs), 0),
        func.coalesce(func.sum(PA.col_pump_count()), 0),
        func.count(func.distinct(S.user_id)),
        func.coalesce(func.sum(AR.foiling_distance_m), 0.0),
        func.coalesce(func.sum(AR.foiling_time_s), 0.0),
    ), _user.id, accel_only).filter(S.place_name.isnot(None), S.place_name != "",
                                    # „Ort verbergen": gehoert zu keinem echten Spot (wie _spot_cond).
                                    not_(_verborgen_cond(db)))
    if cut is not None:
        aq = _ab(aq, cut, S.started_at)
    agg = {
        name: {
            "spot": name, "spot_id": sid,
            "sessions": int(nses or 0), "runs": int(nruns or 0), "pumps": int(npumps or 0),
            "foilers": int(nfoilers or 0),
            "foiling_km": round((fdist or 0.0) / 1000.0, 1),
            "onfoil_s": int(onfoil or 0),
        }
        for (name, sid, nses, nruns, npumps, nfoilers, fdist, onfoil) in aq.group_by(S.place_name).all()
    }

    # Rekordhalter je Spot (DISTINCT ON place_name -> die Session/der Lauf mit dem Höchstwert).
    def _holders(valcol, idxcol):
        hq = _community(db.query(
            S.place_name, valcol, idxcol, S.id, S.started_at, NAME, S.place_lat, S.place_lon,
        ), _user.id, accel_only).filter(S.place_name.isnot(None), S.place_name != "", valcol > 0,
                                        not_(_verborgen_cond(db)))
        if cut is not None:
            hq = _ab(hq, cut, S.started_at)
        hq = hq.distinct(S.place_name).order_by(S.place_name, valcol.desc(), S.started_at.asc(), S.id.asc())
        return {r[0]: r for r in hq.all()}

    lr = _holders(AR.best_distance_m, AR.best_distance_idx)
    ts = _holders(AR.best_speed_mps, AR.best_speed_idx)

    def _rec(store, name, to_val):
        r = store.get(name)
        if not r:
            return None
        _n, val, idx, sid, started, uname, lat, lon = r
        return {
            "value": to_val(val), "session_id": sid, "run_idx": idx,
            "name": uname, "started_at": started.isoformat() if started else None,
            "tz": tz_name(lat, lon),
        }

    for name, a in agg.items():
        a["longest_run"] = _rec(lr, name, lambda v: round(v))
        a["top_speed"] = _rec(ts, name, lambda v: round(v * 3.6, 1))
    return {"spots": list(agg.values())}


# Spot-Wetter/Pegel: je Spot 1 h gemeinsam für ALLE Nutzer gecacht (schont die freien
# APIs + schnelle Anzeige). In-Memory reicht für den Einzelprozess (wie ratelimit.py).
_WX_TTL = 3600.0
_wx_lock = threading.Lock()
_wx_cache: dict[str, tuple[float, dict]] = {}


@spot_router.get("/spot/weather")
def spot_weather_endpoint(
    spot: str, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Wetter (heute/morgen/übermorgen + aktuell) und nächster Pegel für einen Spot.
    Koordinaten = Mittel der community-sichtbaren Sessions an diesem Spot."""
    from ..spots import canon_spot_name
    if str(spot) == ortverbergen.NEMO_NAME:
        # Der Mittelwert ueber die verborgenen Aufnahmen waere der echte Ort (bei nur einem Verbergenden
        # genau seiner) — Security-Review 29.10.2026. Point Nemo hat kein Wetter.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Spot ohne Koordinaten")
    name = canon_spot_name(db, spot)   # id ODER Name -> kanonischer Name (Cache/Wassertemp teilen)
    now = time.monotonic()
    with _wx_lock:
        hit = _wx_cache.get(name)
        if hit and now - hit[0] < _WX_TTL:
            return hit[1]
    # Koordinaten aus ALLEN Sessions am Spot (Ort ist nicht community-sensitiv) —
    # auch GPS-only/eigene zählen, damit das Widget überall greift.
    row = (
        db.query(func.avg(S.place_lat), func.avg(S.place_lon))
        .filter(_spot_cond(spot, db), S.place_lat.isnot(None), S.deleted.isnot(True)).first()
    )
    if not row or row[0] is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Spot ohne Koordinaten")
    data = spot_weather(float(row[0]), float(row[1]))
    # Spotspezifische Wassertemperatur (z. B. Illmensee/db0wv) — None, wenn keine Quelle.
    data["water"] = spot_water_temp(name)
    with _wx_lock:
        _wx_cache[name] = (now, data)
    return data


_stats_lock = threading.Lock()
_stats_cache: tuple[float, dict] | None = None
_STATS_TTL = 300.0  # 5 min


def _spot_anzahl(db: Session, accel_only: bool = False, sport: str = "all") -> int:
    """Zahl der Spots fuer den Banner — GENAU die Eintraege der Karte (`_spot_eintraege`), damit Banner
    und Spots-Seite nicht zwei Zahlen zeigen (26.08.: 196/198 gegen 203; 06.10.: 546 gegen 514).
    Bewusst OHNE Betrachter: der Banner ist fuer alle gleich, also zaehlt er nur oeffentlich
    Sichtbares. Wer ein verstecktes Konto hat, sieht auf der Karte seinen eigenen Spot zusaetzlich."""
    return len(_spot_eintraege(db, None, accel_only, sport))


# Sportarten, in denen wirklich GEPUMPT wird — sie zaehlen in die Community-Zahlen des Banners
# („… Sessions und zusammen … Pumps"). Jan, 29.09.2026, als die Sessions eines Nutzers auf Foil Scoot
# umgestellt wurden und die Pumps-Zahl dadurch um 36.533 FIEL: „foilscoot auf jeden fall, die
# sollten mit reinzaehlen, genauso wakethief". Rekorde und Bestenlisten bleiben je Sportart getrennt.
# Dazu am selben Tag: „paddle-up sollte mit rein auf jeden fall, surf downwind und surf wave gerne
# auch, ist ja eher eine werbezahl" — Paddle-up ist `sup_paddle`.
PUMP_SPORTARTEN = ("pumpfoil", "foil_scoot", "wakethief", "sup_paddle", "surf_downwind", "surf_wave")


@router.get("/stats")
def community_stats(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Community-Kennzahlen für den Willkommens-Banner: Foiler, Spots, Sessions, Pumps.

    Die drei Zahlen haben ABSICHTLICH verschiedene Grundmengen — wer sie vergleicht, vergleicht
    nicht dasselbe (nachgemessen 11.09.2026):
    - Foiler = ALLE registrierten Konten, ohne jeden Filter (s. Kommentar unten). Bewusst die
      höhere Zahl, solange der Banner Werbung ist (Jan, 11.09.); nur ~180 der Konten haben
      überhaupt eine sichtbare Session. Die frühere Beschreibung „Nutzer mit ≥1 sichtbaren
      Session" stimmte hier nicht.
    - Spots über `_spot_anzahl` → nach `spot_id`, `place_name` nur als Rückfall für Altbestand
      ohne Id, und über ALLE Sportarten (`sport="all"`, deckungsgleich mit der Spots-Karte).
    - Sessions/Pumps ueber die Sportarten mit echtem Pumpen (`PUMP_SPORTARTEN`, seit 29.09.2026;
      vorher nur Pumpfoil), inkl. GPS-only-Läufe (`accel_only=False`) — also KEIN Filter
      auf Accel-Daten oder `pump_count`: von 1.981 Sessions sind 779 reine GPS-Aufnahmen und nur
      1.198 haben Pumps. Die Pumps-Summe ist trotzdem de facto accel-only, weil GPS-only-Läufe
      keine Pumps zählen — wer das je ändert, ändert diese Zahl still mit.

    Gecacht (5 min), damit's billig bleibt."""
    global _stats_cache
    now = time.monotonic()
    with _stats_lock:
        if _stats_cache and now - _stats_cache[0] < _STATS_TTL:
            return {**_stats_cache[1], "pumping_now": _pumpt_gerade(db)}
    # Foiler = ALLE registrierten Nutzer (inkl. Testaccounts) — die Zahl wirkt sonst zu klein.
    # Spots/Sessions bleiben community-sichtbar (accel_only=False, versteckte Konten raus).
    foilers = db.query(func.count(U.id)).scalar()
    # Sessions/Pumps ueber alle Sportarten, in denen wirklich GEPUMPT wird (s. PUMP_SPORTARTEN) —
    # nicht nur Pumpfoil. NULL zaehlt wie ueberall als Pumpfoil (Altbestand vor 27.07.).
    row = _community(
        db.query(
            func.count(func.distinct(S.id)),
            func.coalesce(func.sum(PA.col_pump_count()), 0),
        ),
        viewer_id=None, accel_only=False, sport="all",
    ).filter(or_(S.sport_class.is_(None), S.sport_class.in_(PUMP_SPORTARTEN))).first()
    # Spots aus DERSELBEN Quelle wie die Spots-Seite (s. _spot_anzahl). Sessions und Pumps
    # bleiben die Pumpfoil-Basis — die Karte zeigt bewusst auch Aufnahmen anderer Sportarten,
    # und "353 Pumpfoiler" sind ohnehin alle registrierten Nutzer. Wichtiger als eine reine
    # Sportart-Trennung ist, dass zwei sichtbare Zahlen fuer dasselbe Ding gleich sind.
    data = {"foilers": int(foilers or 0), "spots": _spot_anzahl(db),
            "sessions": int(row[0] or 0), "pumps": int(row[1] or 0)}
    try:  # Federation: Zahlen ueber alle Partner, schon ab Stufe 1
        from ..federation.bestenlisten import banner_dazu
        banner_dazu(db, data)
    except Exception:  # noqa: BLE001 — der Banner darf daran nie scheitern
        db.rollback()
    with _stats_lock:
        _stats_cache = (now, data)
    return {**data, "pumping_now": _pumpt_gerade(db)}


def _pumpt_gerade(db: Session) -> int:
    """„N gerade am Pumpen" (devices.gerade_aktiv) — NICHT im 5-min-Cache, sonst hinkt die Zahl
    hinterher; die Abfrage beruehrt nur die Geraete der letzten Stunde. Fehler -> 0 (Zusatz entfaellt)."""
    try:
        from .devices import gerade_aktiv
        n = gerade_aktiv(db)
    except Exception:   # die Statistikzeile darf daran nie scheitern
        return 0
    try:  # Federation: Zaehler der Partner dazu
        from ..federation.bestenlisten import live_partner
        n += live_partner(db)
    except Exception:  # noqa: BLE001
        pass
    return n


# Low End je Foil (01.11.2026, Feedback eines Nutzers): unteres 10-%-Quantil der Lauf-Low-Ends (analysis/lowend.py),
# auf 75 kg umgerechnet (noetiges Tempo ~ Wurzel aus dem Gewicht bei gleicher Flaeche). NUR Sessions mit eingetragenem
# Fahrergewicht (Jan: „nur da wo ein gewicht eingetragen ist, die anderen ignorieren wir"). Erst ab LOW_END_MIN_FAHRER
# Fahrern und LOW_END_MIN_LAEUFE Laeufen, sonst bleibt die Spalte leer (mit Hinweis), damit ein Einzelner nicht das
# Foil bestimmt. Die Lauf-Werte sind in analysis_results.low_end_json gecacht; fehlende werden hier nachgerechnet,
# hoechstens LOW_END_JE_ABRUF je Aufruf, damit der erste Abruf nach einer Neuanalyse nicht haengt.
LOW_END_MIN_FAHRER = 3
LOW_END_MIN_LAEUFE = 20
LOW_END_JE_ABRUF = 300
LOW_END_BEZUG_KG = 75.0
_low_end_cache: dict = {}


def _low_end_je_foil(db: Session, viewer_id: int, only_board: bool) -> dict[int, dict]:
    import math
    import time as _time
    import numpy as np
    from ..analysis.lowend import aus_ergebnis
    hit = _low_end_cache.get(only_board)
    if hit and _time.monotonic() - hit[0] < 600:
        return hit[1]
    q = (_community(db.query(S.foil_id, S.user_id, S.rider_weight_kg, AR.id, AR.low_end_json), viewer_id,
                    accel_only=not only_board)
         .filter(S.foil_id.isnot(None), S.rider_weight_kg.between(30, 200))
         .filter(S.placement == "board" if only_board else true()))
    rows = q.all()
    fehlt = [r[3] for r in rows if r[4] is None][:LOW_END_JE_ABRUF]
    neu: dict[int, str] = {}
    for ar_id in fehlt:
        segs, track = db.query(AR.segments_json, AR.track_geojson).filter(AR.id == ar_id).one()
        neu[ar_id] = json.dumps(aus_ergebnis(segs, track))
        db.query(AR).filter(AR.id == ar_id).update({AR.low_end_json: neu[ar_id]}, synchronize_session=False)
    if neu:
        db.commit()
    werte: dict[int, list[float]] = {}
    fahrer: dict[int, set] = {}
    for fid, uid, kg, ar_id, lj in rows:
        lj = neu.get(ar_id, lj)
        if lj is None:
            continue
        for v in json.loads(lj):
            werte.setdefault(fid, []).append(v * math.sqrt(LOW_END_BEZUG_KG / kg) * 3.6)
            fahrer.setdefault(fid, set()).add(uid)
    out = {}
    for fid, vs in werte.items():
        genug = len(fahrer[fid]) >= LOW_END_MIN_FAHRER and len(vs) >= LOW_END_MIN_LAEUFE
        vs.sort()
        out[fid] = {"low_end_kmh": round(float(np.percentile(vs, 10)), 1) if genug else None,
                    "low_end_laeufe": len(vs), "low_end_fahrer": len(fahrer[fid])}
    if not fehlt or len(fehlt) < LOW_END_JE_ABRUF:   # nur vollstaendige Rechnungen cachen
        _low_end_cache[only_board] = (_time.monotonic(), out)
    return out


_FOILSTATS_LAUF_CACHE: dict = {}


def _foil_stats_laeufe(db: Session, viewer_id: int, only_board: bool, min_s: int, sport: str = "pumpfoil") -> list:
    """Wie die Session-Summen unten, aber aus den EINZELNEN Laeufen mit Dauer >= min_s (Jan 18.11.2026: Filter „nur Laeufe
    > 1/3/5/10/30 min"). Je Lauf aus `segments_json` (jsonb), Pumps aus pg-1 mit Rueckfall auf die alte Zaehlung.
    ~0,7 s ueber alle Foil-Sessions -> 10 min gecacht (fuer alle gleich bis auf versteckte Konten des Betrachters)."""
    key = (only_board, min_s, sport)
    hit = _FOILSTATS_LAUF_CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    sub = (_community(db.query(S.id.label("sid"), S.foil_id.label("fid"), S.user_id.label("uid"),
                               AR.segments_json.label("seg")), viewer_id, accel_only=not only_board, sport=sport)
           .filter(S.foil_id.isnot(None))
           .filter(S.placement == "board" if only_board else true())
           .subquery())
    e = func.jsonb_array_elements(cast(func.nullif(sub.c.seg, ""), JSONB)).table_valued("value").lateral()

    def f(k):
        return cast(func.nullif(func.jsonb_extract_path_text(e.c.value, k), ""), Float)
    dauer = f("duration_s")
    rows = (db.query(sub.c.fid, func.count(func.distinct(sub.c.sid)), func.count(func.distinct(sub.c.uid)),
                     func.sum(f("distance_m")), func.sum(dauer), func.sum(func.coalesce(f("pg_pumps"), f("pumps"))),
                     func.max(f("distance_m")), func.max(dauer), func.avg(func.coalesce(f("pg_avg_pump_hz"), f("avg_pump_hz"))),
                     func.count())
            .select_from(sub).join(e, true()).filter(dauer >= min_s).group_by(sub.c.fid).all())
    _FOILSTATS_LAUF_CACHE[key] = (time.time(), rows)
    return rows


def _foil_stats_werte(db: Session, viewer_id: int, only_board: bool, min_run_s: int, sport: str) -> dict[int, dict]:
    """Kennzahlen je Foil fuer EINE Sportart: Session-Summen, mit Lauf-Filter aus den einzelnen Laeufen."""
    laeufe_n: dict = {}
    if min_run_s > 0:
        rows = []
        for r in _foil_stats_laeufe(db, viewer_id, only_board, int(min_run_s), sport):
            rows.append(r[:9])
            laeufe_n[r[0]] = int(r[9])
    else:
        rows = (
            _community(db.query(
                S.foil_id,
                func.count(func.distinct(S.id)),
                func.count(func.distinct(S.user_id)),
                func.sum(AR.foiling_distance_m),
                func.sum(AR.foiling_time_s),
                func.sum(PA.col_pump_count()),
                func.max(AR.best_distance_m),
                func.max(AR.best_duration_s),
                func.avg(PA.col_avg_cadence_hz()),
            ), viewer_id, accel_only=not only_board, sport=sport).filter(S.foil_id.isnot(None))
            .filter(S.placement == "board" if only_board else true())
            .group_by(S.foil_id).all()
        )
    out = {}
    for fid, n_sess, n_users, sum_dist, sum_time, sum_pumps, best_dist, best_dur, avg_hz in rows:
        dist = float(sum_dist) if sum_dist else 0.0
        zeit = float(sum_time) if sum_time else 0.0
        pumps = float(sum_pumps) if sum_pumps else 0.0
        out[fid] = {
            "sessions": int(n_sess), "users": int(n_users),
            # Aussagekräftig fürs Foil: Ø-Speed (Distanz/Zeit) + Meter pro Pump.
            "avg_speed_kmh": round(dist / zeit * 3.6, 1) if zeit > 0 else None,
            "meters_per_pump": round(dist / pumps, 1) if pumps > 0 else None,
            "best_distance_m": round(float(best_dist)) if best_dist else None,
            # Laengster EINZELLAUF auf diesem Foil (nicht die Session-Dauer) — Gegenstueck zu
            # best_distance_m, angeregt von einem Nutzer (30.08.): "best time and distance per foil".
            "best_duration_s": round(float(best_dur)) if best_dur else None,
            "avg_pump_hz": round(float(avg_hz), 2) if avg_hz else None,
            # Nur mit Lauf-Filter: so viele Laeufe stecken in den Zahlen (sonst Session-Summen, kein Feld).
            **({"laeufe": laeufe_n.get(fid, 0)} if min_run_s > 0 else {}),
        }
    return out


@router.get("/foil-stats")
def foil_stats(only_board: bool = False, min_run_s: int = 0, mit_scoot: bool = False,
               _user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Community-Aggregat je Foil (nur Sessions mit explizit gewähltem Foil).

    `only_board=1` zaehlt NUR Aufnahmen mit dem Handy am Brett. Die sind genauer als eine
    Uhr am Handgelenk (fester Sitz, hohe Rate, Kreisel dabei), aber es gibt erst eine
    Handvoll davon — die Zahlen daraus sind also lange duenn, bevor sie tragen.

    `mit_scoot=1` (Jan 18.11.2026: „bei foils die auch von foilscootern benutzt werden … eine zweite zeile"): je Foil
    zusaetzlich `scoot` mit denselben Kennzahlen aus Foil-Scoot-Sessions (ohne Low End, das ist auf Pumpfoil geeicht);
    Foils, die NUR am Scooter gefahren werden, kommen mit leeren Pumpfoil-Werten (`sessions` 0) dazu. Ohne den Schalter
    bleibt die Antwort wie bisher — alte Apps zeigen sonst Scooter-Foils als leere Pumpfoil-Zeilen.
    """
    # Am Brett erkennt das GPS die Laeufe (das Handgelenk-Modell passt dort nicht, seit 03.10.2026),
    # die Aufnahme hat aber Bewegungsdaten und ist genauer als die Uhr. Mit „nur Handy am Brett"
    # darf der Filter „nur Accel-Erkennung" sie deshalb nicht wegwerfen — sonst bleibt die Tabelle
    # leer (Jans Befund 06.10.2026).
    pump = _foil_stats_werte(db, _user.id, only_board, min_run_s, "pumpfoil")
    scoot = _foil_stats_werte(db, _user.id, only_board, min_run_s, "foil_scoot") if mit_scoot else {}
    ids = set(pump) | set(scoot)
    if not ids:
        return []
    fmap = {f.id: f for f in db.query(models.Foil).filter(models.Foil.id.in_(ids)).all()}
    low_end = _low_end_je_foil(db, _user.id, only_board)
    leer = {"sessions": 0, "users": 0, "avg_speed_kmh": None, "meters_per_pump": None, "best_distance_m": None,
            "best_duration_s": None, "avg_pump_hz": None, **({"laeufe": 0} if min_run_s > 0 else {})}
    out = []
    for fid in ids:
        f = fmap.get(fid)
        if not f:
            continue
        out.append({
            "foil_id": fid, "brand": f.brand, "model": f.model, "size": f.size,
            "aspect_ratio": round((f.span_cm ** 2) / f.area_cm2, 2) if f.area_cm2 else None,
            **pump.get(fid, leer),
            **low_end.get(fid, {"low_end_kmh": None, "low_end_laeufe": 0, "low_end_fahrer": 0}),
            **({"scoot": scoot[fid]} if fid in scoot else {}),
        })
    out.sort(key=lambda x: (x["sessions"], x.get("scoot", {}).get("sessions", 0)), reverse=True)
    return out


# Emulator- und Testgeraete gehoeren NICHT in eine oeffentliche Uhren-Statistik: sie erscheinen
# dort als eigenes „Modell" und behaupten Messwerte, die niemand gefahren hat.
#
# EHRLICHKEIT ZUR WIRKUNG: das ist ein SCHUTZ, kein Fix. Nachgemessen am 07.09.2026 aendert er am
# Ergebnis NICHTS — 61 Modelle vorher, 61 nachher. Ich hatte zuerst behauptet, `sdk_gwear_arm64`
# stehe mit 22 Sessions in der Tabelle; das war falsch, ich hatte GELOESCHTE mitgezaehlt. Jan raeumt
# seine Testaufnahmen selbst weg (0 von 22 nicht geloescht), und „Wear Emulator" (3 lebende) faellt
# schon durch die Community-Filter. Der Schutz greift also erst, wenn eine Testaufnahme mal liegen
# bleibt — dann aber ohne Zutun.
#
# Bewusst enge Merkmale, damit kein echtes Geraet mitgeht: die Modellkuerzel echter Uhren sehen aus
# wie `SM-L315F`, `OPWWE251` oder „Google Pixel Watch 2" — keines enthaelt eine Architektur oder das
# Wort Emulator. Die zwei Testnamen stehen ausgeschrieben, damit die Liste nachvollziehbar bleibt.
_ATTRAPPEN_TEILE = ("sdk_", "emulator", "simulator", "arm64", "x86", "avd")
_ATTRAPPEN_GANZ = ("r8-test wear", "deduptest", "emu test")


def _ist_attrappe(label: str | None) -> bool:
    l = (label or "").strip().lower()
    if not l:
        return True
    return l in _ATTRAPPEN_GANZ or any(t in l for t in _ATTRAPPEN_TEILE)


def _freundschaft_moeglich(db: Session, ich: models.User, anderer: models.User) -> bool:
    from ..freunde import darf_freunde_haben, gesperrt
    return (ich.id != anderer.id and darf_freunde_haben(ich) and darf_freunde_haben(anderer)
            and not gesperrt(db, ich.id, anderer.id))


@router.get("/heatmap")
def heatmap(request: Request, period: str = Query("all"), z: int = Query(10, ge=0, le=22),
            w: float = Query(-180), s: float = Query(-85), e: float = Query(180), n: float = Query(85),
            art: str = Query("foil"), sport: str = Query("all", max_length=40),
            user: models.User = Depends(current_user)) -> dict:
    """Heatmap der Spot-Karte: Zellen im Ausschnitt mit der Zahl der Sessions (app/heatmap.py).
    `art`: „foil" = Laeufe, „start" = Startpunkte der Laeufe. `sport`: „all" oder eine Sportart.
    Fuer ALLE gleich (Jan: keine Freunde, keine Sonderrechte) — einmal taeglich vorgerechnet."""
    from ..heatmap import abfragen
    if _android_heatmap_haenger(request, z, w, s, e, n):
        return {"z": None, "cells": [], "max": 1, "stand": None, "sessions": 0}
    return abfragen(period, z, w, s, e, n, art, sport)


# BEHELF bis Android 1.1.46 verbreitet ist (Jan, 29.10.2026) — DANACH WIEDER ENTFERNEN.
# Android bis 1.1.45 friert auf Spot-Seiten ein (ANR): die Heatmap-Karte sitzt in einer LazyColumn, wird
# beim Scrollen vor dem Layout gebaut, und ihr `zoomToBoundingBox` auf der 0x0-Karte laeuft in osmdroid
# in eine Endlosschleife (Fix a5ba1c61 in 1.1.46). Ausgeloest wird das Einpassen von GENAU einer
# Anfrage: SpotHeatmapPanel.kt fragt zuerst z=15 im festen Rechteck Spot +-0,03 deg Laenge / +-0,02 deg
# Breite ab. Kommen darauf keine Zellen, setzt die App `leer` und blendet „Heatmap & Routen" aus —
# es wird nichts eingepasst. Am 29.10. an Cléder (8 Sportarten, Karte weit unten) in 1.1.44 auf Jans
# Handy bestaetigt. iOS, PWA, die Spot-Karte (andere Ausschnitte) und Android ab 1.1.46 unberuehrt.
def _android_heatmap_haenger(request: Request | None, z: int, w: float, s: float, e: float, n: float) -> bool:
    if request is None or z != 15 or abs((e - w) - 0.06) > 1e-6 or abs((n - s) - 0.04) > 1e-6:
        return False
    roh = (request.headers.get("X-Pumpfoil-Client") or "").strip().lower()
    if not roh.startswith("android/"):
        return False
    try:
        teile = tuple(int(x) for x in roh.split("/", 1)[1].split(".")[:3])
    except ValueError:
        return False
    return teile < (1, 1, 46)


@router.get("/spot/{spot_id}/startpositionen")
def spot_startpositionen(spot_id: int, min_starts: int = Query(3, ge=2, le=100),
                         min_fahrer: int = Query(1, ge=1, le=50),
                         sport: str = Query("all", max_length=40),
                         umkreis_km: float = Query(0, ge=0, le=50),
                         user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)) -> dict:
    """Verlaessliche Startpositionen eines Spots fuer die Routen-Vorschlaege (app/heatmap.py).
    Fuer alle gleich, wie die Heatmap.

    Mit `umkreis_km` > 0 zaehlen die Startplaetze ALLER Spots in diesem Umkreis um den Spot mit
    (Jan, 16.10.2026: „eine Route mit 30 Stops rund um den Zuerichsee … einen Regler fuer Umkreis")
    — sonst nur die dieses Spots. Hoechstens UMKREIS_MAX_KM und POSITIONEN_MAX Startplaetze (die
    meistgenutzten)."""
    import math
    from ..heatmap import startpositionen
    sp = db.get(models.Spot, spot_id)
    if sp is None or sp.lat is None or sp.lon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    S = models.Session
    lat0, lon0 = float(sp.lat), float(sp.lon)
    if umkreis_km <= 0:
        zeilen = db.query(S.id, S.user_id).filter(S.spot_id == spot_id).all()
        return {"positionen": startpositionen([i for i, _u in zeilen], lat0, lon0, min_starts,
                                              min_fahrer, {i: u for i, u in zeilen}, sport)}
    r = min(umkreis_km, UMKREIS_MAX_KM)
    kx = 111.32 * math.cos(math.radians(lat0))
    km = lambda la, lo: math.hypot((lo - lon0) * kx, (la - lat0) * 111.32)  # noqa: E731
    # Spots etwas ueber den Umkreis hinaus: ihre Starts koennen noch darin liegen
    dla, dlo = (r + 2) / 111.32, (r + 2) / kx
    spots = [i for i, la, lo in db.query(models.Spot.id, models.Spot.lat, models.Spot.lon).filter(
        models.Spot.lat.between(lat0 - dla, lat0 + dla), models.Spot.lon.between(lon0 - dlo, lon0 + dlo))
        if la is not None and lo is not None and km(la, lo) <= r + 2]
    zeilen = db.query(S.id, S.user_id, S.spot_id).filter(S.spot_id.in_(spots + [spot_id])).all()
    pos = startpositionen([i for i, _u, _s in zeilen], lat0, lon0, min_starts, min_fahrer,
                          {i: u for i, u, _s in zeilen}, sport, vom_spot={i for i, _u, x in zeilen if x == spot_id})
    # schon nach Starts sortiert -> die meistgenutzten bleiben (Jan: „max dann 50 oder so")
    return {"positionen": [p for p in pos if km(p["lat"], p["lon"]) <= r][:POSITIONEN_MAX]}


@router.get("/spot/{spot_id}/windfenster")
def spot_windfenster(spot_id: int, user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)) -> dict:
    """Bei welchem Wind an diesem Spot gefahren wird (19.10.2026, Stand-Buch: windfenster).

    Aus den Wind-Sessions (Wing/Kite/Parawing) des Spots und dem Modellwind je Session — NUR aus dem
    Cache (app/sessionwind.py), dieser Aufruf holt nichts. Je Himmelsrichtung (8 Sektoren, woher der
    Wind kommt) die Zahl der Sessions und das mittlere Windtempo; dazu der Bereich ueber alle.
    Zusammengefasst, keine Namen; Sessions mit verborgenem Ort zaehlen nicht."""
    from .. import sportprofil
    from ..sessionwind import session_wind
    wind = [k for k, g in sportprofil.GRUPPE.items() if g == "wind"]
    S = models.Session
    rows = (db.query(S.id, S.place_lat, S.place_lon, S.started_at, S.ended_at, S.user_id)
            .filter(S.spot_id == spot_id, S.sport_class.in_(wind), S.deleted.isnot(True),
                    S.place_lat.isnot(None), S.started_at.isnot(None), not_(_verborgen_cond(db)))
            .all())
    sektoren = [{"richtung": i * 45, "sessions": 0, "kmh": []} for i in range(8)]
    alle_kmh, fahrer = [], set()
    for sid, lat, lon, st, en, uid in rows:
        w = session_wind(sid, lat, lon, st, en, abrufen=False)
        m = (w or {}).get("mittel")
        if not m:
            continue
        k = int(((m["richtung"] + 22.5) % 360) // 45)
        sektoren[k]["sessions"] += 1
        sektoren[k]["kmh"].append(m["kmh_mittel"])
        alle_kmh.append(m["kmh_mittel"])
        fahrer.add(uid)
    for x in sektoren:
        x["kmh"] = round(sum(x["kmh"]) / len(x["kmh"]), 1) if x["kmh"] else None
    alle_kmh.sort()
    n = len(alle_kmh)
    return {"sessions": n, "fahrer": len(fahrer), "sektoren": sektoren,
            "kmh_p25": alle_kmh[n // 4] if n else None, "kmh_p75": alle_kmh[(3 * n) // 4] if n else None}


@router.get("/spot/{spot_id}/meine_starts")
def spot_meine_starts(spot_id: int, sport: str = Query("all", max_length=40),
                      user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Wo der Aufrufer selbst an diesem Spot schon gestartet ist (nur die eigenen Sessions) — fuer
    die gruene Markierung in der Routenplanung."""
    from ..heatmap import meine_starts
    ids = [i for (i,) in db.query(models.Session.id).filter(models.Session.spot_id == spot_id,
                                                            models.Session.user_id == user.id)]
    return {"starts": meine_starts(ids, sport)}


# --- Gemerkte Routen (Jan, 16.10.2026) ---------------------------------------------------------
# Oeffentlich fuer alle sichtbar, angezeigt wird nur das Datum, nie wer sie gemerkt hat. Kein
# Freitext -> nichts zu moderieren; gegen Massen-Eintraege eine Obergrenze je Nutzer und Spot.
ROUTEN_JE_NUTZER_UND_SPOT = 20
ROUTE_MAX_PUNKTE = 60
ROUTE_MAX_ABSTAND_KM = 40.0      # alle Punkte in diesem Umkreis um den Spot (Umkreis-Regler bis 30 km + eigene Punkte)
UMKREIS_MAX_KM = 30.0            # Startplaetze aus dem Umkreis: hoechstens so weit ...
POSITIONEN_MAX = 50              # ... und hoechstens so viele
_EINSTELLUNGEN = {"min_starts": int, "start": list, "richtung": (int, type(None)), "min_m": (int, float),
                  "max_m": (int, float), "punkte": int, "ohne_kreuzung": bool, "rundkurs": bool,
                  "ausgeschlossen": list, "min_fahrer": int, "erstes_ziel": (list, type(None)), "ziel": (list, type(None)),
                  "eigene": list, "umkreis_km": (int, float)}
EIGENE_MAX = 20   # selbst gesetzte Punkte je Route (Routenplanung, „+" auf der Karte)


def _routen_schluessel(punkte: list) -> str:
    """Punktfolge auf ~11 m gerundet, richtungsunabhaengig: dieselbe Route = derselbe Schluessel."""
    seq = [f"{round(a, 4)},{round(b, 4)}" for a, b in punkte]
    return min(";".join(seq), ";".join(reversed(seq)))


def _route_meter(punkte: list) -> float:
    import math
    m = 0.0
    for (a1, b1), (a2, b2) in zip(punkte, punkte[1:]):
        m += math.hypot((b2 - b1) * 111320 * math.cos(math.radians(a1)), (a2 - a1) * 111320)
    return m


@router.get("/spot/{spot_id}/routen")
def spot_routen(spot_id: int, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)) -> list[dict]:
    """Gemerkte Routen eines Spots, je Route EIN Eintrag (juengstes Merkdatum). `eigene_id` nur,
    wenn man sie selbst gemerkt hat (zum Loeschen) — sonst nichts ueber die Merkenden."""
    R = models.GemerkteRoute
    zeilen = db.query(R).filter(R.spot_id == spot_id).order_by(R.created_at.desc()).all()
    return _routen_liste(zeilen, user.id)


def _routen_liste(zeilen, user_id: int) -> list[dict]:
    """Je Route (Schluessel je Spot) EIN Eintrag mit dem juengsten Merkdatum; `zeilen` neueste zuerst.
    `id` = die juengste Zeile (zum Verlinken), `eigene_id` nur bei den eigenen — nie wer sonst."""
    raus: dict[tuple, dict] = {}
    for z in zeilen:
        e = raus.get((z.spot_id, z.schluessel))
        if e is None:
            e = raus[(z.spot_id, z.schluessel)] = {
                "id": z.id, "schluessel": z.schluessel, "gemerkt_am": z.created_at.isoformat(),
                "punkte": json.loads(z.punkte_json), "einstellungen": json.loads(z.einstellungen_json or "{}"),
                "meter": round(z.meter), "eigene_id": None}
        if z.user_id == user_id and e["eigene_id"] is None:
            e["eigene_id"] = z.id
    return list(raus.values())


@router.get("/routen")
def alle_routen(min_m: float = Query(0, ge=0), max_m: float = Query(10_000_000, ge=0),
                user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Alle gemerkten Routen aller Spots fuer die Community-Seite (Jan, 16.10.2026), mit Spotname,
    gefiltert nach Gesamtlaenge. Wie je Spot: nur Datum, nie wer."""
    R, Sp = models.GemerkteRoute, models.Spot
    zeilen = (db.query(R).filter(R.meter >= min_m, R.meter <= max_m)
              .order_by(R.created_at.desc()).limit(2000).all())
    liste = _routen_liste(zeilen, user.id)
    namen = dict(db.query(Sp.id, Sp.name).filter(Sp.id.in_({z.spot_id for z in zeilen})).all()) if zeilen else {}
    spot_von = {z.id: z.spot_id for z in zeilen}
    for e in liste:
        e["spot_id"] = spot_von[e["id"]]
        e["spot_name"] = namen.get(e["spot_id"]) or ""
    return liste


@router.post("/spot/{spot_id}/routen")
def route_merken(spot_id: int, body: dict = Body(...), user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    import math
    sp = db.get(models.Spot, spot_id)
    if sp is None or sp.lat is None or sp.lon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    punkte = body.get("punkte")
    if not isinstance(punkte, list) or not (2 <= len(punkte) <= ROUTE_MAX_PUNKTE):
        raise HTTPException(422, "punkte")
    sauber = []
    for p in punkte:
        if (not isinstance(p, list) or len(p) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p)):
            raise HTTPException(422, "punkte")
        lat, lon = float(p[0]), float(p[1])
        if math.hypot((lon - sp.lon) * 111.32 * math.cos(math.radians(sp.lat)),
                      (lat - sp.lat) * 111.32) > ROUTE_MAX_ABSTAND_KM:
            raise HTTPException(422, "zu weit vom Spot")
        sauber.append([round(lat, 6), round(lon, 6)])
    roh = body.get("einstellungen") or {}
    if not isinstance(roh, dict):
        raise HTTPException(422, "einstellungen")
    einst = {k: roh[k] for k, typ in _EINSTELLUNGEN.items() if k in roh and isinstance(roh[k], typ)}
    if "eigene" in einst:
        # Selbst gesetzte Punkte (nicht aus echten Starts): nur in dieser gemerkten Route gespeichert
        einst["eigene"] = [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in einst["eigene"][:EIGENE_MAX]
                           if isinstance(p, list) and len(p) == 2
                           and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p)]
    if len(json.dumps(einst)) > 2500:
        raise HTTPException(422, "einstellungen")
    R = models.GemerkteRoute
    schl = _routen_schluessel(sauber)
    alt = db.query(R).filter(R.spot_id == spot_id, R.user_id == user.id, R.schluessel == schl).first()
    if alt is not None:                       # schon gemerkt -> nur das Datum auffrischen
        alt.created_at = datetime.now(timezone.utc)
        alt.einstellungen_json = json.dumps(einst)
        db.commit()
        return {"id": alt.id}
    if db.query(R).filter(R.spot_id == spot_id, R.user_id == user.id).count() >= ROUTEN_JE_NUTZER_UND_SPOT:
        raise HTTPException(status.HTTP_409_CONFLICT, "limit")
    z = R(spot_id=spot_id, user_id=user.id, schluessel=schl, punkte_json=json.dumps(sauber),
          einstellungen_json=json.dumps(einst), meter=_route_meter(sauber))
    db.add(z)
    db.commit()
    return {"id": z.id}


@router.delete("/spot/{spot_id}/routen/{route_id}")
def route_vergessen(spot_id: int, route_id: int, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    z = db.get(models.GemerkteRoute, route_id)
    if z is None or z.spot_id != spot_id or z.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    db.delete(z)
    db.commit()
    return {"ok": True}


@router.get("/schutzgebiete")
def schutzgebiete(w: float = Query(...), s: float = Query(...), e: float = Query(...), n: float = Query(...),
                  user: models.User = Depends(current_user)) -> dict:
    """Naturschutz-/FFH-Gebiete und Bade-/Fahrverbote im Ausschnitt (app/schutzgebiete.py, aus OSM,
    vom Server geholt und zwischengespeichert)."""
    from ..schutzgebiete import im_ausschnitt
    return im_ausschnitt(w, s, e, n)


def _foiler_sicht(db: Session, user: models.User, user_id: int, als: str | None = None):
    """Wer darf welche Teile der Foiler-Seite sehen — gemeinsam fuer die Seite und ihre Titel (Regeln s. foiler_profil).

    `als` (nur auf der EIGENEN Seite, Vorschau in Home › Profil, 04.11.2026): "freunde" = so wie Freunde sie sehen,
    "alle" = so wie alle anderen. Fuer fremde Seiten wird es ignoriert — sonst koennte man sich Freundesrechte erbitten."""
    from .settings import DEFAULTS, PUBLIC_PROFILE_KEYS
    from ..freunde import ist_freund
    u = db.get(models.User, user_id)
    if u is None or u.hidden or u.blocked or not u.social_allowed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    # 06.12.2026 „blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren": Sperre in einer der beiden
    # Richtungen -> die Foiler-Seite gibt es fuer den Betrachter nicht (Admins: blocks.ids_fuer liefert nichts).
    if u.id != user.id and u.id in blocks.ids_fuer(db, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    try:
        einst = json.loads(u.settings_json or "{}") or {}
    except ValueError:
        einst = {}
    sicht = dict(DEFAULTS["public_profile"])
    sicht.update(einst.get("public_profile") or {})
    # FREUNDE sehen die GANZE Seite (Jan, 15.10.2026): jeden Abschnitt, auch eine ganz abgeschaltete
    # Seite. So steht es im Bestaetigungsdialog, einen Schalter dafuer gibt es bewusst nicht.
    freund = ist_freund(db, user.id, u.id)
    if u.id == user.id and als == "freunde":
        freund = True
    if freund:
        sicht = {k: True for k in ("enabled",) + PUBLIC_PROFILE_KEYS}
    # Der Nutzer selbst darf seine Seite immer sehen — sonst kann er nicht pruefen, was andere
    # sehen, und genau das ist der Sinn der Schalter.
    if not sicht.get("enabled") and u.id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    return u, einst, sicht, freund


def _foiler_titel(db: Session, user: models.User, u: models.User) -> dict:
    """„Haelt aktuell diese Rekorde" fuer die Foiler-Seite — der teure Teil (rechnet alle Community-Rekorde). Seit
    03.11.2026 auch einzeln abrufbar (`/foiler/{id}/titel`), damit die Seite schon steht, bevor die Titel fertig sind."""
    raus: dict = {}
    # „Haelt aktuell diese Rekorde" — community-weit und je Spot, Fenster fest 12 Monate
    # (Jan, 08.09.2026). Verglichen wird ueber den Anzeigenamen: `owner_label` ist
    # deterministisch und Anzeigenamen sind eindeutig (ix_users_display_name).
    #
    # ALLE Kennzahlen, auch Early Bird / Nachteule / Carves (Jan: „es fehlen noch allerlei
    # rekorde" — an seinem Spot hielt er genau die vier, die zuerst fehlten). Das kostet die
    # eine schwere Abfrage von `_time_rows` (alle segments_json des Jahres, gemessen 200 ms
    # fuer 1787 Sessions); sie laeuft dank `cache` genau EINMAL je Request und deckt beide
    # Durchgaenge (community-weit + je Spot) ab.
    #
    # `carve_cache` steht absichtlich VORAB im Cache: `_carve_record` wuerde sonst
    # `_fill_carve_cache` aufrufen und dabei fehlende Carve-Zahlen SCHREIBEN. Eine
    # Profilseite rechnet nichts nach — sie liest, was da ist (geprueft 08.09.: 1787 von
    # 1787 community-sichtbaren Sessions haben den Cache, es fehlt nichts).
    #
    # ZWEI BASEN, zwei Zeilen (Jan, 08.09.2026). Vorgeschichte in einem Satz: erst rechnete
    # die Seite ueber ALLE Aufnahmen, dann sah Jan, dass ein Fahrer in den Community-Rekorden
    # viermal steht und auf seiner Profilseite einmal — die Bestenliste zeigt per Vorbelegung
    # nur die praezisen Accel-Aufnahmen. Statt eine Basis zu waehlen und die andere Haelfte
    # der Wahrheit zu verschweigen, liefert die Seite jetzt BEIDE: genau die zwei Zustaende,
    # die der Umschalter auf der Community-Seite hat („nur Accel" / „alle"). Jeder Titel
    # bleibt damit dort nachpruefbar — und Fahrer ohne Beschleunigungsdaten (Suunto/COROS/
    # FIT-Importe, FR55) tauchen in der Zeile „alle" auf, statt titellos zu bleiben.
    #
    # Die zweite Zeile ist BEWUSST „nur GPS" und nicht „alle": `accel_only=False` ist nicht
    # das Gegenteil von `True`, sondern die Summe aus beidem — dann stuende derselbe
    # Accel-Rekord in beiden Zeilen und die zweite waere nichts als eine Wiederholung.
    # Mit der disjunkten Haelfte vergleicht jede Zeile Gleiches mit Gleichem: eine Uhr ohne
    # Bewegungssensor misst Strecke und Tempo, nur eben keine Pumps.
    #
    # `carve_cache` steht absichtlich vorab im Cache: `_carve_record` wuerde sonst
    # `_fill_carve_cache` aufrufen und dabei fehlende Carve-Zahlen SCHREIBEN. Eine
    # Profilseite rechnet nichts nach — sie liest, was da ist (geprueft 08.09.: 1787 von
    # 1787 community-sichtbaren Sessions haben den Cache).
    mein = owner_label(u.display_name, u.id)
    cut = _cutoff("365d")
    cache: dict = {"carve_cache": True}
    titel: list[dict] = []
    for basis, nur_accel, nur_gps in (("accel", True, False), ("gps", False, True)):
        for m in METRICS:
            e = _record_entry(db, m, cut, viewer_id=user.id, accel_only=nur_accel,
                              sport="pumpfoil", cache=cache, nur_gps=nur_gps)
            if e.get("name") and e["name"] == mein:
                titel.append({"metric": m, "value": e["value"], "basis": basis,
                              "started_at": e.get("started_at"), "spot": e.get("spot"),
                              "session_id": e.get("session_id")})
    raus["titel"] = titel

    # Die Spot-Zeilen bleiben EINE Basis, sonst waeren es zwei Zeilen je Spot (bei diesem Fahrer
    # acht statt vier). Genommen wird die, die der Fahrer selbst auf der Community-Seite
    # vorgesetzt bekaeme — dieselbe Regel wie in der PWA (`useAccelDefault` ->
    # `loadHasAccel`): mit eigenen Accel-Aufnahmen der Filter, ohne sie ohne ihn.
    hat_accel = (_community(db.query(S.id), user.id, True, "pumpfoil")
                 .filter(S.user_id == u.id).first() is not None)
    basis_accel = bool(hat_accel)
    raus["titel_accel"] = basis_accel     # damit die Seite sagen kann, worauf sie sich beruft

    # Spot-Rekorde: EINE Abfrage je Kennzahl fuer ALLE Spots (Fensterfunktion), nicht eine
    # je Spot — sonst waeren es bei einem Vielreisenden hundert Abfragen. Sessions ohne
    # `spot_id` bleiben draussen, die haetten keinen Link.
    spot_titel: list[dict] = []
    for m in REC_COL:
        valcol, _ = REC_COL[m]
        rn = func.row_number().over(partition_by=S.spot_id, order_by=(valcol.desc(), S.started_at.asc(), S.id.asc())).label("rn")
        sub = _community(db.query(S.spot_id.label("sid"), S.user_id.label("uid"),
                                  valcol.label("val"), S.started_at.label("st"),
                                  S.id.label("session_id"), rn),
                         user.id, basis_accel, "pumpfoil")
        # Verborgene Aufnahmen gehoeren zu keinem echten Spot (wie _spot_cond) — sonst verriete der
        # Spot-Titel mit Link den echten Ort (Security-Review 29.10.2026).
        sub = sub.filter(valcol > 0, S.spot_id.isnot(None), not_(_verborgen_cond(db)))
        if cut is not None:
            sub = _ab(sub, cut, S.started_at)
        sub = sub.subquery()
        for sid, val, st, ses_id in (db.query(sub.c.sid, sub.c.val, sub.c.st, sub.c.session_id)
                                     .filter(sub.c.rn == 1, sub.c.uid == u.id).all()):
            spot_titel.append({"metric": m, "value": round(float(val), 2), "spot_id": int(sid),
                               "started_at": st.isoformat() if st else None,
                               "session_id": ses_id})

    # Early Bird / Nachteule je Spot: dieselben Zeilen wie community-weit, in Python nach
    # Ortsnamen gruppiert (die Sekundenwerte haengen an der Spot-Zeitzone, nicht an SQL).
    # Gleichstand behaelt die erste Zeile — genau wie in `_time_record`.
    bestzeit: dict[tuple[str, str], tuple] = {}
    for st, sid, name, place, _av, _pv, _tz, eb_val, no_val in _time_rows(
            db, None, user.id, basis_accel, "pumpfoil", cache):
        if not place or (cut is not None and st < cut):
            continue
        for m, val in (("early_bird", eb_val), ("night_owl", no_val)):
            alt = bestzeit.get((m, place))
            besser = alt is None or (val < alt[0] if m == "early_bird" else val > alt[0])
            if besser:
                bestzeit[(m, place)] = (val, sid, st, name)
    zeit_sieger = [(m, w) for (m, _place), w in bestzeit.items() if w[3] == mein]
    if zeit_sieger:
        # Spot-ID der Sieger-Session nachziehen (die Zeilen kennen nur den Ortsnamen).
        sids = dict(db.query(S.id, S.spot_id).filter(S.id.in_([w[1] for _m, w in zeit_sieger])).all())
        for m, (val, sid, st, _n) in zeit_sieger:
            if sids.get(sid):
                spot_titel.append({"metric": m, "value": round(val, 2),
                                   "spot_id": int(sids[sid]),
                                   "started_at": st.isoformat() if st else None,
                                   "session_id": sid})

    # Carves >180° je Spot: Summe je (Spot, Nutzer), Sieger per Fensterfunktion UEBER der
    # Gruppierung. Ohne `session_id`/Datum — der Rekord gehoert einem Zeitraum, nicht einer
    # Session (s. `_carve_record`).
    carve_summe = func.coalesce(func.sum(AR.carve_m + AR.carve_l), 0)
    crn = func.row_number().over(partition_by=S.spot_id, order_by=carve_summe.desc()).label("rn")
    csub = _community(db.query(S.spot_id.label("sid"), S.user_id.label("uid"),
                               carve_summe.label("val"), crn),
                      user.id, basis_accel, "pumpfoil")
    csub = csub.filter(AR.carve_m.isnot(None), S.spot_id.isnot(None), not_(_verborgen_cond(db)))
    if cut is not None:
        csub = _ab(csub, cut, S.started_at)
    csub = csub.group_by(S.spot_id, S.user_id).subquery()
    for sid, val in (db.query(csub.c.sid, csub.c.val)
                     .filter(csub.c.rn == 1, csub.c.uid == u.id, csub.c.val > 0).all()):
        spot_titel.append({"metric": "carves180", "value": float(int(val)),
                           "spot_id": int(sid), "started_at": None, "session_id": None})

    # Ein Spot-Rekord ist nur etwas wert, wenn dort ueberhaupt jemand anderes faehrt
    # (Jan, 08.09.2026): am eigenen Hausteich ohne Mitbewerber haelt man zwangslaeufig
    # jeden Rekord. Statt sie zu verschweigen, wird der Spot als `allein` markiert — die
    # Oberflaeche schreibt dort „Einzelkaempfer an diesem Spot" statt der Liste, das ist
    # ehrlicher und liest sich besser als zehn Titel ohne Gegner.
    # Gezaehlt wird im GLEICHEN Fenster wie die Rekorde selbst — wer vor drei Jahren
    # einmal dort war, macht den Spot heute nicht umkaempft.
    if spot_titel:
        # Diese Zaehlung laeuft bewusst OHNE Accel-Filter (also nicht auf `basis_accel`):
        # „Faehrt hier noch jemand?" ist eine Aussage ueber MENSCHEN, nicht ueber die
        # Aufnahmequalitaet. Sonst waere jemand „einziger Foiler am Spot", nur weil die
        # anderen dort mit einer GPS-Uhr oder per Konto-Import aufgezeichnet haben.
        fahrer = _community(db.query(S.spot_id, func.count(func.distinct(S.user_id))),
                            user.id, False, "pumpfoil")
        fahrer = fahrer.filter(S.spot_id.in_({x["spot_id"] for x in spot_titel}))
        if cut is not None:
            fahrer = _ab(fahrer, cut, S.started_at)
        genug = {sid for sid, n in fahrer.group_by(S.spot_id).all() if (n or 0) >= 2}
        for x in spot_titel:
            x["allein"] = x["spot_id"] not in genug
    if spot_titel:
        namen = dict(db.query(models.Spot.id, models.Spot.name)
                     .filter(models.Spot.id.in_({x["spot_id"] for x in spot_titel})).all())
        for x in spot_titel:
            x["spot"] = namen.get(x["spot_id"]) or "—"
        # Nach Spot gruppiert, innerhalb des Spots in der Reihenfolge der Rekord-Kacheln:
        # sonst steht „Max. Puls" vor „Weitester Lauf" und die Seite liest sich zufaellig.
        reihung = {m: i for i, m in enumerate(METRICS)}
        spot_titel.sort(key=lambda x: (x["spot"], reihung.get(x["metric"], 99)))
    raus["spot_titel"] = spot_titel
    return raus


def _foiler_zeit(fn):
    """„Uhrzeit verbergen" fuer die Foiler-Seite EINES Nutzers: Zeilen tragen dort oft keine user_id (seine Rekorde, Medien)
    — verbirgt er die Uhrzeit, gilt das fuer alle Zeilen; auch in seiner Vorschau „als andere" (`als`)."""
    import copy
    import functools

    @functools.wraps(fn)
    def w(*a, **kw):
        out = fn(*a, **kw)
        db, betrachter, ziel = kw.get("db"), kw.get("user"), kw.get("user_id")
        if db is None or ziel not in zeitverbergen.nutzer_ids(db):
            return out
        if getattr(betrachter, "id", None) == ziel and not kw.get("als"):
            return out
        return zeitverbergen.baum_anwenden(db, copy.deepcopy(out), None, alle=True)
    return w


@router.get("/foiler/{user_id}/titel")
@_foiler_zeit
def foiler_titel(user_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
                 als: str | None = Query(None, pattern="^(freunde|alle)$")) -> dict:
    """Nur die Rekord-Titel der Foiler-Seite (03.11.2026) — das Web laedt die Seite mit `titel=false` und holt sie
    hiernach, damit die Seite nicht auf den teuren Teil wartet. Dieselben Sichtbarkeitsregeln wie die Seite."""
    u, _einst, sicht, _freund = _foiler_sicht(db, user, user_id, als)
    if u.id == user.id and als == "alle" and not sicht.get("enabled"):
        return {}
    return _foiler_titel(db, user, u) if sicht.get("titles") else {}


@router.get("/foiler/{user_id}")
@_foiler_zeit
def foiler_profil(user_id: int, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db), titel: bool = Query(True),
                  als: str | None = Query(None, pattern="^(freunde|alle)$")) -> dict:
    """Oeffentliche Foiler-Seite EINES Nutzers — nur was er selbst freigegeben hat.

    Anmeldung noetig, wie im ganzen Community-Bereich: die Seite ist fuer andere FOILER
    sichtbar, nicht fuer Suchmaschinen.

    Die Sichtbarkeit entscheidet der SERVER, nicht die Oberflaeche. Vier Gruende fuer ein 404,
    und jeder davon ist eine bestehende Zusage:
      * `hidden` / `blocked` — von der Moderation weggenommen.
      * `social_allowed = False` — das Alters-Tor (unter 13 gibt es keine sozialen Flaechen).
      * `public_profile.enabled = False` — der Nutzer hat die Seite abgeschaltet.
    Ein 404 statt 403, damit die Antwort nicht verraet, dass das Konto existiert.

    Zur Sessionliste: am 04.09.2026 war entschieden, dass es KEINE Liste je Nutzer gibt (aus
    gebuendelten Sessions liest man Spot, Wochentage und Uhrzeiten ab). Am 08.09.2026 hat Jan
    fuer diese Seite die letzten FUENF ausdruecklich gewollt. Fuenf sind kein Archiv, und jede
    davon steht mit Name, Spot und Uhrzeit ohnehin im Community-Feed. Die vollstaendige Liste
    bleibt weiterhin unerwuenscht — wer hier "limit" hochdreht, baut genau das, was abgelehnt
    wurde. Abschaltbar wie alles andere (`public_profile.sessions`).

    Rekorde fest auf 365 Tage und ueber ALLE Foils (Vorgabe Jan): eine Fensterwahl waere eine
    Bedienoberflaeche fuer fremde Daten, und „Allzeit" macht aus einem Konto ein Archiv.
    """
    from .settings import DEFAULTS, PUBLIC_PROFILE_KEYS
    from .sessions import compute_overall_stats

    from ..freunde import beziehung
    try:  # Federation: Fahrer einer Partner-Instanz -> deren Foiler-Seite (live von der Heimat)
        from ..federation.modelle import FedFremdNutzer as _FN
        _n = db.query(_FN).filter_by(user_id=user_id).first()
        if _n is not None:
            return {"id": user_id, "fed_fid": _n.id, "name": _n.display_name, "zeigt": {}}
    except Exception:  # noqa: BLE001
        pass
    u, einst, sicht, freund = _foiler_sicht(db, user, user_id, als)
    # Vorschau „alle" auf der eigenen Seite: ohne die Rechte, die nur der Besitzer hat (Gewicht).
    vorschau_alle = u.id == user.id and als == "alle"

    raus: dict = {
        "id": u.id,
        "name": u.display_name,
        "avatar_url": u.avatar_url,
        "ich": u.id == user.id,
        "aus": not sicht.get("enabled"),      # nur der Besitzer sieht das
        "zeigt": {k: bool(sicht.get(k)) for k in PUBLIC_PROFILE_KEYS},
        # Aus Sicht des Betrachters: "freund" | "angefragt" | "eingehend" | None (Knopf + Dialog).
        "freundschaft": beziehung(db, user.id, u.id),
        # Darf hier ueberhaupt eine Anfrage gestellt werden? (Altersgrenze, Sperre, Testkonto)
        "freundschaft_moeglich": _freundschaft_moeglich(db, user, u),
    }
    if vorschau_alle and not sicht.get("enabled"):
        # Andere bekommen hier ein 404 — die Vorschau sagt das, statt eine Seite zu zeigen, die es fuer sie nicht gibt.
        raus["vorschau_ausgeblendet"] = True
        return raus
    # Supporter-Badge oeffentlich auf der Profilseite, mit Text fuer genau diese Stufe (Jan, 23.10.2026).
    from .. import supporter as _sup
    _st = _sup.uebersicht(db, [u.id]).get(u.id) or {}
    if _st.get("sichtbar") and _st.get("stufe"):
        raus["supporter"] = {"stufe": _st["stufe"], "tage_jahr": _st["tage_jahr"]}
    # Event-Abzeichen (Teams Stufe 3, docs/TEAMS.md): Plaetze 1–3, nur aus freigegebenen Teams.
    from ..teams import abzeichen as _abz
    raus["team_abzeichen"] = _abz(db, u.id)
    # Nationalitaet und Teams oben auf der Profilseite (Jan, 05.11.2026). Das Land steht ohnehin neben dem Namen in
    # jeder Bestenliste (_laender), hier also nichts Neues. Teams nur mit freigegebenem Auftritt und deren freigegebener
    # Name, wie bei den Abzeichen — ein internes Team wuerde sonst ueber die Foiler-Seite bekannt.
    raus["land"] = _laender(db, {u.id}).get(u.id)
    from .. import teams as _T
    raus["teams"] = [{k: a[k] for k in ("slug", "name", "logo_url", "farbe", "land")}
                     for t in db.query(models.Team).filter(models.Team.id.in_(_T.mitglieder_team_ids(db, u.id)))
                                .order_by(models.Team.frei_name).all()
                     if _T.oeffentlich_sichtbar(t) for a in [_T.auftritt(t, False)]]
    # Gewicht nur fuer Freunde (und einen selbst), auch wenn „Gewicht verbergen" an ist.
    if freund or (u.id == user.id and not vorschau_alle):
        try:
            kg = float(einst.get("weight_kg") or 0)
        except (TypeError, ValueError):
            kg = 0.0
        raus["gewicht_kg"] = round(kg) if kg > 0 else None
    if sicht.get("join"):
        raus["seit"] = u.created_at.date().isoformat()
    if sicht.get("homespot"):
        raus["homespot"] = (einst.get("homespot") or "") or None
        # Der Homespot soll auf den Spot verlinken (Jan, 08.09.2026). Gespeichert ist nur ein
        # NAME, gebraucht wird die Spot-ID (`/sessions?spot=<id>`). Aufgeloest wird ueber die
        # juengste eigene Session an diesem Ort — nicht ueber `spots.name`: Namen sind nicht
        # eindeutig (mehrere „Illmensee"-Cluster sind moeglich, s. models.Spot.area_name), und
        # die eigene Session zeigt garantiert auf den Cluster, an dem er wirklich faehrt.
        if raus["homespot"]:
            sid = (db.query(models.Session.spot_id)
                   .filter(models.Session.user_id == u.id,
                           models.Session.place_name == raus["homespot"],
                           models.Session.spot_id.isnot(None),
                           models.Session.deleted == False)  # noqa: E712
                   .order_by(models.Session.started_at.desc()).limit(1).scalar())
            if sid is None:
                # Kein eigener Track dort (z. B. Homespot per Hand gesetzt) -> ueber den Namen,
                # zusammengefuehrte Cluster ausgenommen.
                sid = (db.query(models.Spot.id)
                       .filter(models.Spot.name == raus["homespot"],
                               models.Spot.merged_into.is_(None))
                       .order_by(models.Spot.id).limit(1).scalar())
            raus["homespot_id"] = int(sid) if sid else None
    if sicht.get("watch"):
        # Nur die ZULETZT benutzte Uhr (Jan, 08.09.2026). Nicht die meistgenutzte und schon gar
        # nicht alle je gepairten Geraete: Jan hat zehn davon (darunter „Garmin", „Phone", zwei
        # Amazfits) — auf einer Profilseite ist das Rauschen, gefragt ist „womit faehrt der".
        # Sortiert wird nach der letzten AUFNAHME, nicht nach dem Pairing; Attrappen raus.
        # Es bleibt eine Liste, damit die Clients nicht umgebaut werden muessen, wenn wir hier
        # je wieder zwei zeigen wollen.
        DT = models.DeviceToken
        namen: list[str] = []
        for lab, _zuletzt in (db.query(DT.label, func.max(models.Session.started_at))
                              .join(models.Session, models.Session.device_id == DT.id)
                              .filter(DT.user_id == u.id, DT.label.isnot(None),
                                      models.Session.deleted == False)  # noqa: E712
                              .group_by(DT.label)
                              .order_by(func.max(models.Session.started_at).desc()).all()):
            kurz = unquote((lab or "").split("/")[0].strip())
            if kurz and not _ist_attrappe(kurz) and kurz not in namen:
                namen.append(kurz)
            if namen:
                break
        raus["uhren"] = namen
    if sicht.get("foil"):
        # Alle Foils der letzten 12 MONATE, zuletzt benutztes zuerst (Jan, 08.09.2026 — erst
        # zwei, dann alle, dann auf ein Jahr begrenzt). Dasselbe Fenster wie die Rekorde:
        # sonst stehen hier Fluegel, die jemand vor drei Jahren einmal gefahren hat, und die
        # Zeile beschreibt nicht mehr, womit er heute unterwegs ist. Sortiert nach der letzten
        # Fahrt, nicht nach Haeufigkeit.
        foil_cut = _cutoff("365d")
        fq = (db.query(models.Foil.brand, models.Foil.model, models.Foil.size,
                       func.max(models.Session.started_at))
              .join(models.Session, models.Session.foil_id == models.Foil.id)
              .filter(models.Session.user_id == u.id,
                      models.Session.deleted == False)  # noqa: E712
              .group_by(models.Foil.brand, models.Foil.model, models.Foil.size))
        if foil_cut is not None:
            fq = _ab(fq, foil_cut, models.Session.started_at)
        reihen = fq.order_by(func.max(models.Session.started_at).desc()).all()
        raus["foils"] = [{"brand": b, "model": m, "size": g} for b, m, g, _ in reihen]
    if sicht.get("channel"):
        # Eigener YouTube-Kanal, aber NUR der freigegebene und nicht geblockte (Jan, 08.09.2026).
        # `pending_url` bleibt draussen: eine eingereichte Aenderung ist noch nicht geprueft, und
        # ueber diese Seite waere sie sonst trotzdem oeffentlich. Neue Auskunft ist das keine —
        # freigegebene Kanaele speisen ohnehin den Community-Feed.
        k = (db.query(models.SocialChannel)
             .filter(models.SocialChannel.user_id == u.id,
                     models.SocialChannel.url.isnot(None),
                     models.SocialChannel.blocked.isnot(True)).first())
        if k and k.url:
            raus["kanal"] = k.url

    if sicht.get("records"):
        # Genau wie die eigene Startseite: `accel_only=False` (dort ist der Umschalter
        # „alle | nur Accel" auf ALLE vorbelegt) und die persoenliche Empfindlichkeit des
        # Nutzers. Mit `accel_only=True` sahen Konto-Importe fast leer aus — luk kam auf 27
        # von 741 Sessions, weil Suunto/FIT-Importe keine Beschleunigungsdaten mitbringen.
        # Zeitfenster fest 12 Monate (Vorgabe Jan, 08.09.2026), kein Umschalter auf der Seite.
        # Nur die Standardsportart des Fahrers (Jan, 14.11.2026: „oben bitte nur pumpfoil zaehlen (bzw. gem.
        # eingestellter standardsportart), weil genau die fehlt ja unten unter 'andere sportarten'") — vorher alle
        # Sportarten, dann stand z. B. ein Kite-Mountainboard-Lauf als „Weitester Lauf". Die anderen Sportarten zeigt
        # `sport_rekorde` darunter.
        try:
            std_sport = (json.loads(u.settings_json or "{}") or {}).get("default_sport_class") or "pumpfoil"
        except (ValueError, TypeError):
            std_sport = "pumpfoil"
        raus["rekorde"] = compute_overall_stats(
            db, u.id, False, sens=(u.foil_sensitivity or "normal"), period="365d", sport=std_sport)
        raus["rekorde_sport"] = std_sport
        # Bestwerte je Sportart (20.10.2026), gleiches Zeitfenster.
        from .. import sportrekorde
        raus["sport_rekorde"] = sportrekorde.persoenlich(db, u.id, _cutoff("365d"))

    # Sichtbarkeit der Sessions dieses Nutzers — dieselben Riegel wie im Feed (`latest_photos`):
    # geloescht, gemeldet, gesperrtes Konto, laufende Aufnahme und Nicht-Pumpfoil fallen raus.
    # Der Besitzer sieht seine eigene Seite mit denselben Filtern, damit „was sehen andere"
    # wirklich stimmt.
    sicht_s = (models.Session.deleted.isnot(True), models.Session.flagged.isnot(True),
               models.Session.user_id == u.id,
               # Federation (02.12.2026): eigene Messung des Betreibers steht beim Fahrer mit (gekennzeichnet)
               or_(models.Session.is_pumpfoil.is_(True), models.Session.data_quality == "betreiber"),
               models.Session.needs_classification.isnot(True),
               models.Session.status.notin_(("recording", "live")))

    if sicht.get("media"):
        # ALLE Medien an eigenen Sessions (Jan, 08.09.2026), neueste zuerst: Fotos und verlinkte
        # Videos. Nur YouTube-Videos kommen als Kachel mit, weil nur die ein Vorschaubild haben,
        # das UNSER Server ausliefert (`/api/public/video-thumb/<id>`) — Instagram/TikTok gaeben
        # es nur ueber ein Dritt-Skript her, und das gibt es hier nicht (0 Cookies).
        # Die Obergrenze ist ein Schutz fuer die Antwortgroesse, keine Auswahl: wer sie erreicht,
        # hat mehr als 200 Medien, und dann ist die Seite ohnehin voll.
        P, V = models.SessionPhoto, models.SessionVideo
        medien: list[dict] = []
        for pid, url, cts, sid, sts in (db.query(P.id, P.url, P.created_at, P.session_id,
                                                 models.Session.started_at)
                                        .select_from(P)
                                        .join(models.Session, P.session_id == models.Session.id)
                                        .filter(P.blocked.isnot(True), sichtbar(P), *sicht_s)
                                        .order_by(P.id.desc()).limit(200).all()):
            medien.append({"kind": "photo", "_ts": cts or sts, "url": url,
                           "thumb_url": _thumb(url), "youtube_url": None, "session_id": sid,
                           "started_at": sts.isoformat() if sts else None})
        for yturl, cts, sid, sts in (db.query(V.youtube_url, V.created_at, V.session_id,
                                              models.Session.started_at)
                                     .select_from(V)
                                     .join(models.Session, V.session_id == models.Session.id)
                                     .filter(V.blocked.isnot(True), sichtbar(V),
                                             V.youtube_url.op("~*")("youtube|youtu\\.be"), *sicht_s)
                                     .order_by(V.id.desc()).limit(200).all()):
            medien.append({"kind": "video", "_ts": cts or sts, "url": None, "thumb_url": None,
                           "youtube_url": yturl, "session_id": sid,
                           "started_at": sts.isoformat() if sts else None})
        _boden = datetime.min.replace(tzinfo=timezone.utc)
        medien.sort(key=lambda x: x["_ts"] or _boden, reverse=True)
        for m in medien:
            m.pop("_ts", None)
        raus["medien"] = medien[:200]

    if sicht.get("spots"):
        # Spots, zu denen er eine Beschreibung geschrieben hat. Ausgeblendete (Community-Meldung)
        # bleiben draussen, leere Texte zaehlen nicht als Beschreibung.
        SN = models.SpotNote
        raus["spot_notizen"] = [
            {"spot_id": sid, "name": name or "—", "area_name": area}
            for sid, name, area in (db.query(models.Spot.id, models.Spot.name, models.Spot.area_name)
                                    .select_from(SN).join(models.Spot, SN.spot_id == models.Spot.id)
                                    .filter(SN.user_id == u.id, SN.hidden.isnot(True),
                                            SN.text.isnot(None), SN.text != "",
                                            models.Spot.merged_into.is_(None))
                                    .order_by(SN.updated_at.desc()).limit(50).all())
        ]

    if sicht.get("titles") and titel:
        raus.update(_foiler_titel(db, user, u))

    if sicht.get("sessions"):
        # Die letzten FUENF, in derselben Form wie die eigene Sessionliste (dieselbe Karte im
        # Web). `owned=False` haelt die Besitzer-Felder heraus (Meldungen, Widerspruch,
        # App-Version, Auto-Begruendung) — die Zahl 5 ist die Zusage, nicht nur eine Vorgabe.
        from .sessions import _session_out
        rows = (db.query(models.Session)
                .options(joinedload(models.Session.result)
                         .defer(models.AnalysisResult.track_geojson)
                         .defer(models.AnalysisResult.segments_json)
                         .defer(models.AnalysisResult.accel_windows_json))
                .filter(*sicht_s)
                .order_by(models.Session.started_at.desc()).limit(5).all())
        outs = [_session_out(r, with_analysis=True, slim=True, owned=False,
                             owner_name=owner_label(u.display_name, u.id),
                             owner_avatar_url=u.avatar_url) for r in rows]
        ids = [r.id for r in rows]
        if ids:
            # Vorschaubild + Fotoanzahl + Likes im Batch (kein N+1) — genau die Felder, die die
            # Session-Karte anzeigt.
            thumb: dict[int, str] = {}
            anzahl: dict[int, int] = {}
            for sid, url in (db.query(models.SessionPhoto.session_id, models.SessionPhoto.url)
                             .filter(models.SessionPhoto.session_id.in_(ids),
                                     models.SessionPhoto.blocked.isnot(True), sichtbar(models.SessionPhoto))
                             .order_by(models.SessionPhoto.id.desc()).all()):
                anzahl[sid] = anzahl.get(sid, 0) + 1
                thumb.setdefault(sid, _thumb(url))
            videos: dict[int, str] = {}
            for sid, vurl in (db.query(models.SessionVideo.session_id, models.SessionVideo.youtube_url)
                              .filter(models.SessionVideo.session_id.in_(ids),
                                      models.SessionVideo.blocked.isnot(True), sichtbar(models.SessionVideo))
                              .order_by(models.SessionVideo.id).all()):
                videos.setdefault(sid, vurl)
            likes, meine = blocks.session_likes(db, ids, user)   # 06.12.2026: ohne Likes gesperrter Konten
            geraete = dict((i, geraete_label(l, pl)) for i, l, pl in
                           db.query(models.DeviceToken.id, models.DeviceToken.label,
                                    models.DeviceToken.platform)
                           .filter(models.DeviceToken.id.in_({r.device_id for r in rows if r.device_id}))
                           .all()) if any(r.device_id for r in rows) else {}
            foils = {f.id: f for f in db.query(models.Foil)
                     .filter(models.Foil.id.in_({r.foil_id for r in rows if r.foil_id})).all()} \
                if any(r.foil_id for r in rows) else {}
            from .. import kommentare
            kanz = kommentare.anzahl(db, ids, user)
            for o, r in zip(outs, rows):
                o.thumb_url = thumb.get(o.id)
                o.photo_count = anzahl.get(o.id, 0)
                o.video_url = videos.get(o.id)
                o.like_count = int(likes.get(o.id, 0))
                o.comment_count = kanz.get(o.id, 0)
                o.liked = o.id in meine
                lbl = geraete.get(r.device_id) if r.device_id else None
                if lbl:
                    o.device_label = unquote(lbl.split("/")[0].strip())
                elif import_geraet(r.session_uuid, r.device_model):
                    o.device_label = r.device_model   # Garmin Connect: „Garmin [Geraet]" (Markenvorgabe)
                f = foils.get(r.foil_id) if r.foil_id else None
                if f:
                    o.foil = {"id": f.id, "brand": f.brand, "model": f.model, "size": f.size,
                              "aspect_ratio": round((f.span_cm ** 2) / f.area_cm2, 2) if f.area_cm2 else None}
        raus["sessions"] = [o.model_dump() for o in outs]
    return raus


@router.get("/watch-stats")
def watch_stats(_user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Community-Aggregat je Uhr-Modell (device_tokens.label). Nur Sessions mit gepaartem Gerät.

    Bewusst OHNE Sport- und Accel-Filter (Jan, 28.08.: „bei einem Uhren-Stand sollten wir einfach
    alle Uhren anzeigen, da ist es uns egal, welcher Sport und auch egal, ob Accel-Daten da waren").
    Hier zählt die AUFNAHME, nicht ihr Inhalt: eine Uhr, die im GPS-Modus läuft (Instinct 2,
    FR 55), erschien sonst systematisch mit weniger Sessions, als sie wirklich aufgezeichnet hat.
    Die Integritäts-Filter bleiben (gelöscht, gemeldet, blockiert/versteckt, laufende Aufnahme,
    Datenmüll).

    Auf die Kennzahlen wirkt das NICHT verzerrend: Sessions ohne erkanntes Foiling steuern 0 zu
    Distanz und Zeit bei (Ø-Speed ist Distanz/Zeit), Maxima bleiben Maxima, und `avg_cadence_hz`
    ist dort NULL — SQL-AVG überspringt das. Es ändern sich also nur Sessions- und Foiler-Zahl,
    und genau die sollen vollständig sein."""
    DT = models.DeviceToken
    rows = (
        _community(db.query(
            DT.label,
            func.count(func.distinct(S.id)),
            func.count(func.distinct(S.user_id)),
            func.sum(AR.foiling_distance_m),
            func.sum(AR.foiling_time_s),
            func.sum(PA.col_pump_count()),
            func.max(AR.best_distance_m),
            func.max(AR.best_speed_mps),
            func.avg(PA.col_avg_cadence_hz()),
        ), _user.id, sport="all", nur_foiling=False).join(DT, S.device_id == DT.id)
        .filter(S.device_id.isnot(None), DT.label.isnot(None))
        .group_by(DT.label).all()
    )
    # Modelle über den ersten Teil vor "/" zusammenfassen (lange partNumber-Gruppen).
    agg: dict[str, dict] = {}
    for label, n_sess, n_users, sum_dist, sum_time, sum_pumps, best_dist, best_spd, avg_hz in rows:
        if _ist_attrappe(label):
            continue
        # Prozent-Kodierung aufloesen: EIN Zepp-Geraet hat seinen Namen URL-kodiert gemeldet
        # (`Amazfit%20T-Rex%203%20(8716545)`, Token 558). Auch das ist Vorsorge — dieses Token hat
        # keine lebende Session, taucht also derzeit nirgends auf. Kommt es wieder, waere es sonst
        # eine zweite Zeile fuer dasselbe Modell.
        key = unquote(label or "").split("/")[0].strip() or "—"
        a = agg.setdefault(key, {"watch": key, "sessions": 0, "users": 0, "dist": 0.0, "time": 0.0,
                                 "pumps": 0.0, "best_dist": 0.0, "best_spd": 0.0, "hz": []})
        a["sessions"] += int(n_sess or 0)
        a["users"] += int(n_users or 0)   # grobe Summe je label-Variante (selten >1 Variante/Modell)
        a["dist"] += float(sum_dist or 0.0)
        a["time"] += float(sum_time or 0.0)
        a["pumps"] += float(sum_pumps or 0.0)
        a["best_dist"] = max(a["best_dist"], float(best_dist or 0.0))
        a["best_spd"] = max(a["best_spd"], float(best_spd or 0.0))
        if avg_hz:
            a["hz"].append(float(avg_hz))
    out = [{
        "watch": a["watch"], "sessions": a["sessions"], "users": a["users"],
        "foiling_km": round(a["dist"] / 1000.0, 1),
        "avg_speed_kmh": round(a["dist"] / a["time"] * 3.6, 1) if a["time"] > 0 else None,
        "best_distance_m": round(a["best_dist"]) if a["best_dist"] else None,
        "best_speed_kmh": round(a["best_spd"] * 3.6, 1) if a["best_spd"] else None,
        "avg_pump_hz": round(sum(a["hz"]) / len(a["hz"]), 2) if a["hz"] else None,
    } for a in agg.values()]
    out.sort(key=lambda x: x["sessions"], reverse=True)
    return out


# ------------------------------------------------------------------ Top-Liked ----
@router.get("/top-liked")
def top_liked(
    period: str = "all", limit: int = 3,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    # Der Zeitraum gilt fuer die LIKES, nicht fuers Fahrtdatum (Jan, 03.11.2026: „Heute" soll zeigen, was heute geliked
    # wurde — auch an einer Session von letzter Woche).
    likes_q = db.query(models.SessionLike.session_id, func.count().label("n"))
    likes_sq = _ab(likes_q, _cutoff(period), models.SessionLike.created_at).group_by(models.SessionLike.session_id).subquery()
    q = _ohne_gesperrte(db, _community(db.query(*BRIEF_COLS, likes_sq.c.n), user.id), user).join(
        likes_sq, likes_sq.c.session_id == S.id)   # 06.12.2026: Sessions gesperrter Konten nicht zeigen
    rows = q.order_by(likes_sq.c.n.desc(), S.started_at.desc()).limit(min(max(limit, 1), 20)).all()
    return _attach_social(db, user, [_brief(*r[:len(BRIEF_COLS)], verbergende=_verbergende_nutzer(db)) for r in rows])


# ------------------------------------------------------------ Meist kommentiert ----
@router.get("/top-commented")
def top_commented(
    period: str = "all", limit: int = 3,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Wie top-liked, nach der Zahl sichtbarer Kommentare im Zeitraum (Jan, 03.11.2026). Gezaehlt wie die Zahl auf den Karten
    (kommentare.anzahl): ohne ausgeblendete Kommentare und ohne die versteckter Konten; Inhaber mit abgeschalteten
    Kommentaren fallen raus."""
    from .. import kommentare
    M = models.ChatMessage
    sid_expr = cast(func.substr(M.scope, len(kommentare.PRAEFIX) + 1), Integer)
    # Zeitraum = wann kommentiert wurde, nicht wann gefahren (wie top-liked, Jan 03.11.2026).
    komm_q = (db.query(sid_expr.label("sid"), func.count().label("n"))
              .join(U, U.id == M.user_id)
              .filter(M.scope.like(kommentare.PRAEFIX + "%"), M.hidden.isnot(True), U.hidden.isnot(True)))
    komm_sq = _ab(komm_q, _cutoff(period), M.created_at).group_by(M.scope).subquery()
    q = _ohne_gesperrte(db, _community(db.query(*BRIEF_COLS, komm_sq.c.n), user.id), user).join(
        komm_sq, komm_sq.c.sid == S.id)   # 06.12.2026: Sessions gesperrter Konten nicht zeigen
    lim = min(max(limit, 1), 20)
    rows = q.order_by(komm_sq.c.n.desc(), S.started_at.desc()).limit(lim * 3).all()
    besitzer = {r[S_USER_ID_IDX] for r in rows}
    aus = {u.id for u in db.query(U).filter(U.id.in_(besitzer)).all() if kommentare.aus(u)} if besitzer else set()
    rows = [r for r in rows if r[S_USER_ID_IDX] not in aus][:lim]
    # comment_count setzt _attach_social (kommentare.anzahl), dieselbe Zahl wie auf allen Karten.
    return _attach_social(db, user, [_brief(*r[:len(BRIEF_COLS)], verbergende=_verbergende_nutzer(db)) for r in rows])


# ------------------------------------------------------------ Likes / Votes ----
def _zeit_zeile(db: Session, e: dict, viewer_id, uid_key: str = "user_id") -> dict:
    """Eine Ergebniszeile (Rekord, Foto, Bestenliste) fuer „Uhrzeit verbergen" anpassen (app/zeitverbergen.py)."""
    if e and e.get(uid_key) in zeitverbergen.nutzer_ids(db) and e.get(uid_key) != viewer_id:
        zeitverbergen.eintrag_anwenden(e)
    return e


def _feed_ordnung(db: Session):
    """Sortierschluessel der Feeds: bei „Uhrzeit verbergen" der Tag statt der Uhrzeit (app/zeitverbergen.py)."""
    return zeitverbergen.sortier_start(S.started_at, S.user_id, zeitverbergen.nutzer_ids(db))


def _attach_social(db: Session, user: models.User, briefs: list[dict]) -> list[dict]:
    """Briefs in einem Rutsch mit Likes/Foto-Infos anreichern (kein N+1)."""
    # „Uhrzeit verbergen": hier, weil JEDE Brief-Liste (Feed, Spot, Freunde, Team, Top-Listen) hier durchlaeuft.
    zeitverbergen.liste_anwenden(db, briefs, getattr(user, "id", None))
    ids = [b["session_id"] for b in briefs]
    if not ids:
        return briefs
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend …"): Likes gesperrter Konten zaehlen nicht (app/blocks.py).
    likes, mine = blocks.session_likes(db, ids, user)
    pc: dict[int, int] = {}
    thumb: dict[int, str] = {}
    for sid, url in (
        db.query(models.SessionPhoto.session_id, models.SessionPhoto.url)
        .filter(models.SessionPhoto.session_id.in_(ids), models.SessionPhoto.blocked.isnot(True),
                sichtbar(models.SessionPhoto))
        .order_by(models.SessionPhoto.id).all()
    ):
        pc[sid] = pc.get(sid, 0) + 1
        thumb.setdefault(sid, _thumb(url))
    # Explizit gewählte Foils im Batch auflösen.
    fids = {b.get("foil_id") for b in briefs if b.get("foil_id")}
    fmap = {}
    if fids:
        # Streckung mitliefern: die Badges zeigen sie, wo wir belastbare Masse haben (Jan, 25.08.
        # auf Nutzerwunsch — die AR sagt mehr ueber den Charakter des Fluegels als der Name).
        fmap = {f.id: {"id": f.id, "brand": f.brand, "model": f.model, "size": f.size,
                       "aspect_ratio": (round((f.span_cm ** 2) / f.area_cm2, 2)
                                        if f.area_cm2 and f.span_cm else None)}
                for f in db.query(models.Foil).filter(models.Foil.id.in_(fids)).all()}
    # Restliches Setup (Stab/Mast/Board) im Batch — nur was an der Session steht, kein Erben vom
    # Standard des Besitzers mehr (16.10.2026, s. sessions._resolve_setup). Kein N+1.
    def _eff(b: dict, key: str):
        return b.get(key)

    sids2 = {_eff(b, "stab_id") for b in briefs}
    bids2 = {_eff(b, "board_id") for b in briefs}
    smap = {x.id: x for x in db.query(models.Stab).filter(
        models.Stab.id.in_([int(i) for i in sids2 if i])).all()} if any(sids2) else {}
    bmap = {x.id: x for x in db.query(models.Board).filter(
        models.Board.id.in_([int(i) for i in bids2 if i])).all()} if any(bids2) else {}
    for b in briefs:
        setup: dict = {}
        sid2 = _eff(b, "stab_id")
        st = smap.get(int(sid2)) if sid2 else None
        if st is not None:
            setup["stab"] = {"id": st.id, "brand": st.brand, "model": st.model, "size": st.size}
        mast = _eff(b, "mast_len_cm")
        if mast:
            setup["mast_len_cm"] = int(mast)
        bid2 = _eff(b, "board_id")
        bo = bmap.get(int(bid2)) if bid2 else None
        if bo is not None:
            setup["board"] = {"id": bo.id, "name": bo.name}
        b["setup"] = setup or None

    # Uhr-/Geräte-Bezeichnung im Batch (nur erster Teil vor "/").
    dids = {b.get("device_id") for b in briefs if b.get("device_id")}
    dmap = dict((i, geraete_label(l, pl)) for i, l, pl in
                db.query(models.DeviceToken.id, models.DeviceToken.label, models.DeviceToken.platform)
                .filter(models.DeviceToken.id.in_(dids)).all()) if dids else {}
    from .. import kommentare
    kanz = kommentare.anzahl(db, ids, user)
    # Garmin-Importe: „Garmin [Geraet]" als Abzeichen (Markenvorgabe, sessions.import_geraet), in einem Abruf.
    ohne = [b["session_id"] for b in briefs if not b.get("device_id")]
    importgeraet = {i: import_geraet(u, m) for i, u, m in
                    db.query(S.id, S.session_uuid, S.device_model)
                    .filter(S.id.in_(ohne), S.session_uuid.like("garmin-%")).all()} if ohne else {}
    for b in briefs:
        sid = b["session_id"]
        b["like_count"] = int(likes.get(sid, 0))
        b["comment_count"] = kanz.get(sid, 0)
        b["liked"] = sid in mine
        b["photo_count"] = pc.get(sid, 0)
        b["thumb_url"] = thumb.get(sid)
        b["foil"] = fmap.get(b.get("foil_id"))
        lbl = dmap.get(b.get("device_id"))
        b["device_label"] = lbl.split("/")[0].strip() if lbl else importgeraet.get(sid)
    return briefs


def _like_state(db: Session, sid: int, user: models.User) -> dict:
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend …"): ohne Likes gesperrter Konten (app/blocks.py).
    counts, mine = blocks.session_likes(db, [sid], user)
    return {"like_count": int(counts.get(sid, 0)), "liked": sid in mine}


def _vote_counts(db: Session, sid: int, user: models.User) -> dict:
    out: dict = {}
    for kind in VOTE_KINDS:
        out[f"{kind}_count"] = int(
            db.query(func.count()).select_from(models.SessionVote).filter_by(session_id=sid, kind=kind).scalar() or 0)
        out[f"my_{kind}"] = db.query(models.SessionVote).filter_by(session_id=sid, kind=kind, user_id=user.id).first() is not None
    # „wirkt unecht" ist seit 27.11.2026 kein eigener Knopf mehr (Jan: „not pumpfoil" und „melden" reichen). Aeltere Apps
    # schicken es weiter; die Stimme landet still im Admin (Liste „fake"), die Zahl zeigt NIEMAND mehr oeffentlich an —
    # ein ungeprueftes „unecht 2" an einer fremden Session wirkte wie ein Pranger.
    # „Melden" ist seit 24.12.2026 dasselbe wie „sieht nicht nach Pumpfoil aus" (toggle_vote): die eigene Meldung steht dann
    # in session_flags. Aeltere Apps zeigen daran weiter „gemeldet"; die Zahl der Altmeldungen sehen nur noch Admins.
    out["my_inappropriate"] = out["my_inappropriate"] or (
        db.query(models.SessionFlag.id).filter_by(session_id=sid, user_id=user.id).first() is not None)
    if not getattr(user, "is_admin", False):
        out["fake_count"] = 0
        out["inappropriate_count"] = 0
    return out


@router.post("/sessions/{session_id}/like")
def toggle_like(session_id: int, user: models.User = Depends(require_social), db: Session = Depends(get_db)) -> dict:
    from .sessions import _readable
    sess = _readable(db, session_id, user)   # gemeldet/gesperrt/versteckt: wie das Lesen (R2-G6)
    row = db.query(models.SessionLike).filter_by(user_id=user.id, session_id=session_id).first()
    if row:
        db.delete(row)
    else:
        db.add(models.SessionLike(user_id=user.id, session_id=session_id))
    db.commit()
    # Owner bei NEUEM Like (nicht eigenem) benachrichtigen – falls aktiviert.
    if row is None and sess is not None and sess.user_id != user.id:
        from ..push import send_push, wants
        if wants(db, sess.user_id, "like"):
            send_push(db, sess.user_id, "Pumpfoil",
                      f"{user.display_name or 'Jemand'} gefällt deine Session ❤️",
                      f"/sessions/{session_id}")
    return _like_state(db, session_id, user)


@router.get("/sessions/{session_id}/likes")
def wer_hat_geliked(session_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Wer hat meine Session geliked (Vorschlag eines Team-Kapitaens, 02.11.2026). NUR fuer den Inhaber — fuer alle
    anderen bleibt es bei der Zahl. Gesperrte und versteckte Konten fehlen, ebenso wer und wen der Inhaber blockiert
    hat. Neueste zuerst."""
    sess = db.get(models.Session, session_id)
    if sess is None or sess.deleted or sess.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    from .. import freunde as _freunde
    L = models.SessionLike
    zeilen = (db.query(U.id, NAME, U.avatar_url, L.created_at).select_from(L).join(U, L.user_id == U.id)
              .filter(L.session_id == session_id, U.blocked.isnot(True), U.hidden.isnot(True))
              .order_by(L.created_at.desc()).all())
    return [{"user_id": uid, "name": name, "avatar_url": av, "am": am.isoformat() if am else None}
            for uid, name, av, am in zeilen if uid == user.id or not _freunde.gesperrt(db, user.id, uid)]


def _admin_hat_verborgen(db: Session, session_id: int) -> bool:
    """Hat zuletzt ein ADMIN die Session verborgen (session_hide nach dem letzten session_ok)?"""
    letzte = (db.query(models.AdminAudit.action)
              .filter(models.AdminAudit.target_type == "session",
                      models.AdminAudit.target_id == session_id,
                      models.AdminAudit.action.in_(("session_hide", "session_ok")))
              .order_by(models.AdminAudit.id.desc()).first())
    return bool(letzte and letzte[0] == "session_hide")


@router.post("/sessions/{session_id}/vote")
def toggle_vote(
    session_id: int, kind: str = Query(...),
    user: models.User = Depends(require_social), db: Session = Depends(get_db),
) -> dict:
    if kind not in VOTE_KINDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind must be fake|inappropriate")
    # Bewusst OHNE `_readable` (R2-G6 geprueft): weitere Meldungen an einer schon gemeldeten Session muessen moeglich
    # bleiben (Moderation zaehlt sie), die eigene Ruecknahme ebenso; eine Stimme verraet nichts ueber die Session.
    sess = db.get(models.Session, session_id)
    row = db.query(models.SessionVote).filter_by(user_id=user.id, session_id=session_id, kind=kind).first()
    if sess is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if kind == "inappropriate" and row is None:
        # Jan 24.12.2026: „dann entfernen wir die reporting-funktion ganz, bzw. leiten einfach den button um so dass er genau
        # nur dasselbe macht wie ‚doesn't look like pumpfoil‘ … wenn es wirklich mal was reportbares gibt werden die mich
        # schon anchatten". Kein `flagged`, keine Admin-Aufgabe mehr. Die installierten Apps rufen weiter diese Route auf,
        # darum hier und nicht nur im Web. Ein zweites Tippen aendert nichts (nicht zuruecknehmbar, wie der andere Knopf).
        # Melden von Chat, Kommentaren, Fotos/Videos und Spot-Beschreibungen ist davon unberuehrt.
        from .sessions import FlagIn, flag_not_pumpfoil
        flag_not_pumpfoil(session_id, FlagIn(), user=user, db=db)
        return _vote_counts(db, session_id, user)
    if row:
        db.delete(row)
    else:
        db.add(models.SessionVote(user_id=user.id, session_id=session_id, kind=kind))
    # Ab hier nur noch „fake" (beeinflusst die Sichtbarkeit nicht) und die Ruecknahme von „unangemessen" aus der Zeit
    # vor dem 24.12.2026.
    # RUECKNAHME hebt das Ausblenden wieder auf — aber nur, wenn es allein an Meldungen hing:
    # keine andere "unangemessen"-Meldung mehr da und kein Admin hat die Session verborgen.
    # Bis 01.10.2026 blieb sie hier IMMER verborgen (Session A: eine Meldung, vermutlich ein (Fall 2026-10-01-c)
    # Fehlgriff, zurueckgenommen und durch „fake" ersetzt — die Session war zwei Tage still aus
    # Feed, Rekorden und Spot-Listen verschwunden, ohne dass irgendwo stand, warum).
    if kind == "inappropriate" and sess.flagged:
        db.flush()
        noch_gemeldet = (db.query(models.SessionVote.id)
                         .filter_by(session_id=session_id, kind="inappropriate").first())
        if noch_gemeldet is None and not _admin_hat_verborgen(db, session_id):
            sess.flagged = False
    db.commit()
    return _vote_counts(db, session_id, user)


@router.get("/sessions/{session_id}/social")
def session_social(session_id: int, request: Request, user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from .sessions import _readable
    _readable(db, session_id, user)   # R2-G6
    photos = (
        db.query(models.SessionPhoto.id, models.SessionPhoto.url)
        .filter_by(session_id=session_id, blocked=False).filter(sichtbar(models.SessionPhoto)).order_by(models.SessionPhoto.id).all()
    )
    videos = (
        db.query(models.SessionVideo.id, models.SessionVideo.youtube_url)
        .filter_by(session_id=session_id, blocked=False).filter(sichtbar(models.SessionVideo)).order_by(models.SessionVideo.id).all()
    )
    return {
        **_like_state(db, session_id, user),
        **_vote_counts(db, session_id, user),
        "photos": [{"id": pid, "url": url, "thumb_url": _thumb(url)} for pid, url in photos],
        # IG/TikTok nur an anzeige-fähige Clients (Web/App>=Min) — sonst nur YouTube.
        "videos": filter_videos([{"id": vid, "youtube_url": vurl} for vid, vurl in videos], request),
        # Hinweis „1 gesperrtes Medium" statt stillem Verschwinden (Jan, 12.11.2026; api/medienmeldung.py)
        "blocked_media": int(
            (db.query(func.count(models.SessionPhoto.id)).filter_by(session_id=session_id, blocked=True).scalar() or 0)
            + (db.query(func.count(models.SessionVideo.id)).filter_by(session_id=session_id, blocked=True).scalar() or 0)),
    }


# --- Lage-Zahlen aus Aufnahmen MIT DEM HANDY AM BRETT ------------------------------------------
#
# Jan, 24.09.2026 („was wir jetzt direkt angehen koennten"): unten auf der Startseite Zahlen, die
# es nur mit dem Handy am Brett gibt — wie weit das Brett im Lauf genickt und gerollt hat,
# aufgeteilt nach Lauflaenge.
#
# WARUM NUR `placement = "board"`: in der Tasche oder am Arm misst das Handy den FAHRER, nicht das
# Brett (s. Kopf von analysis/lage.py — genau der „arm-confound", an dem die Wrist-Auswertung
# 2026-06 gescheitert ist). `placement = "phone"` zaehlt hier also NICHT mit.
#
# AUF ABRUF GERECHNET, NICHTS GESPEICHERT — wie die Lage-Ansicht selbst. Gemessen am 24.09. ueber
# den gesamten Bestand: 1,7 s fuer 6 Aufnahmen mit 11 Laeufen, das meiste davon Rechnen, nicht
# Laden. Ein Cache je Nutzer deckelt die Wiederholung.
#
# OHNE GIEREN. Es stand hier zuerst mit drin und ist am selben Tag wieder rausgeflogen (Jan:
# „das ist ja einfach die route die man frei waehlt"). Was bleibt, sind Groessen, die etwas ueber
# das Fahren sagen: wie stark das Brett nickt und rollt, und wie hoch der Hub dabei ist.
#
# MEDIAN, NICHT MITTELWERT. Ein Sturz, bei dem das Brett durch die Gegend fliegt, verschiebt einen
# Mittelwert und einen Median nicht — dieselbe Begruendung, aus der `lage.py` seinen Nullpunkt als
# Median nimmt. Bei den kleinen Stueckzahlen hier ist das kein Detail.
#
# DIE ANZAHL STEHT IMMER DABEI. Bei zwei Laeufen ist ein Median keine Aussage, und das soll man
# sehen statt es zu ahnen.
_LAGE_TTL = 600.0
_LAGE_MAX = 32
_lage_lock = threading.Lock()
_lage_cache: dict[int, tuple[float, dict]] = {}

# Lauflaengen-Klassen wie von Jan vorgegeben. Die oberen beiden sind Stand 24.09. LEER — der
# laengste Brett-Lauf im Bestand dauert 50 s. Sie stehen trotzdem hier, weil sich das mit der
# naechsten laengeren Aufnahme aendert; die Antwort liefert nur die Klassen mit Laeufen.
_LAGE_KLASSEN: list[tuple[str, float, float]] = [
    ("bis30s", 0.0, 30.0),
    ("30bis60s", 30.0, 60.0),
    ("1bis5min", 60.0, 300.0),
    ("ueber5min", 300.0, float("inf")),
]


def _median(werte: list[float]) -> float | None:
    if not werte:
        return None
    s = sorted(werte)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


@router.get("/board-attitude")
def board_attitude(user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)) -> dict:
    """PERSOENLICH: Nick-, Roll- und Gierzahlen je Lauflaenge, nur aus Aufnahmen mit dem Handy
    AM BRETT (`placement = "board"`).

    Leere Antwort (`klassen: []`), wenn es keine gibt — die Startseite blendet den Abschnitt dann
    aus, statt eine Ueberschrift ohne Inhalt zu zeigen.
    """
    jetzt = time.monotonic()
    with _lage_lock:
        treffer = _lage_cache.get(user.id)
        if treffer and jetzt - treffer[0] < _LAGE_TTL:
            return treffer[1]

    sessions = (db.query(models.Session)
                .filter(models.Session.user_id == user.id,
                        models.Session.placement == "board",
                        models.Session.deleted.is_(False))
                .order_by(models.Session.id).all())

    # EIN Eintrag je Lauf, erst danach zusammengefasst — Jan, 24.09.2026: „die aufschluesselung
    # auch einmal gesamt und einmal je foil bitte". Zweimal dieselbe Rechnung ueber verschiedene
    # Teilmengen, statt zwei Wege, die auseinanderlaufen koennen.
    laeufe: list[dict] = []
    sessions_gezaehlt = 0
    ohne_kreisel = 0
    foil_namen: dict[int, str] = {}

    # Die teure Rechnung je Session steht gespeichert (analysis/lage_cache.py, 06.10.2026: vorher
    # 11 s fuer 12 Sessions bei JEDEM Aufruf). Hier wird nur noch zusammengefasst.
    from ..analysis.lage_cache import laeufe_der_session
    from ..analysis import lage as _lage
    for s in sessions:
        je = laeufe_der_session(db, s)
        if je.get("ohne_kreisel"):
            ohne_kreisel += 1
        if not je.get("gezaehlt"):
            continue
        sessions_gezaehlt += 1

        # Das Foil der AUFNAHME. Ein Foil je Lauf gibt es noch nicht (es steht als Idee auf
        # /changelog) — bis dahin gilt fuer alle Laeufe einer Aufnahme dasselbe.
        foil_id = int(s.foil_id) if s.foil_id else None
        if foil_id and foil_id not in foil_namen:
            f = db.query(models.Foil).get(foil_id)
            if f is not None:
                foil_namen[foil_id] = " ".join(x for x in (f.brand, f.model, f.size) if x)

        for k in je.get("laeufe", []):
            # Gieren steht bewusst nicht in der Zusammenfassung (Jan, 24.09.2026: das ist die
            # frei gewaehlte Route, keine Technikzahl). Takt und Hub nur, wenn die Rechnung sie
            # selbst fuer belastbar haelt (`hub_sicher`, s. lage.py und lage_cache.py) — Anlass
            # #9484: zwei Laeufe mit unerkanntem Takt zogen den Median einer Klasse nach unten.
            eimer = next((name for name, u, o in _LAGE_KLASSEN if u <= k["dauer_s"] < o), None)
            if eimer is None:
                continue
            laeufe.append({"klasse": eimer, "foil_id": foil_id, "pitch": k.get("pitch"),
                           "roll": k.get("roll"), "takt": k.get("takt"), "hub": k.get("hub"),
                           "technik": k.get("technik")})

    def _zusammenfassen(menge: list[dict]) -> list[dict]:
        """Die Lauflaengen-Klassen ueber EINE Teilmenge — einmal ueber alles, einmal je Foil."""
        aus = []
        for name, _u, _o in _LAGE_KLASSEN:
            teil = [x for x in menge if x["klasse"] == name]
            pitch = [float(x["pitch"]) for x in teil if x["pitch"] is not None]
            if not pitch:
                continue
            roll = [float(x["roll"]) for x in teil if x["roll"] is not None]
            takt = [float(x["takt"]) for x in teil if x["takt"] is not None]
            hub = [float(x["hub"]) for x in teil if x["hub"] is not None]
            aus.append({
                "klasse": name,
                "laeufe": len(teil),
                "pitch_deg": round(_median(pitch), 1),
                "roll_deg": round(_median(roll), 1) if roll else None,
                "takt_hz": round(_median(takt), 2) if takt else None,
                "takt_laeufe": len(takt),
                "hub_cm": round(_median(hub), 1) if hub else None,
                "hub_laeufe": len(hub),
            })
        return aus

    # Je Foil dieselbe Aufschluesselung. Laeufe ohne Foil bleiben in `gesamt`, bekommen aber
    # keine eigene Gruppe — „unbekannt" waere eine Sammelkategorie aus verschiedenen Foils und
    # damit die eine Zahl, die niemandem etwas sagt.
    je_foil = []
    for fid in {x["foil_id"] for x in laeufe if x["foil_id"]}:
        menge = [x for x in laeufe if x["foil_id"] == fid]
        klassen_f = _zusammenfassen(menge)
        if klassen_f:
            je_foil.append({"foil_id": fid, "foil": foil_namen.get(fid) or f"Foil {fid}",
                            "laeufe": len(menge), "klassen": klassen_f})
    je_foil.sort(key=lambda x: (-x["laeufe"], x["foil"]))

    def _teil(menge: list[dict], teil: str) -> list[dict]:
        """Nur Laeufe eines Teils: "mitte" (ab TECHNIK_MIN_S, Mittelteil) oder "ganz" (kuerzer). Alte Eintraege
        ohne `teil` sind lange Laeufe (vor dem 08.10. gab es Technik nur fuer die)."""
        return [x for x in menge if x.get("technik") and (x["technik"].get("teil") or "mitte") == teil]

    def _ganz(menge: list[dict]) -> list[dict]:
        """Die Phase „ganzer Lauf" langer Laeufe in der Form, die `_technik` erwartet."""
        return [{"technik": x["technik"]["ganz"]} for x in menge if x["technik"].get("ganz")]

    def _technik(menge: list[dict]) -> dict | None:
        """Median der Technik-Kennzahlen (Mittelteil von Laeufen ab 30 s), beide Fassungen.
        `laeufe` = wie viele Laeufe darin stecken — kuerzere zaehlen nicht mit."""
        aus = {}
        for fassung in ("mit", "ohne"):
            werte = [x["technik"][fassung] for x in menge
                     if x.get("technik") and x["technik"].get(fassung)]
            if not werte:
                continue
            zeile = {"laeufe": len(werte)}
            for k in ("pump_nicken_deg", "pump_rollen_deg", "wackeln_deg", "kurvenlage_deg", "hub_cm", "takt_hz",
                      "gier_deg_s"):
                v = [float(w[k]) for w in werte if w.get(k) is not None]
                zeile[k] = round(_median(v), 2 if k == "takt_hz" else 1) if v else None
            aus[fassung] = zeile
        return aus or None
    def _kurve_gerade(menge: list[dict], feld: str = "kurve_gerade") -> dict | None:
        """Median je Seite (Kurve/Gerade) ueber die Laeufe; `laeufe`/`zuege` sagen, worauf er steht."""
        aus = {}
        for art in ("kurve", "gerade"):
            w = [x["technik"][feld][art] for x in menge
                 if x.get("technik") and x["technik"].get(feld) and x["technik"][feld].get(art)]
            if not w:
                continue
            zeile = {"laeufe": len(w), "zuege": int(sum(int(e["zuege"]) for e in w))}
            for k in ("takt_hz", "nicken_deg", "hub_cm", "rollen_deg", "wackeln_deg", "kurvenlage_deg", "gier_deg_s"):
                v = [float(e[k]) for e in w if e.get(k) is not None]
                zeile[k] = round(_median(v), 2 if k == "takt_hz" else 1) if v else None
            aus[art] = zeile
        return aus or None
    for f_ in je_foil:
        _f = [x for x in laeufe if x["foil_id"] == f_["foil_id"]]
        f_["technik"] = _technik(_teil(_f, "mitte"))
        f_["kurve_gerade"] = _kurve_gerade(_teil(_f, "mitte"))
        f_["kurve_gerade_ohne"] = _kurve_gerade(_teil(_f, "mitte"), "kurve_gerade_ohne")
        f_["technik_kurz"] = _technik(_teil(_f, "ganz"))
        f_["technik_ganz"] = _technik(_ganz(_teil(_f, "mitte")))
        f_["kurve_gerade_kurz"] = _kurve_gerade(_teil(_f, "ganz"))
    out = {"gesamt": _zusammenfassen(laeufe), "je_foil": je_foil,
           "technik": _technik(_teil(laeufe, "mitte")), "technik_min_s": _lage.TECHNIK_MIN_S, "technik_rand_s": _lage.TECHNIK_RAND_S,
           "kurve_gerade": _kurve_gerade(_teil(laeufe, "mitte")),
           "kurve_gerade_ohne": _kurve_gerade(_teil(laeufe, "mitte"), "kurve_gerade_ohne"),
           # Laeufe unter 30 s, ueber den ganzen Lauf (s. lage._technik_lauf) — getrennt ausgewiesen.
           "technik_kurz": _technik(_teil(laeufe, "ganz")),
           # Lange Laeufe, Phase „ganzer Lauf" (mit Anfang und Ende), s. lage._technik_lauf.
           "technik_ganz": _technik(_ganz(_teil(laeufe, "mitte"))),
           "kurve_gerade_kurz": _kurve_gerade(_teil(laeufe, "ganz")),
           "sessions": sessions_gezaehlt, "laeufe": len(laeufe),
           "ohne_kreisel": ohne_kreisel}

    with _lage_lock:
        if len(_lage_cache) >= _LAGE_MAX:
            for k2, (t0, _v) in list(_lage_cache.items()):
                if jetzt - t0 >= _LAGE_TTL:
                    _lage_cache.pop(k2, None)
            if len(_lage_cache) >= _LAGE_MAX:
                _lage_cache.clear()
        _lage_cache[user.id] = (jetzt, out)
    return out


# ----------------------------------------------------------- Performance (Tagesplatzierungen) ----
# Idee eines Fahrers (DM 16.11.2026), Jan 18.11.: „ja gerne so wie empfohlen umsetzen" (docs/TODO.md Inbox 18.11.).
# Je Kalendertag (UTC) und Kategorie die Rangliste aller Fahrer weltweit derselben Sportart; man sieht NUR die eigenen
# Plaetze. Gerechnet aus den GESPEICHERTEN Werten (Sprint-Regel „nie rueckwirkend": hier wird nichts neu ausgewertet),
# dieselben Filter wie die Community-Ranglisten (`_community`, GPS-only mit Laeufen zaehlt mit), je Fahrer der beste Wert
# des Tages. Ein Platz zaehlt erst ab PERF_MIN_FELD Fahrern in der Kategorie an dem Tag.
PERF_MIN_FELD = 5
PERF_AB = datetime(2026, 8, 1, tzinfo=timezone.utc)
# Foil Scoot nur zusammen mit Pumpfoil (Jan 18.11.2026: „wir haben zu wenige foilscooter als dass das eigenstaendig sinn
# ergeben wuerde"); ein altes `foil_scoot` landet in der Mischung.
PERF_SPORTARTEN = ("pumpfoil", "pumpfoil+foil_scoot")
_PERF_CACHE: dict = {}
_PERF_TTL_S = 600


def _perf_kategorien() -> dict:
    # Kategorien nach dem Vorschlag eines Fahrers (Chat 19.11.2026, Jan 20.11.: „bau es so wie er es vorschlaegt, der ist da
    # der experte"): zwei fuer Tempo (100 m, Minute), zwei fuer Ausdauer (laengster Lauf, Zeit auf dem Foil am ganzen Tag).
    # `run_time` (laengste Laufzeit) bleibt in der Antwort fuer Apps, die schon im Feld sind — neue Fassungen zeigen ihn
    # nicht mehr (er war dem laengsten Lauf zu aehnlich).
    return {
        "sprint_100m": _sprint_plausibel("sprint_100m"),
        "sprint_60s": _sprint_plausibel("sprint_60s"),
        "run_distance": REC_COL["distance"][0],
        "foil_time_day": AR.foiling_time_s,
        "run_time": REC_COL["duration"][0],
    }


# Tagessumme statt Bestwert des Tages (alle Sessions eines Tages zusammen)
_PERF_SUMME = {"foil_time_day"}


def _lauf_dauer_dazu(db: Session, zeilen: list[dict]) -> None:
    """`dauer_s` zum laengsten Lauf (Jan 02.01.2027: „beide werte anzeigen"): Dauer DESSELBEN Laufs, nicht der laengsten
    Laufzeit der Session (`best_duration_s` gehoert bei jeder elften zu einem anderen Lauf). Bei den Sprints rechnet die
    Anzeige den zweiten Wert selbst (100 m / Tempo bzw. Tempo x 60 s). Ohne Auswertung des Laufs fehlt das Feld."""
    sids = {z["session_id"] for z in zeilen if z.get("session_id")}
    if not sids:
        return
    dauer = func.jsonb_extract_path_text(cast(func.nullif(AR.segments_json, ""), JSONB), cast(AR.best_distance_idx, String), "duration_s")
    je = {sid: float(v) for sid, v in db.query(AR.session_id, dauer)
          .filter(AR.session_id.in_(list(sids)), AR.best_distance_idx >= 0).all() if v}
    for z in zeilen:
        if z.get("session_id") in je:
            z["dauer_s"] = round(je[z["session_id"]], 1)


def _perf_tageswerte(db: Session, sport: str, kat: str, col) -> dict:
    """{tag: {user_id: bester Wert}} fuer alle community-sichtbaren Sessions ab PERF_AB (10 min gecacht, fuer alle gleich)."""
    schluessel = (sport, kat)
    sperren = perf_sperre.alle(db)
    hit = _PERF_CACHE.get(schluessel)
    if hit and time.time() - hit[0] < _PERF_TTL_S and hit[2] == sperren:
        return hit[1]
    tag = func.date(func.timezone("UTC", S.started_at))
    agg = func.sum(col) if kat in _PERF_SUMME else func.max(col)
    # Garmin Connect zaehlt hier wie in den lokalen Bestenlisten (18.12.2026, Jan: „der garmin connect filter darf jetzt schon
    # ganz raus"). Vom 09.12. bis 18.12. nahm das Board Garmin-Connect-Sessions heraus und nur die eigene Aufnahme derselben
    # Fahrt (garmin_teilbar.netzweit_ersetzen), weil es netzweit gedacht war; das Board laeuft jetzt nur auf diesem Server.
    # Anlass: ein Fahrer mit Garmin-Connect-Importen sah im eigenen Raster seine Plaetze, in der Saison-Rangliste fehlten
    # 11 von 17 Tagen (Schnitt 23,2 statt 47,5). Die Regel fuer Daten, die den Server verlassen, bleibt in app/federation.
    q = (_community(db.query(tag.label("tag"), S.user_id, agg), None, False, sport)
         .filter(S.started_at >= PERF_AB, perf_frist.bedingung())
         .group_by(tag, S.user_id))
    aus: dict = {}
    for d, uid, v in q.all():
        if v is not None and float(v) > 0 and not perf_sperre.gesperrt(sperren, uid, d.isoformat()):
            aus.setdefault(d.isoformat(), {})[uid] = float(v)
    try:   # Federation: Partner-Fahrer zaehlen im Feld mit (Stufe-1-Kennzahlen), Schluessel "fed:<p>:<id>"
        from ..federation.bestenlisten import performance_dazu
        performance_dazu(db, sport, kat, aus)
    except Exception:
        log.exception("performance federation")
    _PERF_CACHE[schluessel] = (time.time(), aus, sperren)
    return aus


# Saison mit Punkten (Vorschlag eines Fahrers im Chat 18./19.11.2026, Jan 18.11. entschieden, 20.11. „schon richtig bauen"):
# je Tag und Kategorie Platz 1-10 -> 25/20/16/13/11/9/7/5/3/2 (wie die Formel 1, nur gewertete Tage mit >= PERF_MIN_FELD
# Fahrern, Gleichstand = gleiche Punkte), dazu 1 Punkt je Tag auf dem Wasser (mind. ein erkannter Lauf, auch an kleinen Tagen).
# Hoechstens 4 x 25 + 1 = 101 Punkte am Tag. Alle starten am 1.1.2027 bei null; taeglich aus den GESPEICHERTEN Werten — was
# aussortiert, korrigiert oder geloescht wird, faellt raus, nichts wird rueckwirkend neu ausgewertet.
SAISON_JAHR = perf_sperre.ERSTE_SAISON
SAISON_PUNKTE = (25, 20, 16, 13, 11, 9, 7, 5, 3, 2)
SAISON_KATS = ("sprint_100m", "sprint_60s", "run_distance", "foil_time_day")
# Punkte je Tag als zweite Sicht (Vorschlag eines Fahrers 04.12.2026, Jan 05.12.: „einmal totals und einmal avg/day
# umschaltbar"): wer selten, aber stark faehrt, rueckt nach vorn. Erst ab so vielen Tagen in der Wertung — sonst steht ein
# einziger guter Tag (Probelauf: 77 Punkte aus 1 Tag) vor allen. Die Saisonregel selbst bleibt die Gesamtpunktzahl.
SAISON_MIN_TAGE = 10
_SAISON_CACHE: dict = {}


def _saison_tabelle(db: Session, sport: str, ab: str, bis: str) -> dict:
    """{user_id: {"punkte", "platzpunkte", "tage", "kats"}} fuer alle Fahrer im Zeitraum [ab, bis] (ISO-Tage, 10 min
    gecacht). `kats` = Platzpunkte je Kategorie (Punkteverteilung in der Rangliste, Wunsch eines Fahrers 04.12.2026)."""
    k = (sport, ab, bis)
    sperren = perf_sperre.alle(db)
    hit = _SAISON_CACHE.get(k)
    if hit and time.time() - hit[0] < _PERF_TTL_S and hit[2] == sperren:
        return hit[1]
    aus: dict = {}
    kats = _perf_kategorien()
    for kat in SAISON_KATS:
        for tag_, werte in _perf_tageswerte(db, sport, kat, kats[kat]).items():
            if not (ab <= tag_ <= bis) or len(werte) < PERF_MIN_FELD:
                continue
            for uid, v in werte.items():
                platz = 1 + sum(1 for x in werte.values() if x > v)
                if platz <= len(SAISON_PUNKTE):
                    e = aus.setdefault(uid, {"punkte": 0, "platzpunkte": 0, "tage": 0, "kats": {}})
                    e["punkte"] += SAISON_PUNKTE[platz - 1]
                    e["platzpunkte"] += SAISON_PUNKTE[platz - 1]
                    e["kats"][kat] = e["kats"].get(kat, 0) + SAISON_PUNKTE[platz - 1]
    tag = func.date(func.timezone("UTC", S.started_at))
    for uid, d in (_community(db.query(S.user_id, tag), None, False, sport)
                   .filter(AR.num_runs > 0, perf_frist.bedingung(), S.started_at >= datetime.fromisoformat(ab).replace(tzinfo=timezone.utc),
                           S.started_at < datetime.fromisoformat(bis).replace(tzinfo=timezone.utc) + timedelta(days=1))
                   .distinct().all()):
        if perf_sperre.gesperrt(sperren, uid, d.isoformat()):
            continue
        e = aus.setdefault(uid, {"punkte": 0, "platzpunkte": 0, "tage": 0, "kats": {}})
        e["punkte"] += 1                       # Mitmach-Punkt: einmal je Tag auf dem Wasser
        e["tage"] += 1
    try:   # Federation: Mitmach-Tage der Partner-Fahrer
        from ..federation.bestenlisten import performance_tage
        for uid, tage in performance_tage(db, sport, ab, bis).items():
            e = aus.setdefault(uid, {"punkte": 0, "platzpunkte": 0, "tage": 0, "kats": {}})
            e["punkte"] += tage
            e["tage"] += tage
    except Exception:
        log.exception("saison federation")
    _SAISON_CACHE[k] = (time.time(), aus, sperren)
    return aus


def _saison(db: Session, sport: str, uid: int, jahr: int = SAISON_JAHR, probe: bool = True) -> dict:
    """`probe=False`: vor dem Saisonstart KEINE Probelauf-Rangliste (ausdruecklich gewaehlte kommende Saison, 18.12.2026).
    Jahre vor SAISON_JAHR (2026) sind der Probelauf selbst: Rangliste ueber die Daten seit PERF_AB bis Jahresende."""
    ab, bis = f"{jahr}-01-01", f"{jahr}-12-31"
    heute = datetime.now(timezone.utc).date().isoformat()
    out = {"jahr": jahr, "ab": ab, "bis": bis, "gestartet": heute >= ab, "punkte": 0, "platzpunkte": 0, "tage": 0,
           "rang": None, "fahrer": 0, "schnitt": None, "schnitt_rang": None, "schnitt_fahrer": 0,
           "regel": {"platz": list(SAISON_PUNKTE), "mitmachen": 1, "min_feld": PERF_MIN_FELD,
                     "kategorien": list(SAISON_KATS), "max_tag": 4 * SAISON_PUNKTE[0] + 1, "min_tage": SAISON_MIN_TAGE,
                     "frist_tage": perf_frist.FRIST_TAGE, "kulanz_bis": perf_frist.KULANZ_BIS.date().isoformat()}}
    if jahr < SAISON_JAHR:
        # „Season 2026" in der Auswahl (18.12.2026) = der Probelauf: seit Beginn der Performance-Daten bis Jahresende
        out["gestartet"] = False
        p_ab = PERF_AB.date().isoformat()
        out["rangliste"] = _saison_rangliste(db, _saison_tabelle(db, sport, p_ab, min(heute, bis)), uid)
        out["rangliste"]["probe_ab"] = p_ab
        return out
    if not out["gestartet"]:
        # Probelauf vor dem ersten Saisonstart (04.12.2026): dieselbe Rangliste ueber die Tage seit Beginn der
        # Performance-Daten — wie die Tagespunkte „nur zur Orientierung", zaehlt nicht.
        if jahr == SAISON_JAHR and probe:
            p_ab = PERF_AB.date().isoformat()
            out["rangliste"] = _saison_rangliste(db, _saison_tabelle(db, sport, p_ab, heute), uid)
            out["rangliste"]["probe_ab"] = p_ab
        return out
    tab = _saison_tabelle(db, sport, ab, bis)
    mein = tab.get(uid) or {"punkte": 0, "platzpunkte": 0, "tage": 0}
    out.update(mein)
    out["fahrer"] = sum(1 for e in tab.values() if e["punkte"] > 0)
    if mein["punkte"] > 0:
        out["rang"] = 1 + sum(1 for e in tab.values() if e["punkte"] > mein["punkte"])
    if mein["tage"]:
        out["schnitt"] = _schnitt(mein)
    gewertet = [e for e in tab.values() if e["punkte"] > 0 and e["tage"] >= SAISON_MIN_TAGE]
    out["schnitt_fahrer"] = len(gewertet)
    if mein["tage"] >= SAISON_MIN_TAGE and mein["punkte"] > 0:
        out["schnitt_rang"] = 1 + sum(1 for e in gewertet if _schnitt(e) > _schnitt(mein))
    out["rangliste"] = _saison_rangliste(db, tab, uid)
    return out


def _schnitt(e: dict) -> float:
    return round(e["punkte"] / e["tage"], 1) if e.get("tage") else 0.0


def _saison_rangliste(db: Session, tab: dict, uid: int) -> dict:
    """Saison-Rangliste (entschieden 18.11.2026, Wunsch eines Fahrers im Chat 04.12.2026): die ersten 10 nach Punkten,
    darunter die eigene Zeile und die der Freunde (Idee Jan 04.12.2026) mit echtem Rang — wie die Bestenlisten.
    Gleichstand: gleicher Rang; Reihenfolge dann mehr Platzpunkte, dann Name."""
    aktiv = {u: e for u, e in tab.items() if e["punkte"] > 0}
    if not aktiv:
        return {"top": [], "ich": None, "freunde": [], "schnitt": {"top": [], "ich": None, "freunde": [], "min_tage": SAISON_MIN_TAGE}}
    ints = [u for u in aktiv if isinstance(u, int)]       # nur Konten dieses Servers haben eine Zeile in users
    info = {i: (n, av) for i, n, av in db.query(U.id, NAME, U.avatar_url).filter(U.id.in_(ints or [-1]))}
    laender = _laender(db, set(ints))
    fids = freund_ids(db, uid) - {uid}
    extra: dict = {}
    try:  # Federation: Partner-Fahrer der Tabelle („fed:<partner>:<kennung>") mit Namen/Heimat
        from ..federation.bestenlisten import saison_partner
        extra = saison_partner(db, [u for u in aktiv if isinstance(u, str)])
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Federation: Partner der Saison-Rangliste nicht benannt")
    for k, x in extra.items():
        info[k] = (x["name"], x.get("avatar_url"))
        laender[k] = x.get("land")

    gewertet = {u: e for u, e in aktiv.items() if e["tage"] >= SAISON_MIN_TAGE}

    def zeile(u, nach_schnitt: bool = False) -> dict:
        e = aktiv[u]
        n, av = info.get(u, (None, None))
        if nach_schnitt:   # Rang nur fuer Gewertete; wer noch zu wenige Tage hat, steht ohne Rang da („noch X Tage")
            rang = 1 + sum(1 for x in gewertet.values() if _schnitt(x) > _schnitt(e)) if u in gewertet else None
        else:
            rang = 1 + sum(1 for x in aktiv.values() if x["punkte"] > e["punkte"])
        z = {"user_id": u if isinstance(u, int) else None, "name": n or "—", "avatar_url": av, "land": laender.get(u),
             "punkte": e["punkte"], "platzpunkte": e["platzpunkte"], "tage": e["tage"],
             "kats": dict(e.get("kats") or {}), "schnitt": _schnitt(e), "rank": rang}
        if u in extra:
            z.update(heimat=extra[u].get("heimat"), fid=extra[u].get("fid"))
        return z

    def freund(u) -> bool:
        return (u in fids) if isinstance(u, int) else (extra.get(u, {}).get("schatten") in fids)

    def liste(reihe: list, nach_schnitt: bool) -> dict:
        top_k = reihe[:10]
        top = [zeile(u, nach_schnitt) for u in top_k]
        ich = zeile(uid, nach_schnitt) if (uid in info and uid in aktiv and uid not in top_k) else None
        freunde = [zeile(u, nach_schnitt) for u in reihe if u not in top_k and u != uid and freund(u)][:FREUNDE_MAX]
        return {"top": top, "ich": ich, "freunde": freunde}
    name = lambda u: (info[u][0] or "").casefold()   # noqa: E731
    alle = sorted((u for u in aktiv if u in info), key=lambda u: (-aktiv[u]["punkte"], -aktiv[u]["platzpunkte"], name(u)))
    nach_schnitt = sorted((u for u in gewertet if u in info),
                          key=lambda u: (-_schnitt(aktiv[u]), -aktiv[u]["tage"], name(u)))
    out = liste(alle, False)
    out["schnitt"] = {**liste(nach_schnitt, True), "min_tage": SAISON_MIN_TAGE}
    return out


@router.get("/performance")
def performance(
    sport: str = "pumpfoil", jahr: int | None = None,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Eigene Tagesplatzierungen je Kategorie: [{tag, wert, platz, feld, perzentil, session_id}] (neueste zuerst).

    `platz` = 1 + Zahl der Fahrer mit MEHR (Gleichstand ehrlich), `perzentil` = Anteil der anderen, die man geschlagen
    hat (0-100). Nur die eigenen Zeilen verlassen den Server, die anderen Fahrer zaehlen nur als Feld."""
    sport = sport.replace(" ", "+")   # unkodiertes „+" kommt als Leerzeichen an
    if sport == "foil_scoot":
        sport = "pumpfoil+foil_scoot"
    if sport not in PERF_SPORTARTEN:
        sport = "pumpfoil"
    tag = func.date(func.timezone("UTC", S.started_at))
    out: dict = {"sport": sport, "min_feld": PERF_MIN_FELD, "ab": PERF_AB.date().isoformat(), "kategorien": {},
                 "aktualisierung_min": _PERF_TTL_S // 60}
    sperren = perf_sperre.alle(db)
    fed_vorl_ab = None
    try:   # Federation: Tage, fuer die noch nicht jeder Partner seinen Stand gemeldet hat, sind vorlaeufig
        from ..federation.bestenlisten import performance_vorlaeufig_ab
        fed_vorl_ab = performance_vorlaeufig_ab(db)
    except Exception:
        log.exception("performance federation vorlaeufig")
    for kat, col in _perf_kategorien().items():
        alle = _perf_tageswerte(db, sport, kat, col)
        # Eigene Session je Tag mit dem besten Wert (zum Hinspringen). Ohne viewer-Ausnahme fiele ein verstecktes Konto
        # aus seinen eigenen Tagen; deshalb hier mit viewer_id.
        eigene: dict = {}
        summe: dict = {}
        for d, sid, v in (_community(db.query(tag, S.id, col), user.id, False, sport)
                          .filter(S.user_id == user.id, S.started_at >= PERF_AB, perf_frist.bedingung()).all()):
            if v is None or float(v) <= 0 or perf_sperre.gesperrt(sperren, user.id, d.isoformat()):
                continue
            k = d.isoformat()
            summe[k] = summe.get(k, 0.0) + float(v)
            if k not in eigene or float(v) > eigene[k][1]:
                eigene[k] = (sid, float(v))        # Session mit dem groessten Beitrag (zum Hinspringen)
        if kat in _PERF_SUMME:
            eigene = {k: (sid, summe[k]) for k, (sid, _v) in eigene.items()}
        zeilen = []
        heute = datetime.now(timezone.utc).date().isoformat()
        for k, (sid, v) in eigene.items():
            werte = dict(alle.get(k, {}))
            werte[user.id] = max(v, werte.get(user.id, 0.0))
            feld = len(werte)
            if feld < PERF_MIN_FELD:
                continue
            mein = werte[user.id]
            platz = 1 + sum(1 for x in werte.values() if x > mein)
            schlechter = sum(1 for x in werte.values() if x < mein)
            zeilen.append({"tag": k, "wert": round(mein, 3), "platz": platz, "feld": feld,
                           "perzentil": round(100.0 * schlechter / max(feld - 1, 1), 1), "session_id": sid})
            if k >= heute or (fed_vorl_ab is not None and k >= fed_vorl_ab):
                # Der laufende Tag (UTC) ist vorlaeufig: neue Uploads verschieben Platz und Feld noch, neu gerechnet alle
                # _PERF_TTL_S (Jan 20.11.2026: „aktuellen Tag … alle 10 Minuten … gelb hinterlegen … Preliminary").
                zeilen[-1]["vorlaeufig"] = True
        zeilen.sort(key=lambda z: z["tag"], reverse=True)
        # Einzel-Lauf-Kategorien verweisen direkt auf den Lauf (`run_idx`, wie die Bestenlisten; Jan 20.11.2026) —
        # die Tagessumme (foil_time_day) nicht, die ist kein einzelner Lauf.
        lk = {"run_distance": "distance", "run_time": "duration"}.get(kat, kat)
        if kat not in _PERF_SUMME:
            from ..teams import lauf_dazu
            lauf_dazu(db, lk, zeilen)
        if kat == "run_distance":
            _lauf_dauer_dazu(db, zeilen)
        out["kategorien"][kat] = zeilen
    # Saison = laufendes Kalenderjahr ab SAISON_JAHR; `saison_jahre` = alle schon begonnenen Saisons (Jan 21.11.2026:
    # Zeitraum-Auswahl „Seit 1.1.2027" je Saison, generisch fuer weitere Jahre)
    # `jahr` (18.12.2026, Zeitraum-Auswahl „Season 2026/2027"): die Saison-Rangliste dieses Jahres. Ohne Angabe wie bisher die
    # laufende Saison (vor dem Start der Probelauf) — aeltere Apps schicken nichts. 2026 = Probelauf seit 1.8.2026.
    standard = max(SAISON_JAHR, datetime.now(timezone.utc).year)
    gewaehlt = jahr if jahr is not None and PERF_AB.year <= jahr <= standard else None
    out["saison"] = _saison(db, sport, user.id, gewaehlt or standard, probe=gewaehlt is None)
    out["sperre"] = perf_sperre.stand(db, user.id, gewaehlt or standard)      # vom Admin aus dem Board genommen (24.12.2026)
    jahr = standard
    out["saison_jahre"] = [j for j in range(SAISON_JAHR, jahr + 1) if datetime.now(timezone.utc).date().isoformat() >= f"{j}-01-01"]
    return out


def _perf_offen(user: models.User) -> bool:
    """Federation-Tor (FED_PERFORMANCE_TOR): ohne Ja gibt es das Board nicht — also auch keine Home-Zeile und keine Punkte."""
    try:
        from ..federation import jugend, konfig
        return not (konfig.aktiv() and konfig.performance_tor_an()) or jugend.hat_ja(user)
    except ImportError:
        return True


@router.get("/performance/kurz")
def performance_kurz(sport: str = "pumpfoil", user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Eine Zeile fuer die Startseite (Jan 24.12.2026): letzter gewerteter Tag mit der besten eigenen Platzierung + Saisonstand.
    Liest nur die gemeinsamen Tageswerte (10 min gecacht), keine eigene Abfrage je Fahrer. `tag` = None: nichts zu zeigen."""
    sport = "pumpfoil+foil_scoot" if "foil_scoot" in sport else "pumpfoil"
    leer = {"sport": sport, "tag": None}
    if not _perf_offen(user):
        return leer
    spalten = _perf_kategorien()
    beste = None
    for kat in SAISON_KATS:
        for tag_, werte in _perf_tageswerte(db, sport, kat, spalten[kat]).items():
            mein = werte.get(user.id)
            if mein is None or len(werte) < PERF_MIN_FELD:
                continue
            platz = 1 + sum(1 for x in werte.values() if x > mein)
            # neuester Tag zuerst, dann der beste Platz, bei gleichem Platz das groessere Feld
            rang = (tag_, -platz, len(werte))
            if beste is None or rang > beste[0]:
                beste = (rang, {"tag": tag_, "kategorie": kat, "platz": platz, "feld": len(werte), "wert": round(mein, 3)})
    if beste is None:
        return leer
    if beste[1]["kategorie"] == "run_distance":      # zweiter Wert wie im Board: Dauer dieses Laufs
        d0 = datetime.fromisoformat(beste[1]["tag"]).replace(tzinfo=timezone.utc)
        sid = (_community(db.query(S.id), user.id, False, sport)
               .filter(S.user_id == user.id, S.started_at >= d0, S.started_at < d0 + timedelta(days=1), perf_frist.bedingung())
               .order_by(AR.best_distance_m.desc().nullslast(), S.started_at, S.id).limit(1).scalar())
        z = {"session_id": sid}
        _lauf_dauer_dazu(db, [z])
        if "dauer_s" in z:
            beste[1]["dauer_s"] = z["dauer_s"]
    jetzt = datetime.now(timezone.utc)
    jahr = max(SAISON_JAHR, jetzt.year)
    saison = {"jahr": jahr, "gestartet": jetzt.year >= jahr, "punkte": 0, "tage": 0, "rang": None, "fahrer": 0}
    if saison["gestartet"]:
        tab = _saison_tabelle(db, sport, f"{jahr}-01-01", f"{jahr}-12-31")
        mein = tab.get(user.id) or {"punkte": 0, "tage": 0}
        saison.update(punkte=mein["punkte"], tage=mein["tage"], fahrer=sum(1 for e in tab.values() if e["punkte"] > 0))
        if mein["punkte"] > 0:
            saison["rang"] = 1 + sum(1 for e in tab.values() if e["punkte"] > mein["punkte"])
    return {"sport": sport, **beste[1], "vorlaeufig": beste[1]["tag"] >= jetzt.date().isoformat(), "saison": saison}


@router.get("/performance/tag")
def performance_tag(tag: str, sport: str = "pumpfoil", user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Tageswertung (Vorschlag eines Fahrers 27.12.2026, Jan 28.12.: im Ranglisten-Tab, „filter wie im performance-board"): die vier
    Kategorien eines Kalendertags (UTC), je Kategorie Top 10, darunter die eigene Zeile und die Freunde mit echtem Platz.

    Gerechnet aus denselben Tageswerten wie das Raster und die Saison (`_perf_tageswerte`), nicht aus `leaders`: nur so passen
    Platz und Punkte in jedem Fall zusammen (Sperren, Einreichfrist, Gleichstand). Ein Tag ausserhalb der Daten wird auf den
    ersten bzw. den laufenden Tag gesetzt; die Antwort nennt den gezeigten Tag."""
    sport = "pumpfoil+foil_scoot" if "foil_scoot" in sport else "pumpfoil"
    try:
        d = date.fromisoformat(tag)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "tag: YYYY-MM-DD") from None
    ab, heute = PERF_AB.date(), datetime.now(timezone.utc).date()
    d = min(max(d, ab), heute)
    iso = d.isoformat()
    out: dict = {"sport": sport, "tag": iso, "ab": ab.isoformat(), "heute": heute.isoformat(), "vorlaeufig": d >= heute,
                 "min_feld": PERF_MIN_FELD, "kategorien": {}, "quellen": []}
    if not _perf_offen(user):
        return out
    try:   # Federation: solange nicht jeder Partner seinen Stand gemeldet hat, ist der Tag vorlaeufig (wie im Raster)
        from ..federation.bestenlisten import performance_vorlaeufig_ab
        fed_ab = performance_vorlaeufig_ab(db)
        out["vorlaeufig"] = out["vorlaeufig"] or (fed_ab is not None and iso >= fed_ab)
    except Exception:
        log.exception("performance federation vorlaeufig")
    spalten = _perf_kategorien()
    beginn = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)

    def sessions(viewer_id: int | None, uids: list[int]) -> dict:
        """{(kategorie, user_id): (session_id, bester Wert, Tagessumme)} — bei Gleichstand die fruehere Session."""
        aus: dict = {}
        zeilen = (_community(db.query(S.user_id, S.id, *[spalten[k] for k in SAISON_KATS]), viewer_id, False, sport)
                  .filter(S.user_id.in_(uids or [-1]), S.started_at >= beginn, S.started_at < beginn + timedelta(days=1),
                          perf_frist.bedingung()).order_by(S.started_at, S.id).all())
        for z in zeilen:
            for i, kat in enumerate(SAISON_KATS):
                v = float(z[2 + i] or 0)
                if v <= 0:
                    continue
                alt = aus.get((kat, z[0]))
                aus[(kat, z[0])] = (z[1], v, v) if alt is None else (*((z[1], v) if v > alt[1] else alt[:2]), alt[2] + v)
        return aus

    # Die eigenen Werte frisch dazu (wie im Raster): die gemeinsamen Tageswerte sind bis zu 10 min alt und lassen ein
    # verstecktes Konto weg — sein Besitzer sieht sich trotzdem.
    eigene = {} if perf_sperre.gesperrt(perf_sperre.alle(db), user.id, iso) else sessions(user.id, [user.id])
    fids = freund_ids(db, user.id) - {user.id}
    felder: dict[str, dict] = {}
    for kat in SAISON_KATS:
        werte = dict(_perf_tageswerte(db, sport, kat, spalten[kat]).get(iso, {}))
        if (kat, user.id) in eigene:
            _sid, bester, summe = eigene[(kat, user.id)]
            werte[user.id] = max(summe if kat in _PERF_SUMME else bester, werte.get(user.id, 0.0))
        felder[kat] = werte
    alle = {u for w in felder.values() for u in w}
    ints = [u for u in alle if isinstance(u, int)]
    info = {i: (n, av) for i, n, av in db.query(U.id, NAME, U.avatar_url).filter(U.id.in_(ints or [-1]))}
    extra: dict = {}
    try:   # Federation: Partner-Fahrer („fed:<partner>:<kennung>") mit Namen und Heimat
        from ..federation.bestenlisten import saison_partner
        extra = saison_partner(db, [u for u in alle if isinstance(u, str)])
    except Exception:
        log.exception("performance tag: Partner nicht benannt")
    for k, x in extra.items():
        info[k] = (x["name"], x.get("avatar_url"))

    def ist_freund(u) -> bool:
        return (u in fids) if isinstance(u, int) else (extra.get(u, {}).get("schatten") in fids)

    gezeigt: set = set()
    for kat, werte in felder.items():
        reihe = sorted(werte, key=lambda u: (-werte[u], ((info.get(u) or ("",))[0] or "").casefold(), str(u)))
        sortiert = sorted(werte.values(), reverse=True)
        gewertet = len(werte) >= PERF_MIN_FELD

        def zeile(u) -> dict:
            platz = 1 + sum(1 for x in sortiert if x > werte[u])
            n, av = info.get(u) or (None, None)
            z = {"user_id": u if isinstance(u, int) else None, "name": n or "—", "avatar_url": av, "wert": round(werte[u], 3),
                 "platz": platz, "punkte": SAISON_PUNKTE[platz - 1] if gewertet and platz <= len(SAISON_PUNKTE) else 0, "_u": u}
            if u in extra:
                z.update(heimat=extra[u].get("heimat"), land=extra[u].get("land"))
            return z
        # Gleichstand auf Platz 10: alle zeigen, die ihn teilen — sie bekommen auch alle die Punkte
        top = [u for u in reihe if sum(1 for x in sortiert if x > werte[u]) < 10]
        unten = [u for u in reihe[len(top):] if u != user.id and ist_freund(u)][:FREUNDE_MAX]
        ich = user.id if user.id in werte and user.id not in top else None
        gezeigt |= set(top) | set(unten) | ({ich} if ich else set())
        # Der Mitmach-Punkt (einmal je Tag) steht nur bei der Zeit auf dem Foil (Jan 28.12.2026): dort ist jeder mit einem Lauf genau
        # einmal dabei (an allen Tagen geprueft); in jeder Liste saehe er wie vier Punkte aus.
        out["kategorien"][kat] = {"feld": len(werte), "gewertet": gewertet, "mitmachen": int(kat == "foil_time_day"), "top": [zeile(u) for u in top],
                                  "ich": zeile(ich) if ich else None, "freunde": [zeile(u) for u in unten]}
    # Session, Lauf und Flagge erst fuer die gezeigten Fahrer
    uids = [u for u in gezeigt if isinstance(u, int)]
    je = {**sessions(None, uids), **eigene}
    laender = _laender(db, set(uids))
    from ..teams import lauf_dazu
    alle_zeilen: list[dict] = []
    for kat, x in out["kategorien"].items():
        zeilen = x["top"] + x["freunde"] + ([x["ich"]] if x["ich"] else [])
        for z in zeilen:
            u = z.pop("_u")
            z["session_id"] = je[(kat, u)][0] if (kat, u) in je else None
            if isinstance(u, int):
                z["land"] = laender.get(u)
        if kat not in _PERF_SUMME:
            lauf_dazu(db, {"run_distance": "distance"}.get(kat, kat), zeilen)
        if kat == "run_distance":
            _lauf_dauer_dazu(db, zeilen)
        alle_zeilen += zeilen
    mix_abzeichen(db, sport, alle_zeilen)
    out["quellen"] = quellen(db, session_ids={z["session_id"] for z in alle_zeilen if z["session_id"]})
    return out


def _punkte_je_session(db: Session, sport: str, user: models.User) -> dict[int, dict]:
    """Welche eigene Session hat wie viele Punkte gebracht (Jan 24.12.2026: Punkte an den Session-Kacheln)? Punkte gibt es je TAG:
    eine Kategorie gehoert der Session mit dem besten Wert des Tages, die Tagessumme (foil_time_day) der Session mit dem groessten
    Anteil — wie der Verweis im Board —, der Mitmach-Punkt der laengsten Session des Tages. Die Summe ueber alle Sessions ist
    damit die Punktzahl der Saison-Rangliste. {session_id: {tag, punkte, mitmachen, kategorien: [...]}}"""
    spalten = _perf_kategorien()
    tag = func.date(func.timezone("UTC", S.started_at))
    zeilen = (_community(db.query(tag, S.id, AR.num_runs, AR.foiling_time_s, *[spalten[k] for k in SAISON_KATS]), user.id, False, sport)
              .filter(S.user_id == user.id, S.started_at >= PERF_AB, perf_frist.bedingung()).all())
    sperren = perf_sperre.alle(db)
    zeilen = [z for z in zeilen if not perf_sperre.gesperrt(sperren, user.id, z[0].isoformat())]
    aus: dict[int, dict] = {}

    def fach(sid: int, d: str) -> dict:
        return aus.setdefault(sid, {"tag": d, "punkte": 0, "mitmachen": 0, "kategorien": []})
    for i, kat in enumerate(SAISON_KATS):
        alle = _perf_tageswerte(db, sport, kat, spalten[kat])
        beste: dict = {}
        summe: dict = {}
        for z in zeilen:
            v = float(z[4 + i] or 0)
            if v <= 0:
                continue
            d = z[0].isoformat()
            summe[d] = summe.get(d, 0.0) + v
            if d not in beste or v > beste[d][1]:
                beste[d] = (z[1], v)
        for d, (sid, v) in beste.items():
            werte = dict(alle.get(d, {}))
            mein = werte[user.id] = max(summe[d] if kat in _PERF_SUMME else v, werte.get(user.id, 0.0))
            if len(werte) < PERF_MIN_FELD:
                continue
            platz = 1 + sum(1 for x in werte.values() if x > mein)
            punkte = SAISON_PUNKTE[platz - 1] if platz <= len(SAISON_PUNKTE) else 0
            f = fach(sid, d)
            f["punkte"] += punkte
            f["kategorien"].append({"kategorie": kat, "wert": round(mein, 3), "platz": platz, "feld": len(werte), "punkte": punkte})
    dabei: dict = {}
    for z in zeilen:
        if (z[2] or 0) > 0:
            d, zeit = z[0].isoformat(), float(z[3] or 0)
            if d not in dabei or zeit > dabei[d][1]:
                dabei[d] = (z[1], zeit)
    for d, (sid, _z) in dabei.items():
        f = fach(sid, d)
        f["punkte"] += 1
        f["mitmachen"] = 1
    return aus


@router.get("/performance/sessions")
def performance_sessions(sport: str = "pumpfoil", user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Punkte je eigener Session fuer die Kacheln: {"punkte": {session_id: punkte}} (nur Sessions mit mindestens einem Punkt)."""
    sport = "pumpfoil+foil_scoot" if "foil_scoot" in sport else "pumpfoil"
    je = _punkte_je_session(db, sport, user) if _perf_offen(user) else {}
    return {"sport": sport, "punkte": {str(sid): f["punkte"] for sid, f in je.items() if f["punkte"] > 0}}


@router.get("/performance/session/{session_id}")
def performance_session(session_id: int, sport: str = "pumpfoil", user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    """Punkte einer eigenen Session je Kategorie (Abschnitt in den Session-Details). Fremde oder nicht gewertete: leer."""
    sport = "pumpfoil+foil_scoot" if "foil_scoot" in sport else "pumpfoil"
    f = _punkte_je_session(db, sport, user).get(session_id) if _perf_offen(user) else None
    if f is None:
        return {"sport": sport, "tag": None, "punkte": 0, "mitmachen": 0, "kategorien": []}
    for k in f["kategorien"]:
        if k["kategorie"] == "run_distance":
            z = {"session_id": session_id}
            _lauf_dauer_dazu(db, [z])
            if "dauer_s" in z:
                k["dauer_s"] = z["dauer_s"]
    return {"sport": sport, **f, "vorlaeufig": f["tag"] >= datetime.now(timezone.utc).date().isoformat(),
            # vor der ersten Saison nur Probelauf (zaehlt nicht), wie im Board
            "zaehlt": int(f["tag"][:4]) >= SAISON_JAHR}
