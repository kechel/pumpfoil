"""REST: eigene Messung des Betreibers ohne Datei (Jan 02.12.2026, „REST-Erweiterungen bitte machen").

Der Anbieter legt eine Session nur mit den Kennzahlen seiner EIGENEN Auswertung an — ohne FIT, ohne Rohdaten:

    POST /fahrer/{externe_id}/messungen   {start, ende, sport, num_runs, foiling_distance_m, …, spur?}

Diese Zahlen sind mit unserer Auswertung nicht vergleichbar. Deshalb traegt die Session `data_quality = "betreiber"`
(api/sessions.DQ_BETREIBER): jede Wertung verlangt `data_quality == "ok"` — Community-Feed und -Statistik, Bestenlisten,
Rekorde, Performance, Spot-Statistiken, lokale und federationsweite Events und Stufe 1/2 (stufe1.aktueller_stand geht
ueber community._community, Stufe 2 und Event-Daten bauen darauf auf). Sichtbar bleibt sie beim Fahrer: eigene Liste
(sessions._in_liste_cond), Foiler-Seite (community.foiler_profil, letzte fuenf), Session-Seite — ueberall mit dem Etikett
„Eigene Messung des Betreibers" (Web: cls.dq.betreiber). Weder Besitzer noch Admin koennen den Wert wegnehmen
(set_classification / keep_pumpfoil -> 409 `eigene_messung`), Zusammenfuehren und Teilen gehen nicht.

Die Analyse-Pipeline laeuft fuer diese Sessions nie: es gibt keine Rohdaten, und `auswertung_fest` haelt die
Kennzahlen auch gegen eine Neuauswertung fest (analysis.run_analysis gibt dann das Vorhandene zurueck). Die Spur
(optional) liegt nur als Anzeige-Track in analysis_results.track_geojson, nicht als Rohdaten.

Annahmen (02.12.2026, im Bericht festgehalten): keine Laeufe/Segmente (`segments_json = []`) — der Betreiber meldet nur
Summen und Bestwerte; kein Ortsname (kein Geocoding), nur `place_lat/lon` aus dem ersten Spurpunkt; Backup/Spiegel
(Stufe 3/4, Auftragsverarbeitung desselben Betreibers) nehmen die Session wie jede andere mit — das ist kein Netz.
Loeschen ueber das vorhandene `DELETE /sessions/{sid}`.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .rest import FedRestAnbieter, FedRestSession, _fahrer, _session_out, anbieter

router = APIRouter(tags=["federation-rest"])

ALGO = "betreiber"                    # analysis_results.algo_version: Kennzahlen kommen vom Betreiber
MAX_DAUER = timedelta(hours=24)
MAX_SPUR = 20_000                     # Punkte (1 Hz = gut 5,5 h)
UUID_PRAEFIX = "betreiber-"


class MessungIn(BaseModel):
    start: datetime
    ende: datetime
    sport: str = "pumpfoil"
    fremd_id: str | None = Field(default=None, max_length=160)
    num_runs: int | None = Field(default=None, ge=0, le=10_000)
    foiling_distance_m: float | None = Field(default=None, ge=0, le=1_000_000)
    foiling_time_s: float | None = Field(default=None, ge=0, le=86_400)
    total_distance_m: float | None = Field(default=None, ge=0, le=1_000_000)
    max_speed_mps: float | None = Field(default=None, ge=0, le=100)
    best_distance_m: float | None = Field(default=None, ge=0, le=1_000_000)
    best_duration_s: float | None = Field(default=None, ge=0, le=86_400)
    best_speed_mps: float | None = Field(default=None, ge=0, le=100)
    pump_count: int | None = Field(default=None, ge=0, le=1_000_000)
    avg_cadence_hz: float | None = Field(default=None, ge=0, le=10)
    # [[t_ms, lat, lon, speed_mps?], …] — t_ms ab Start, aufsteigend
    spur: list[list[float]] | None = Field(default=None, max_length=MAX_SPUR)

    @field_validator("start", "ende")
    @classmethod
    def _mit_zone(cls, v: datetime) -> datetime:
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)

    @field_validator("spur")
    @classmethod
    def _spur(cls, v):
        if v is None:
            return v
        letzt = -1.0
        for p in v:
            if len(p) not in (3, 4):
                raise ValueError("spur: je Punkt [t_ms, lat, lon] oder [t_ms, lat, lon, speed_mps]")
            if not (-90 <= p[1] <= 90 and -180 <= p[2] <= 180) or p[0] < letzt or (len(p) == 4 and not 0 <= p[3] <= 100):
                raise ValueError("spur: t_ms aufsteigend, lat/lon gueltig, speed 0–100 m/s")
            letzt = p[0]
        return v

    @model_validator(mode="after")
    def _zeitraum(self):
        if self.ende <= self.start or self.ende - self.start > MAX_DAUER:
            raise ValueError("ende muss nach start liegen (hoechstens 24 h)")
        if self.start > datetime.now(timezone.utc) + timedelta(minutes=10):
            raise ValueError("start liegt in der Zukunft")
        return self


def ist_messung(s: models.Session) -> bool:
    from ..api.sessions import DQ_BETREIBER
    return (s.data_quality or "ok") == DQ_BETREIBER


def _track(spur: list[list[float]] | None) -> str | None:
    if not spur:
        return None
    tempo = [round(float(p[3]), 2) if len(p) == 4 else None for p in spur]
    return json.dumps({"type": "Feature",
                       "geometry": {"type": "LineString", "coordinates": [[float(p[2]), float(p[1])] for p in spur]},
                       "properties": {"speeds": {"3": tempo}, "speeds_mps": tempo, "hr": [],
                                      "t_ms": [int(p[0]) for p in spur], "quelle": ALGO}})


@router.post("/fahrer/{externe_id}/messungen")
def messung_anlegen(externe_id: str, body: MessungIn, response: Response, a: FedRestAnbieter = Depends(anbieter),
                    db: Session = Depends(get_db)) -> dict:
    """Session nur mit Kennzahlen des Betreibers anlegen (201). Mit `fremd_id` wiederholbar: dieselbe fremd_id = dieselbe
    Session (200, `neu: false`, nichts geaendert — zum Korrigieren loeschen und neu anlegen)."""
    from ..api.sessions import DQ_BETREIBER, SPORTS
    _f, u = _fahrer(db, a, externe_id)
    if body.sport not in SPORTS:
        raise HTTPException(422, f"sport: einer von {', '.join(SPORTS)}")
    fid = (body.fremd_id or "").strip() or None
    if fid:
        alt = db.query(FedRestSession).filter_by(anbieter_id=a.id, fremd_id=fid).first()
        if alt is not None and (s := db.get(models.Session, alt.session_id)) is not None and not s.deleted:
            if s.user_id != u.id:
                raise HTTPException(409, "fremd_id gehoert zu einem anderen Fahrer")
            return {"neu": False, "session": _session_out(db, s, fid)}
    erster = body.spur[0] if body.spur else None
    s = models.Session(session_uuid=f"{UUID_PRAEFIX}{uuid.uuid4()}", user_id=u.id, sport=body.sport,
                       started_at=body.start, ended_at=body.ende, status="analyzed", gps_hz=1, accel_hz=0,
                       sport_class=body.sport, sport_source="default", data_quality=DQ_BETREIBER, is_pumpfoil=None,
                       auswertung_fest=True, device_model=f"{a.name} (eigene Messung)"[:80],
                       auswertung_fest_notiz="Eigene Messung des Betreibers (REST) — keine Auswertung, nicht vergleichbar",
                       place_lat=float(erster[1]) if erster else None, place_lon=float(erster[2]) if erster else None)
    db.add(s)
    db.flush()
    db.add(models.AnalysisResult(
        session_id=s.id, algo_version=ALGO, detection=None, num_runs=body.num_runs,
        foiling_distance_m=body.foiling_distance_m, foiling_time_s=body.foiling_time_s,
        total_distance_m=body.total_distance_m, max_speed_mps=body.max_speed_mps, best_distance_m=body.best_distance_m,
        best_duration_s=body.best_duration_s, best_speed_mps=body.best_speed_mps, pump_count=body.pump_count,
        avg_cadence_hz=body.avg_cadence_hz, segments_json="[]", track_geojson=_track(body.spur),
        metrics_json=json.dumps({"betreiber_messung": {"anbieter": a.name}})))
    if fid:
        db.query(FedRestSession).filter_by(anbieter_id=a.id, fremd_id=fid).delete()
        db.add(FedRestSession(anbieter_id=a.id, fremd_id=fid, session_id=s.id))
    db.commit()
    response.status_code = 201
    return {"neu": True, "session": _session_out(db, s, fid)}
