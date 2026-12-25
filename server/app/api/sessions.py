"""Sessions auflisten/anzeigen + Rohdaten + Labels (für Web-Auswertung)."""
from __future__ import annotations

import base64
import gzip
import io
import json
import logging
import math
import secrets
import uuid
import threading
import zipfile
import zlib
from datetime import datetime, timedelta, timezone

import numpy as np
from fastapi import (APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request,
                     Response, UploadFile, status)
from sqlalchemy import Integer, and_, cast, func, not_, or_, tuple_
from sqlalchemy.dialects.postgresql import JSONB
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload, object_session

from .. import export_track, media, models, perf_frist, storage
from ..suche import bedingung_oder_alles as _such_alles, wort_bedingung as _such
from ..analysis import EXCLUDE_MARGIN_MS, dump_excluded_windows, excluded_windows, maybe_auto_trim, run_analysis
from ..analysis import lage
from ..db import SessionLocal, get_db
from ..fitimport import GARMIN_APP_SKALA, parse_fit_bytes
from ..clockmap import gesamt_pause_ms, pausen as _pausen, segmente_mit_uhrzeit
from ..naming import geraete_label, ist_gattung, owner_label


def _takt_mittel(takt: list, a_ms: float, b_ms: float) -> float | None:
    w = [c for t, c in takt if a_ms <= t <= b_ms]
    return round(sum(w) / len(w), 1) if len(w) >= 3 else None


def uhr_takt_anhaengen(session, segments: list | None, metrics: dict | None) -> tuple[list | None, dict | None]:
    """Takt laut Uhr (Suunto/SuuntoPlus, `uhr_takt.json`, 16.11.2026): je Lauf `uhr_takt_min` (Mittel der Uhrwerte im Lauf)
    und `metrics.uhr_takt_min` (Mittel ueber alle Laeufe). Reine Anzeige der Uhrangabe — keine eigene Erkennung."""
    from ..sportarten import FOIL
    if not FOIL.get(getattr(session, "sport_class", None) or "pumpfoil", False):
        return segments, metrics      # bei Laufen/Rad waere `cadence` Schritt-/Trittfrequenz, kein Pump-Takt
    takt = storage.load_uhr_takt(session.session_uuid) if session.session_uuid else None
    if not takt:
        return segments, metrics
    alle: list = []
    if segments:
        neu = []
        for g in segments:
            a, b = g.get("t_start_session_ms"), g.get("t_end_session_ms")
            if a is None or b is None:
                a = (g.get("t_start_ms") or 0) + (session.trim_start_ms or 0) if g.get("t_start_ms") is not None else None
                b = (g.get("t_end_ms") or 0) + (session.trim_start_ms or 0) if g.get("t_end_ms") is not None else None
            v = _takt_mittel(takt, a, b) if a is not None and b is not None else None
            if v is not None:
                alle += [c for t, c in takt if a <= t <= b]
            neu.append({**g, "uhr_takt_min": v} if v is not None else g)
        segments = neu
    if alle:
        metrics = {**(metrics or {}), "uhr_takt_min": round(sum(alle) / len(alle), 1)}
    return segments, metrics


def import_geraet(session_uuid: str | None, device_model: str | None) -> str | None:
    """Geraet einer IMPORTIERTEN Session fuer das Uhr-Abzeichen. Bisher nur Garmin Connect (05.11.2026): Garmins
    Markenvorgaben verlangen an jeder Anzeige solcher Daten „Garmin [Geraet]"; der Name kommt im Push und steht in
    `device_model` (app/api/garmin.py). Andere Importe haben kein Abzeichen."""
    if session_uuid and session_uuid.startswith(("garmin-", "suunto-")) and device_model:
        return device_model     # Suunto seit 16.11.2026: Name aus der FIT-Datei (fitimport `geraet_name`)
    return None


def mit_garmin_marke(name: str | None, platform: str | None) -> str | None:
    """„Garmin [Modell]" fuer Garmin-Uhren (09.12.2026, Garmin API Brand Guidelines: Daten von Garmin-Geraeten tragen
    „Garmin [device model]", auch bei Weitergabe). Erkannt am Plattform-Feld oder — bei alten Geraete-Eintraegen ohne
    Plattform — am Modellnamen aus der Garmin-Part-Map. Schon mit „Garmin" beginnende Namen bleiben."""
    if not name or name.lower().startswith("garmin"):
        return name
    if platform == "garmin":
        return f"Garmin {name}"
    if platform is None:
        from .devices import _partmap
        if name in {m.get("name") for m in _partmap().values() if isinstance(m, dict)}:
            return f"Garmin {name}"
    return name


def _geraet_name(label: str | None, platform: str | None, part_number: str | None) -> str | None:
    """Uhr-Bezeichnung einer Aufnahme. Steht beim Geraet nur die Gattung („Garmin"), weil es sich zuletzt meldete,
    bevor `build-all.sh` seine Part-Number kannte (neue Modelle, 03.11.2026), kommt der Name frisch aus der
    partmap — wie im Profil (`devices/list`). Sonst das gespeicherte Label."""
    if platform == "garmin" and part_number and ist_gattung(label):
        from .devices import _partmap
        m = _partmap().get(part_number)
        if m:
            return m["name"]
    return geraete_label(label, platform)
from ..setup_snapshot import standard_setup
from ..ml.features import bandpass_fft, magnitude_g
from ..schemas import (
    AnalysisOut, ExcludeRunIn, IncludeRangeIn, LabelIn, LabelOut, PumpTruthIn, RawDataOut,
    SessionMetaIn, SessionOut, SessionVideoIn, TrimIn,
)
from .. import ortverbergen, sportprofil, teilen, zeitverbergen
from .. import pumpgleit_anzeige as PA
from ..tzlookup import tz_name
from ..videos import client_wants_all_videos, filter_videos
from ..medienfreigabe import braucht_freigabe, sichtbar
from .community import _ab, _community, _spot_cond
from .deps import current_user, require_social

MAX_FIT_BYTES = 25 * 1024 * 1024  # 25 MB


def _ms(ms: int) -> timedelta:
    return timedelta(milliseconds=ms)


# Entpackt hoechstens so viel. Gemessen am 29.09.2026 an der groessten GPX-mit-Beschleunigung im
# Bestand: 25,2 MB -> 3,6 MB gepackt, beim Einlesen 310 MB Speicher-Spitze (ElementTree). 64 MiB
# entpackt sind rund drei Stunden in diesem Format und bleiben unter ~1 GB Spitze je Worker.
MAX_ENTPACKT_BYTES = 64 * 1024 * 1024


def _gzip_entpacken(data: bytes, filename: str | None) -> tuple[bytes, str | None]:
    """`.gpx.gz` / `.tcx.gz` / `.fit.gz` annehmen (Nutzerwunsch 29.09.2026; so liefern es auch
    Stravas Gesamtexport und grosse Tracks mit Beschleunigung). Erkannt am Gzip-Kopf, nicht an der
    Endung. Gibt die entpackten Bytes und den Dateinamen OHNE `.gz` zurueck, damit die
    Formaterkennung danach wie bei der ungepackten Datei laeuft. Liest hoechstens
    MAX_ENTPACKT_BYTES + 1 — eine Gzip-Bombe endet so mit 413 statt im Speicher."""
    if data[:2] != b"\x1f\x8b":
        return data, filename
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
            aus = gz.read(MAX_ENTPACKT_BYTES + 1)
    except (OSError, EOFError, zlib.error):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid gzip file")
    if len(aus) > MAX_ENTPACKT_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large (unpacked)")
    if not aus:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty file")
    name = filename
    if name and name.lower().endswith(".gz"):
        name = name[:-3]
    return aus, name


def _fit_bytes_from_upload(data: bytes, filename: str | None) -> bytes:
    """Akzeptiert eine .fit-Datei ODER ein .zip (wie Garmin „Export Original" liefert)
    und gibt die FIT-Bytes zurück."""
    is_zip = data[:2] == b"PK" or (filename or "").lower().endswith(".zip")
    if not is_zip:
        return data
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid ZIP file")
    fits = [n for n in zf.namelist() if n.lower().endswith(".fit")]
    if not fits:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No .fit file inside ZIP")
    # ZIP-BOMBE (Security-Review 29.10.2026): 25 MB ZIP konnten auf Gigabytes entpacken. Dieselbe Grenze wie
    # bei gzip. Die Groesse im Verzeichnis kann luegen -> zusaetzlich hoechstens Grenze+1 Bytes lesen.
    if zf.getinfo(fits[0]).file_size > MAX_ENTPACKT_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "FIT inside ZIP too large")
    with zf.open(fits[0]) as f:
        roh = f.read(MAX_ENTPACKT_BYTES + 1)
    if len(roh) > MAX_ENTPACKT_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "FIT inside ZIP too large")
    return roh


# ... ABER die Datei schlägt die Voreinstellung, wenn sie etwas nennt, das mit Foilen nichts
# zu tun haben KANN. Am 05.09.2026 nachgezählt: von 260 lesbaren Import-Originalen trugen 242
# eine andere Sportart als die, unter der sie bei uns standen — 130 davon zählten als
# Pumpfoil, darunter 25 Radfahrten, 20 Läufe und 4 Fußballspiele. Grund war ein Lesefehler
# (s. `fitimport`: Suunto schreibt die Sportart nur in die `session`-Nachricht), aber selbst
# mit richtiger Lesung hätte die Voreinstellung sie überschrieben.
#
# Die Liste ist BEWUSST eng. Sie enthält NUR, was niemand als Ersatzmodus fürs Foilen
# wählen würde. Nicht enthalten und deshalb weiter der Voreinstellung überlassen:
# `surfing`, `stand_up_paddleboarding`, `kitesurfing`, `sailing`, `windsurfing`,
# `wakeboarding`, `open_water`, `generic` — für Pumpfoil gibt es auf keiner Uhr einen
# eigenen Modus, also nehmen die Leute genau diese. Wer dort mitraten wollte, würde echte
# Pumper aussortieren (Jan, 05.09.: „es gibt durchaus Pumpfoiler, die 1–2 Stunden pumpen").
KEIN_FOILEN = {
    "running", "trail_running", "cycling", "e_biking", "mountain_biking", "walking", "hiking",
    "soccer", "american_football", "basketball", "tennis", "golf", "training",
    "fitness_equipment", "floor_climbing", "rock_climbing", "mountaineering",
    "alpine_skiing", "snowboarding", "cross_country_skiing", "snowshoeing", "ice_skating",
    "inline_skating", "horseback_riding", "motorcycling", "driving", "sky_diving",
    "hunting", "fishing", "swimming", "rowing", "kayaking", "paddling",
}

# Und der Zwischenfall: ein WASSERsport, der weder fuer noch gegen Foilen spricht. Hier wird
# nicht geraten, sondern gefragt — `needs_classification` haengt ein Abzeichen an die Session,
# weist auf der Startseite darauf hin und haelt sie so lange aus JEDER Auswertung heraus
# (Jan, 05.09.: „needs classification find ich gut wenns nicht eindeutig ist").
#
# `surfing` und `open_water` stehen ABSICHTLICH nicht in dieser Liste: das schreibt unsere
# eigene Garmin-App in ihre Dateien, und die 285 Importe mit diesen Werten sehen aus wie
# unsere Flotte (7,7 Laeufe, laengster 57 s gegen eigene 8,1 / 93 s). Wer dort nachfragt,
# nervt die halbe Community wegen nichts.
UNKLAR_WASSER = {"stand_up_paddleboarding", "kitesurfing", "sailing", "windsurfing",
                 "wakeboarding", "water_skiing",
                 # Strava-Kurzformen (api/strava.py) — bis 25.10.2026 bekamen sie nie „bitte zuordnen"
                 "kitesurf", "windsurf"}


router = APIRouter(prefix="/api/sessions", tags=["sessions"])
# Öffentlicher (auth-freier) Router — nur der Token-Share-Endpoint. In main.py OHNE Auth eingebunden.
public_router = APIRouter(prefix="/api/public", tags=["public"])

_VALID_LABELS = {"pump", "glide", "not_foiling"}


# Version der ANTWORT-FORM von GET /api/sessions/{id} (nicht der Daten!). Bei jedem neuen oder
# umbenannten Feld hochzaehlen — sonst haengen Clients mit unveraenderter Session ueber das ETag
# in ihrer alten Antwort fest (s. get_session, Befund 02.09.).
#   2 = `analysis.start_attempts` dazugekommen (Kachel „Laeufe/Starts")
#   3 = Startversuche zaehlen jetzt die GANZE Aufnahme statt nur den Zuschnitt (02.09.). Der
#       gespeicherte Wert hat sich fuer 653 Sessions geaendert, die Session selbst aber nicht —
#       ohne diesen Bump saehen die betroffenen Clients ewig die alte Zahl.
#   4 = `owner_id` dazugekommen (Profilbild verlinkt auf /foiler/<id>, 08.09.). Genau die hier
#       beschriebene Falle ist sofort wieder zugeschnappt: bei einer FREMDEN Session war der
#       Link da, bei den eigenen (laengst geladenen) nicht — der Server schickte 304.
#   5 = Uhrzeit je Lauf (`t_start_clock_ms`) + `duration_ms` + `pause_windows` (10.09.). Ohne
#       Bump zeigten geladene Sessions weiter die zu frueh berechneten Lauf-Zeiten.
#   6 = Gleitphasen je Lauf (`segments[].glides`) + Pumps bei Handy am Brett (03.10.2026).
#   7 = `sport_profil.karte` = "ganz" fuer SUP/Wake thief (20.10.2026). Ohne Bump fehlte der Kartenschalter:
#       die Session selbst aendert sich dabei nicht, also antwortete der Server weiter mit 304.
#   8 = dasselbe fuer Downwind (20.10.2026).
#  15 = Surffoil (Welle): `sport_zahlen.wellen` aus app/welle_ozean.py (Wellen innerhalb der Laeufe, 28.11.2026).
#   9 = `sport_zahlen.tempo_kmh` nur noch aus der Strecke IN Bewegung (24.10.2026, Session A: 43,6 statt 9,3 km/h). (Fall 2026-09-02-i)
#       Gerechnet beim Ausliefern, die Session aendert sich nicht — ohne Bump bekamen Clients 304 mit dem alten Wert.
#  10 = `analysis.start_attempts` aus der neuen Zaehlung startversuche-1 (25.10.2026, Front-Start Session B).
#  11 = `events` (Events, fuer die die Session zaehlt) + `analysis.sprints.laeufe/laeufe_fenster` (16.11.2026). Beides
#       aendert sich ohne Aenderung der Session (Event-Wertung, Nachrechnen) -> steht zusaetzlich als Pruefsumme im ETag.
#  12 = `uhr_takt_min` je Lauf + in metrics (Takt laut Suunto-Uhr, 16.11.2026); Bestand per Skript nachgetragen.
#  13 = `analysis.sprints.v` (Sprint-Rechenfassung, 18.11.2026, Anzeige „V6"/„V7" neben den Sprint-Schaltern).
#  14 = `analysis.sprints.v` nur noch 6 oder 7 (Anzeige, Jan „nur V6"); ohne Bump zeigten geladene Sessions per 304 weiter V5.
#  16 = Ski/Snowboard alpin: `analysis.metrics.schwuenge` + `segments[].sw_*` (Schwuenge/Carves, analysis/schwung.py, 02.12.2026).
#  17 = SUP-Foil: `sport_profil.hauptzahl` = "gesamt" + `sport_zahlen.tempo_kmh` (Tempo der ganzen Fahrt, 07.12.2026) —
#       beides ohne Aenderung der Session, ohne Bump bekamen Clients 304 mit der alten Antwort.
# 18: Ort verbergen auch bei ?quelle=app (alte Antworten nicht mehr aus dem Cache).
_OUT_VERSION = 21   # 19: Ort verborgen -> ohne Gelaendekachel und Kuestenabstand; 20/21: Skitour ohne Fahrzeit, ohne Fahrten (25.12.2026)


def _ort_verborgen(s: models.Session, echt: bool = False) -> bool:
    """Wird der Ort dieser Aufnahme fuer DIESEN Betrachter versetzt? Aufnahme schlaegt Profil (s. ortverbergen).

    `echt` = der Betrachter darf den echten Ort sehen (`_sieht_echten_ort`): Besitzer und bestaetigte Freunde
    (Jan, 18.11.2026 — kehrt die Fassung vom 25.09. „auch der Besitzer sieht Point Nemo" und die Freunde-Regel vom
    15.10. „verborgene Orte bleiben verborgen" um). Alles, was fuer alle gleich ist (Feed, Spot-Seiten, Teilen-Link
    und -Karte, Chat, MCP), ruft ohne `echt` und versetzt weiter.
    """
    if echt:
        return False
    return ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(getattr(s, "user", None)))


def _ort_fuer_andere_verborgen(s: models.Session) -> bool:
    """Die Einstellung selbst (fuer das Abzeichen „fuer andere verborgen"), unabhaengig vom Betrachter."""
    return ortverbergen.ist_verborgen(s, ortverbergen.profil_verbirgt(getattr(s, "user", None)))


def _sieht_echten_ort(db: DbSession, s: models.Session, uid: int | None) -> bool:
    """Besitzer oder bestaetigter Freund des Besitzers (Jan, 18.11.2026)."""
    if not uid:
        return False
    if uid == s.user_id:
        return True
    from .. import freunde
    return freunde.ist_freund(db, uid, s.user_id)


def _spur_fuer_ausgabe(result: models.AnalysisResult, verbergen: bool):
    if not result.track_geojson:
        return None
    gj = json.loads(result.track_geojson)
    return ortverbergen.geojson_versetzen(gj) if verbergen else gj


def _wie_spur_versetzen(s: models.Session, zeilen: list[list]) -> list[list]:
    """[[lat, lon, …], …] mit DEMSELBEN Mittelpunkt versetzen wie die Spur der Aufnahme.

    Security-Review 29.10.2026: `/attempts`, `/carves` und `/raw-track` gaben bei „Ort verbergen"
    die echten Koordinaten aus. Der Bezug ist der Mittelpunkt von `track_geojson`, damit Versuche
    und Carve-Boegen auf der versetzten Karte genau neben ihrem Lauf liegen. Ohne Spur (z. B. nichts
    ausgewertet) gilt der Mittelpunkt der Punkte selbst. Weitere Spalten (Tempo, g) bleiben.
    """
    if not zeilen:
        return zeilen
    bezug = None
    if s.result is not None and s.result.track_geojson:
        try:
            bezug = ortverbergen.geojson_mittelpunkt(json.loads(s.result.track_geojson))
        except ValueError:
            bezug = None
    neu = ortverbergen.versetzen([(float(z[0]), float(z[1])) for z in zeilen], bezug)
    return [[round(a, 6), round(b, 6), *z[2:]] for (a, b), z in zip(neu, zeilen)]


HR_FOIL_V = 1


def _hr_foil(uuid: str, segs_json: str | None) -> int | None:
    """Ø Puls nur ueber die Zeit auf dem Foil (Feedback Fahrer A, 01.11.2026: „average heart rate should be on foil heart (Fall 2026-11-01-c)
    rate"). `metrics.avg_hr` laeuft ueber die ganze Aufnahme, also mit Pausen am Ufer und Zuruecklaufen.

    Dieselbe Quelle wie `avg_hr`: Puls je GPS-Punkt (load_gps Index 4), eingefrorene Strecken heraus wie in der
    Erkennung; ausgewaehlt ueber `t_*_session_ms` der Laeufe. Keine Detektor-Aenderung."""
    import numpy as np
    from .. import storage
    from ..analysis.detect_v2 import puls_ohne_eingefrorene
    try:
        segs = json.loads(segs_json) if segs_json else []
        gps = storage.load_gps(uuid) if segs else None
    except Exception:
        return None
    if not segs or not gps:
        return None
    t = np.array([float(r[0]) for r in gps], dtype=float)
    hr = np.array([(float(r[4]) if len(r) > 4 and r[4] else np.nan) for r in gps], dtype=float)
    if not np.any(~np.isnan(hr)):
        return None
    hr[hr <= 0] = np.nan
    hr = puls_ohne_eingefrorene(t, hr)
    # Ueber die SESSION-Zeit der Laeufe auswaehlen, nicht ueber i_start/i_end: die Indizes zaehlen auf der
    # aufbereiteten (zugeschnittenen) Liste der Erkennung, nicht auf der rohen GPS-Liste (Session A: 7 Punkte versetzt). (Fall 2026-11-01-d)
    drin = np.zeros(t.size, dtype=bool)
    for sg in segs:
        a, b = sg.get("t_start_session_ms"), sg.get("t_end_session_ms")
        if a is not None and b is not None:
            drin |= (t >= float(a)) & (t <= float(b))
    alle = hr[drin]
    alle = alle[~np.isnan(alle)]
    return int(round(float(alle.mean()))) if alle.size else None


def _hr_foil_gecacht(result: models.AnalysisResult, uuid: str) -> int | None:
    """Aus `hr_foil_json`, sonst einmal rechnen und speichern (eigene kurze Transaktion, damit die Anfrage selbst
    nichts committen muss; run_analysis setzt den Cache bei Reanalyse/Trim zurueck)."""
    from sqlalchemy.orm.attributes import set_committed_value
    try:
        c = json.loads(result.hr_foil_json) if result.hr_foil_json else None
    except ValueError:
        c = None
    if isinstance(c, dict) and c.get("v") == HR_FOIL_V:
        return c.get("avg")
    wert = _hr_foil(uuid, result.segments_json)
    roh = json.dumps({"v": HR_FOIL_V, "avg": wert})
    try:
        from sqlalchemy import text as _text
        from ..db import engine
        with engine.begin() as conn:
            # Kurze Wartegrenze: haelt die ANFRAGE selbst die Zeile noch (geaendert, nicht committet), wartete die
            # zweite Verbindung sonst ewig auf sie — ein Selbst-Deadlock, den Postgres nicht erkennt (Testlauf
            # 01.11.2026 hing so). Dann bleibt der Cache eben leer und wird beim naechsten Aufruf geschrieben.
            conn.execute(_text("SET LOCAL lock_timeout = '500ms'"))
            conn.execute(models.AnalysisResult.__table__.update()
                         .where(models.AnalysisResult.__table__.c.id == result.id).values(hr_foil_json=roh))
        set_committed_value(result, "hr_foil_json", roh)
    except Exception:
        pass   # Cache ist Kuer: dann eben beim naechsten Mal
    return wert


def _analysis_out(result: models.AnalysisResult | None, slim: bool = False, sens: str = "normal",
                  session: models.Session | None = None,
                  ort_verbergen: bool = False) -> AnalysisOut | None:
    """slim=True lässt die großen JSON-Blobs (Track/Segmente/Accel-Fenster) weg — für die
    Listenansicht. sens != "normal" (nur für den Besitzer): überlagert Foiling-Zeit/-Distanz und
    v. a. die einzelnen LÄUFE (Segmente) mit der gecachten Preset-Auswertung aus sensitivity_json,
    falls vorhanden. Community liest immer die kanonischen (Standard-)Spalten -> unberührt."""
    if result is None:
        return None
    p = None
    if sens != "normal" and result.sensitivity_json:
        try:
            p = (json.loads(result.sensitivity_json) or {}).get(sens)
        except ValueError:
            p = None
    ft = p["foiling_time_s"] if p else result.foiling_time_s
    fd = p["foiling_distance_m"] if p else result.foiling_distance_m
    metrics = json.loads(result.metrics_json) if result.metrics_json else None
    if p and metrics is not None and p.get("num_runs") is not None:
        metrics = {**metrics, "num_segments": p["num_runs"]}
    if PA.an() and metrics and (metrics.get("pumpgleit") or {}).get("avg_pump_hz") is not None and result.pg_version:
        metrics = {**metrics, "avg_pump_hz": metrics["pumpgleit"]["avg_pump_hz"]}
    if PA.an() and metrics is not None and p and p.get("pg_version"):
        metrics = {**metrics, "avg_pump_hz": p.get("pg_avg_cadence_hz")}
    # Ø Puls auf dem Foil neben dem Gesamtwert (01.11.2026); nur wo die Aufnahme ueberhaupt Puls hat.
    if metrics is not None and session is not None and metrics.get("avg_hr") is not None:
        hf = _hr_foil_gecacht(result, session.session_uuid)
        if hf is not None:
            metrics = {**metrics, "avg_hr_foil": hf}
    # Beschleunigung als „Rate wenn der Sensor laeuft / Anteil der Zeit auf dem Foil mit Daten" (06.12.2026,
    # app/accel_abdeckung.py) — nur wo die Durchschnittsrate auffaellt (GPS-Rueckfall oder unter 20 Hz), nur Anzeige.
    if not slim and metrics is not None and session is not None and (
            metrics.get("detection") == "gps_only" or (metrics.get("accel_hz_measured") or 99) < 20):
        try:
            from .. import accel_abdeckung
            _segs = json.loads(result.segments_json) if result.segments_json else []
            _l = tuple((g.get("t_start_session_ms"), g.get("t_end_session_ms")) for g in _segs if isinstance(g, dict))
            ab = accel_abdeckung.gecacht(session.session_uuid, f"{result.id}:{result.algo_version}:{len(result.segments_json or '')}", _l)
            if ab:
                metrics = {**metrics, "accel_abdeckung": ab}
        except Exception:  # noqa: BLE001 — reine Anzeige, darf die Antwort nie kippen
            pass
    # Ort verborgen (25.12.2026): die 1°-Kachel des Gelaendemodells und der Abstand zur Kueste (sportregel) verraten die
    # Gegend; keine Oberflaeche braucht sie.
    if ort_verbergen and metrics:
        metrics = {k: v for k, v in metrics.items() if k != "sportregel"}
        if metrics.get("hoehe_fehlt"):
            metrics["hoehe_fehlt"] = {k: v for k, v in metrics["hoehe_fehlt"].items() if k != "kacheln"}
    if slim and metrics and metrics.get("seil"):
        metrics = {**metrics, "seil": {k: v for k, v in metrics["seil"].items() if k != "liste"}}
    segments = None
    if not slim:
        segments = p["segments"] if p else (json.loads(result.segments_json) if result.segments_json else None)
        # Uhrzeit je Lauf fertig mitgeben (`t_start_clock_ms`): Trim UND Pausen sind darin schon
        # verrechnet. Alle drei Clients rechneten das vorher selbst — und alle drei falsch
        # (s. app/clockmap.py). `session` ist optional, damit alte Aufrufer nichts merken.
        if session is not None:
            segments = segmente_mit_uhrzeit(session, segments)
        # pg-1 (Weg B): mit Schalter an die neuen Pumps/Gleitphasen je Lauf (app/pumpgleit_anzeige.py)
        segments = PA.segs(segments)
    if session is not None and not slim:
        segments, metrics = uhr_takt_anhaengen(session, segments, metrics)
        # Seilspringen: die Serien stehen schon in `segments`; nur ohne Spur (drinnen) kommen sie als eigene Liste.
        if metrics and (metrics.get("seil") or {}).get("liste"):
            metrics = {**metrics, "seil": {**metrics["seil"], "liste": (
                [] if segments else segmente_mit_uhrzeit(session, metrics["seil"]["liste"]))}}
        # Skitour: Uhrzeit je Aufstieg wie bei den Laeufen (Trim und Pausen verrechnet)
        if metrics and (metrics.get("aufstieg") or {}).get("liste"):
            metrics = {**metrics, "aufstieg": {**metrics["aufstieg"],
                                               "liste": segmente_mit_uhrzeit(session, metrics["aufstieg"]["liste"])}}
    return AnalysisOut(
        algo_version=result.algo_version,
        total_distance_m=result.total_distance_m,
        foiling_distance_m=fd,
        foiling_time_s=ft,
        max_speed_mps=result.max_speed_mps,
        pump_count=PA.pump_count(result, p),
        avg_cadence_hz=PA.avg_cadence_hz(result, p),
        metrics=metrics,
        # Die Spur ist das Einzige hier, was Koordinaten traegt. Bei „Ort verbergen" wandert sie
        # formtreu nach Point Nemo (s. app/ortverbergen.py) — Laengen und Form bleiben, der Ort
        # nicht. Versetzt wird erst HIER, beim Hinausgeben; gespeichert bleibt die Wahrheit.
        track_geojson=None if slim else _spur_fuer_ausgabe(result, ort_verbergen),
        segments=segments,
        accel_windows=None if slim else (
            json.loads(result.accel_windows_json) if result.accel_windows_json else None
        ),
        # Startversuche: NUR die Anzahl. Die Distanzen liegen in start_attempts_json, werden aber
        # nirgends angezeigt — sie hier mitzuschicken waere Ballast in jeder Antwort.
        # Bewusst NICHT vom Preset ueberlagert: die Versuche kommen immer aus dem festen
        # attempts-Preset (analysis/__init__.py), unabhaengig von der Empfindlichkeit.
        start_attempts=_attempt_count(result),
        # Laufzahl folgt dem Empfindlichkeits-Preset (wie foiling_time/-distance oben), die
        # laengste Lauf-Distanz bleibt die kanonische Spalte — das Preset-JSON fuehrt sie nicht.
        num_runs=(p["num_runs"] if (p and p.get("num_runs") is not None) else result.num_runs),
        best_distance_m=result.best_distance_m,
        sport_zahlen=(None if slim or session is None else _sport_zahlen(session, result, segments, ft)),
        # Auch mit Empfindlichkeits-Preset (Besitzer mit „light"/„sensitiv", 11.11.2026): die Anzeige ordnet das Fenster
        # ueber die ZEIT einem Lauf zu, nicht ueber die Laufnummer der normalen Laeufe.
        sprints=None if slim else _sprints_out(result),
    )


def _sprints_out(result: models.AnalysisResult) -> dict | None:
    try:
        j = json.loads(result.sprint_json or "null")
    except ValueError:
        return None
    if not isinstance(j, dict) or not j.get("fenster"):
        return None
    out = {k: j.get(k) or {} for k in ("best", "lauf", "fenster")}
    # Je Lauf (16.11.2026, Event-Kategorie in der Session): Werte und Fenster je Kennzahl, Index = Lauf in segments_json.
    out["laeufe"] = j.get("laeufe") or []
    out["laeufe_fenster"] = j.get("laeufe_fenster") or []
    # Rechenfassung fuer die Anzeige (18.11.2026): 7 = Mischstrecke (ab sprint.STICHTAG_V7), alles davor als 6 (Jan:
    # „nur V6"; V1-V5 sind dasselbe Messprinzip „nur Uhr-Tempo", die echte Nummer steht weiter in sprint_json).
    v = j.get("v")
    out["v"] = None if v is None else (7 if v >= 7 else 6)
    return out


def _sport_zahlen(session, result, segments, foil_s):
    """Zusatzzahlen je Sportart (app/sportzahlen.py) — aus den Laeufen und der GESPEICHERTEN Spur
    (Laengen haengen nicht an „Ort verbergen")."""
    from ..sportzahlen import NUR_TEMPO, TOUR, berechnen
    if session.sport_class in TOUR:      # Skitour: „Fahrten" waeren die Abfahrten noch einmal (Jan 25.12.2026)
        return None
    gruppe = sportprofil.profil(session.sport_class)["gruppe"]
    if gruppe not in ("wind", "motor", "welle", "paddel", "schnee") and session.sport_class not in NUR_TEMPO:
        return None
    try:
        track = json.loads(result.track_geojson) if isinstance(result.track_geojson, str) else result.track_geojson
    except ValueError:
        return None
    # Zeit je Spurpunkt: die Spur ist NICHT immer 1 Hz (Garmin „Speicher sparen", Dropouts; Session A: 1061 Punkte in (Fall 2026-10-24-h)
    # 82 min) — ohne Zeiten zaehlte die Fahrzeit Punkte statt Sekunden (24.10.2026).
    zeiten = None
    try:
        from ..analysis.pumpgleit import track_zeiten
        n = len(((track or {}).get("geometry") or {}).get("coordinates") or [])
        zeiten = track_zeiten(session, n) if n else None
    except Exception:   # nur Anzeige: ohne Zeiten bleibt es bei der 1-Hz-Annahme
        zeiten = None
    z = berechnen(gruppe, segments, track, result.total_distance_m, foil_s, session.sport_class,
                  zeiten_ms=None if zeiten is None else zeiten.tolist())
    if session.sport_class == "surf_wave" and z and z.get("wellen"):
        # Wellen innerhalb der Laeufe (app/welle_ozean.py, 28.11.2026) statt „jeder Lauf = eine Welle"
        try:
            from ..db import SessionLocal
            with SessionLocal() as _db:
                e = welle_ozean_gecacht(_db, session, res=result)
        except Exception:   # nur Anzeige
            e = None
        if e:
            foil = sum(float(g.get("duration_s") or 0) for g in segments or [])
            fz = z.get("fahrzeit_s")
            z["wellen"] = {**{k: e[k] for k in ("anzahl", "laeufe_mit_welle", "verbunden_max", "laengste_s", "laengste_m",
                                                  "vmax_kmh", "wellentempo_kmh", "richtung_m", "entlang_m", "reiten_s",
                                                  "rauspumpen_s", "anteil", "pumps_raus", "kurven", "bottom_turns",
                                                  "cutbacks", "richtung_grad")},
                           "paddeln_s": round(max(0.0, fz - foil)) if fz else None, "quelle": "wellen"}
    return z


def _attempt_count(result: models.AnalysisResult) -> int | None:
    """Anzahl der Startversuche aus `start_attempts_json` (Liste von Distanzen). None, wenn es
    keine Daten gibt — die Anzeige faellt dann auf die reine Laufzahl zurueck."""
    if not result.start_attempts_json:
        return None
    try:
        return len(json.loads(result.start_attempts_json) or [])
    except (ValueError, TypeError):
        return None


def _list_ended_at(s: models.Session):
    """Endzeit für die Anzeige: viele (chunk-hochgeladene) Sessions haben kein ended_at.
    Aus dem letzten GPS-Zeitstempel ableiten (billig, nur letzter Chunk; nicht persistiert)."""
    if s.ended_at is not None or s.started_at is None:
        return s.ended_at
    # Gemergte Session: Ende = Wall-Clock-Ende der LETZTEN Quell-Session — NICHT die
    # kombinierte GPS-Spur (die künstliche Lücken zwischen den Teilen enthält).
    if (s.session_uuid or "").startswith("merge-"):
        db = object_session(s)
        if db is not None:
            ends = []
            for src in db.query(models.Session).filter(models.Session.merged_into == s.id).all():
                if src.ended_at is not None:
                    ends.append(src.ended_at)
                elif src.started_at is not None:
                    lm = storage.gps_last_ms(src.session_uuid)
                    if lm:
                        ends.append(src.started_at + timedelta(milliseconds=lm))
            if ends:
                return max(ends)
    last_ms = storage.gps_last_ms(s.session_uuid)
    return s.started_at + timedelta(milliseconds=last_ms) if last_ms else None


def _achsen_laenge_ms(s: models.Session) -> int | None:
    """Laenge der SAMPLE-Achse in Session-ms (aktive Zeit) — der letzte GPS-Zeitstempel.
    Bewusst NICHT `ended_at - started_at`: das ist die Wanduhr-Spanne und bei einer pausierten
    Aufnahme laenger als die Achse. Wer damit zuschneidet, schneidet daneben (der Zuschnitt
    laeuft in Session-ms). Billig: liest nur den letzten Chunk."""
    lm = storage.gps_last_ms(s.session_uuid)
    if lm:
        return int(lm)
    if s.ended_at is not None and s.started_at is not None:
        # Kein GPS greifbar: Wanduhr-Spanne minus Pausen ist die beste Schaetzung.
        spanne = int((s.ended_at - s.started_at).total_seconds() * 1000)
        return max(0, spanne - sum(d for _, d in _pausen(s)))
    return None


def _fremdkraft_keep(s: models.Session) -> list[list[int]]:
    """Zurückgeholte Fremdkraft-Fenster (Session-ms) — kaputtes JSON darf die Ausgabe nie brechen."""
    try:
        return [[int(x[0]), int(x[1])] for x in json.loads(s.fremdkraft_keep or "[]")]
    except (ValueError, TypeError, IndexError):
        return []


WIND_HINWEIS_WEG_MAX = 500
# Strenger als die Sportart-Regel v6 (die bei 27 % der juengsten Pumpfoil-Sessions „Wind" sagt): nur
# schnell UND lange Laeufe. Gemessen 19.10.2026: Lauftempo-Median >= 19 km/h und Lauf-Median >= 60 s
# trifft 2,1 % der Pumpfoil-Sessions (16 Fahrer) und 72 % der vom Menschen als Wind eingeordneten.
WIND_HINWEIS_KMH = 19.0
WIND_HINWEIS_DAUER_S = 60.0
WIND_HINWEIS_BREMSE = 5    # so oft weggeklickt -> keine Hinweise mehr fuer diesen Fahrer
WIND_HINWEIS_GRUPPEN = ("pump", "paddel")


def _wind_vorschlag(s: models.Session) -> dict | None:
    """Hinweis „sieht nach einer Wind-Session aus" (Jan, 19.10.2026: „Hinweis anbieten und wegklickbar
    ohne zu akzeptieren"). Bewusst NICHT automatisch umstellen: die Regel (analysis/sportregel.py) kennt
    nur „Wind", nicht Wing/Kite/Parawing, und schlaegt bei schnellen Pumpfoilern auch mal falsch an.
    Nur wenn die Regel Wind sagt, gespeichert etwas anderes steht, kein Mensch die Sportart gewaehlt hat
    und der Besitzer den Hinweis fuer diese Session nicht weggeklickt hat."""
    try:
        # Nur wo Fremdkraft NICHT dazugehoert (Muskelkraft: pump, paddel). Schnee (Hang), Motor, Welle und Wind
        # selbst haben sie immer — dort waere der Hinweis falsch (Jan 05.12.2026, Snowboard im Skiurlaub).
        if sportprofil.profil(s.sport_class)["gruppe"] not in WIND_HINWEIS_GRUPPEN:
            return None
        if (getattr(s, "sport_source", None) or "default") in ("owner", "admin"):
            return None
        if (getattr(s, "data_quality", None) or "ok") != "ok" or getattr(s, "needs_classification", False):
            return None   # „Sportart klaeren" fragt dort schon — keine zweite Frage darunter
        res = getattr(s, "result", None)
        m = (json.loads(res.metrics_json) or {}).get("sportregel") if res and res.metrics_json else None
        if not m:
            return None
        if (m.get("tempo_med") or 0) < WIND_HINWEIS_KMH or (m.get("dauer_med") or 0) < WIND_HINWEIS_DAUER_S:
            return None
        einst = json.loads(s.user.settings_json) if s.user and s.user.settings_json else {}
        weg = einst.get("wind_hinweis_weg") or []
        if s.id in weg or len(weg) >= WIND_HINWEIS_BREMSE:
            return None
        from ..sportarten import GRUPPE as _GR
        wind = [sp for sp, g in _GR.items() if g == "wind"]   # aus der zentralen Liste (25.10.2026)
        vorne = [x for x in [einst.get("default_sport_class")] + list(einst.get("my_sports") or []) if x in wind]
        reihe = list(dict.fromkeys(vorne + wind))
        return {"sportarten": reihe, "regel": m}
    except (ValueError, TypeError, AttributeError):
        return None


def _sport_auto(s: models.Session) -> dict | None:
    """Begründung der automatischen Sportart-Erkennung — nur, solange sie auch gilt.

    Sobald ein Mensch geurteilt hat (`sport_source` = owner/admin), ist die Frage beantwortet und
    der Hinweis verschwindet; gespeichert bleibt er trotzdem (Historie, Admin-Sicht)."""
    if (getattr(s, "sport_source", None) or "default") != "auto":
        return None
    try:
        return json.loads(s.sport_auto_json) if s.sport_auto_json else None
    except (ValueError, TypeError):
        return None


def _flag_count(s: models.Session) -> int:
    """Wie viele Nutzer haben „sieht nicht nach Pumpfoil aus" gemeldet? Nur die ZAHL verlässt den
    Server Richtung Besitzer — wer gemeldet hat, sieht ausschließlich der Admin."""
    db = object_session(s)
    if db is None:
        return 0
    try:
        return int(db.query(func.count(models.SessionFlag.id)).filter_by(session_id=s.id).scalar() or 0)
    except Exception:  # noqa: BLE001 – alte DB ohne Tabelle darf die Ausgabe nicht brechen
        return 0


def _gewicht_verborgen(s: models.Session) -> bool:
    """Hat der Besitzer sein Gewicht fuer andere verborgen (Profil, Opt-out)?"""
    u = getattr(s, "user", None)
    try:
        return bool((json.loads(u.settings_json) or {}).get("weight_hidden")) if u and u.settings_json else False
    except ValueError:
        return False


def _owner_weight_kg(s: models.Session, owned: bool = True) -> int | None:
    """Fahrergewicht dieser Session (kg): das der Session (Schnappschuss/je Session gesetzt), sonst
    das Profil des Besitzers, sonst None. Hat der Besitzer es verborgen, bekommen ANDERE None —
    ihre Leistungsanzeige rechnet dann mit dem Standardwert (Jan, 06.10.2026).

    Die theoretische Leistung haengt quadratisch davon ab. Ohne diese Zahl rechnet jeder
    Betrachter mit seinem EIGENEN Gewicht und der oeffentliche Teilen-Link (kein Login) mit dem
    Standardwert — dieselbe Session zeigte deshalb 227 W bzw. 243 W (Meldung 27.08.).
    """
    if not owned and _gewicht_verborgen(s):
        return None
    if getattr(s, "rider_weight_kg", None):
        return int(s.rider_weight_kg)
    u = getattr(s, "user", None)
    if u is None or not getattr(u, "settings_json", None):
        return None
    try:
        w = (json.loads(u.settings_json) or {}).get("weight_kg")
    except ValueError:
        return None
    try:
        w = int(round(float(w)))
    except (TypeError, ValueError):
        return None
    return w if 20 <= w <= 300 else None


def _data_version(s, zv: bool) -> int | None:
    t = getattr(s, "updated_at", None) or s.created_at
    dv = int(t.timestamp()) if t else None
    return zeitverbergen.stempel(dv) if zv else dv   # R2-G2: Auswertungszeit verraet das Fahrtende


def _perf_frist(s) -> str | None:
    """Zu spaet fuers Performance-Board? Nur, wo das Board ueberhaupt gilt (Sportart, Zeitraum)."""
    from .community import PERF_AB, PERF_SPORTARTEN
    if (s.sport_class or "pumpfoil") not in PERF_SPORTARTEN[-1].split("+") or s.started_at is None:
        return None
    start = s.started_at if s.started_at.tzinfo else s.started_at.replace(tzinfo=timezone.utc)
    return perf_frist.stand(s) if start >= PERF_AB else None


_VERKNUEPFUNG = ("suunto-", "polar-", "coros-", "strava-")


def _aufnahme_art(uuid: str | None) -> tuple[str, str | None]:
    """Art einer Aufnahme aus ihrer Kennung -> (art, quelle): garmin | verknuepfung (+Dienst) | datei | zusammengefuehrt |
    app (eigene Aufnahme unserer Apps, Uhr oder Handy)."""
    u = uuid or ""
    if u.startswith("garmin-"):
        return "garmin", None
    for p in _VERKNUEPFUNG:
        if u.startswith(p):
            return "verknuepfung", p[:-1].capitalize()
    if u.startswith(("fit-", "imp-")):
        return "datei", None
    if u.startswith("merge-"):
        return "zusammengefuehrt", None
    if u.startswith("split-"):
        return "geteilt", None
    return "app", None


def _aufnahmen(db: Session, s: models.Session, out) -> list[dict] | None:
    """Alle Aufnahmen dieser Fahrt: die sichtbare und die darin aufgegangenen (merged_into). None bei nur einer."""
    quellen = (db.query(models.Session).filter(models.Session.merged_into == s.id)
               .order_by(models.Session.started_at, models.Session.id).all())
    if not quellen:
        return None
    from ..federation.nennung import geraete_abzeichen
    from .. import garmin_teilbar as _gt
    alle = [s, *quellen]
    geraete = geraete_abzeichen(db, alle)
    gv = getattr(out, "garmin_varianten", None) or {}
    angezeigt = gv.get("app") if gv.get("aktiv") == "app" else s.id
    if gv:
        netz = gv["app"] if gv.get("netz") == "app" else s.id
    else:
        netz = s.id if (not _gt.an() or _gt.teilbar(db, s) is not None) else None
    aus = []
    for x in alle:
        art, quelle = _aufnahme_art(x.session_uuid)
        aus.append({"id": x.id, "art": art, "quelle": quelle, "geraet": geraete.get(x.id),
                    "angezeigt": x.id == angezeigt, "netz": x.id == netz})
    return aus


def _garmin_varianten(db: Session, s: models.Session, out, quelle: str | None, owned: bool, ort_echt) -> None:
    """Session aus Garmin Connect, in der unsere eigene Aufnahme derselben Fahrt steckt (09.12.2026, app/garmin_teilbar.py):
    beide Fassungen sind gerechnet. Jan: „wenn es hier wirklich unterschiede gibt einen umschalter in den session-details
    garmin connect / pumpfoil app". `?quelle=app` -> Auswertung (und Zeitachse) der eigenen Aufnahme; alles andere
    (Likes, Fotos, Ausruestung, Einordnung) bleibt die der sichtbaren Session."""
    from ..teams import _events_netz as events_netz
    from .. import garmin_teilbar as _gt
    if not (s.session_uuid or "").startswith(_gt.PRAEFIX_GARMIN):
        return
    e = _gt.eigene_aufnahme(db, s)
    if e is None:
        return
    a_g = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    a_e = db.query(models.AnalysisResult).filter_by(session_id=e.id).first()
    if a_g is None or a_e is None:
        return
    d_g, d_e = float(a_g.foiling_distance_m or 0), float(a_e.foiling_distance_m or 0)
    unterschied = (a_g.num_runs or 0) != (a_e.num_runs or 0) or abs(d_g - d_e) > 0.02 * max(d_g, d_e, 1.0)
    aktiv = "app" if quelle == "app" else "garmin"
    out.garmin_varianten = {"garmin": s.id, "app": e.id, "netz": "app" if _gt.an() and events_netz() else "garmin", "aktiv": aktiv,
                            "unterschied": bool(unterschied)}
    if aktiv == "app":
        # „Ort verbergen" haengt an der SICHTBAREN Session: `e` ist eingegliedert und hat ihre eigene (alte) Einstellung — ohne
        # das kam ueber ?quelle=app die echte Spur heraus (Security-Review 22.12.2026).
        o_e = _session_out(e, with_analysis=True, owned=owned, ort_echt=ort_echt, ort_wie=s)
        for feld in ("analysis", "started_at", "ended_at", "duration_ms", "trim_start_ms", "trim_end_ms", "accel_hz"):
            if hasattr(o_e, feld) and hasattr(out, feld):
                setattr(out, feld, getattr(o_e, feld))
        for feld in ("pauses", "pausen"):
            if hasattr(o_e, feld) and hasattr(out, feld):
                setattr(out, feld, getattr(o_e, feld))


def _session_out(s: models.Session, with_analysis: bool, slim: bool = False, owned: bool = True,
                 owner_name: str | None = None, owner_avatar_url: str | None = None,
                 sens: str | None = None, video_url: str | None = None, ort_echt: bool | None = None,
                 ort_wie: models.Session | None = None) -> SessionOut:
    """`ort_wie`: „Ort verbergen" nach dieser Session entscheiden statt nach `s` (_garmin_varianten)."""
    # Echter Ort trotz Ort verbergen: Besitzer (owned) immer, Freunde nur, wenn der Aufrufer es sagt (Jan 18.11.2026).
    if ort_echt is None:
        ort_echt = owned
    _os = ort_wie if ort_wie is not None else s
    # „Uhrzeit verbergen" (17.11.2026, app/zeitverbergen.py): fuer ANDERE auf 12:00 Ortszeit des Tages geschoben, Dauer
    # bleibt; der Besitzer (owned) sieht immer die echte Zeit. Ortszeit wie unten in `tz`.
    _zv = (not owned) and zeitverbergen.profil_verbirgt(getattr(s, "user", None))
    _zd = (zeitverbergen.verschiebung(s.started_at, ortverbergen.ort_fuer_ausgabe(
        _ort_verborgen(_os, ort_echt), s.place_name, s.place_lat, s.place_lon)[1]) if _zv else timedelta(0))
    return SessionOut(
        id=s.id,
        owner_id=s.user_id,
        session_uuid=(zeitverbergen.kennung(s.session_uuid) if _zv else s.session_uuid),
        sport=s.sport,
        # Nur in der Einzelansicht (slim=True sind die Listen — dort gibt es keine
        # Leistungsanzeige, und ein Profil-Lookup je Zeile waere ein N+1).
        owner_weight_kg=None if slim else _owner_weight_kg(s, owned),
        # Menschliche Klassifikation — in JEDER Ausgabe dabei, damit die Session-Karten sie zeigen
        # können (Jan: „klassifikation dann auch in den session cards mit anzeigen"). `flag_count`
        # und `appeal_text` nur für Besitzer/Admin: die Melder bleiben für den Betroffenen anonym,
        # aber wie viele es sind, darf er wissen.
        sport_class=getattr(s, "sport_class", None) or "pumpfoil",
        sport_profil=sportprofil.profil(getattr(s, "sport_class", None)),
        data_quality=getattr(s, "data_quality", None) or "ok",
        perf_frist=_perf_frist(s),
        sport_source=getattr(s, "sport_source", None) or "default",
        needs_classification=bool(getattr(s, "needs_classification", False)),
        sport_auto=(_sport_auto(s) if owned else None),
        wind_vorschlag=(_wind_vorschlag(s) if (owned and not slim) else None),
        flag_count=(_flag_count(s) if owned else 0),
        appeal_text=(s.appeal_text if owned else None),
        started_at=s.started_at + _zd,
        ended_at=zeitverbergen.schieben(_list_ended_at(s), _zd),
        zeit_verborgen=_zv,
        status=s.status,
        # Wo das Geraet war. Die Lage-Ansicht (Pitch/Roll/Gierrate) haengt daran: nur „board"
        # misst das Brett, am Koerper misst es den Fahrer.
        placement=s.placement,
        placement_quelle=getattr(s, "placement_quelle", None),
        attitude_rot_deg=s.attitude_rot_deg,
        trim_start_ms=s.trim_start_ms,
        trim_end_ms=s.trim_end_ms,
        # Laenge der Sample-Achse (aktive Zeit) und die Pausen dazu. Beides braucht die UI, um
        # Session-ms von Wanduhr-Zeit zu unterscheiden — `ended_at` ist ab jetzt Wanduhr und als
        # Achsenlaenge FALSCH, sobald pausiert wurde (s. app/clockmap.py).
        duration_ms=None if slim else _achsen_laenge_ms(s),   # liest den letzten Chunk -> kein N+1 in Listen
        pause_windows=[[t, d] for t, d in _pausen(s)],
        excluded_ranges=[[a, b] for a, b in excluded_windows(s)],
        fremdkraft_keep=_fremdkraft_keep(s),
        data_version=_data_version(s, _zv),
        owned=owned,
        owner_name=owner_name,
        owner_avatar_url=owner_avatar_url,
        # ORT VERBERGEN: statt des echten Spots der Platzhalter. Kein Gewaessername (der waere
        # ein Hinweis) und keine Spot-ID (sonst haengt die Aufnahme weiter an der echten
        # Spot-Seite). Das Abzeichen „Position verborgen" setzt die Oberflaeche aus `ort_verborgen`.
        place_name=(ortverbergen.NEMO_NAME if _ort_verborgen(_os, ort_echt) else (s.place_name or None)),
        place_water=(None if _ort_verborgen(_os, ort_echt) else (s.place_water or None)),
        spot_id=(None if _ort_verborgen(_os, ort_echt) else s.spot_id),
        # Die EINSTELLUNG (fuer andere verborgen), nicht ob DIESE Antwort versetzt ist — der Besitzer sieht seinen
        # echten Ort und trotzdem das Abzeichen „fuer andere verborgen".
        ort_verborgen=_ort_fuer_andere_verborgen(s),
        ort_sichtbarkeit=s.ort_sichtbarkeit,
        # Ortszeit des Spots — Clients formatieren damit; bei „Ort verbergen" UTC (Ortszeit = Ortsangabe).
        tz=ortverbergen.ort_fuer_ausgabe(_ort_verborgen(_os, ort_echt), s.place_name, s.place_lat, s.place_lon)[1],
        caption=s.caption or None,
        youtube_url=s.youtube_url or None,
        # Erstes Video EGAL welcher Plattform (IG/TikTok/YouTube) — nur für anzeige-fähige
        # Clients gesetzt (Aufrufer gated); Listen-Karte zeigt damit den passenden Indikator.
        video_url=video_url,
        track_preview=(s.result.track_preview if s.result else None),
        # Upload-Fortschritt nur im Zwischenzustand (recording/live) — sonst kein N+1 auf s.chunks.
        upload_received=(len(s.chunks) if s.status in ("recording", "live") else None),
        upload_total=((s.expected_chunks or s.total_chunks) if s.status in ("recording", "live") else None),
        foil_id=s.foil_id,
        # Persönlicher Preset-Overlay in ALLEN eigenen Ansichten (Liste + Detail): Läufe/Foil-Zeit/
        # -Distanz aus dem gecachten Preset. `sens` wird vom Aufrufer durchgereicht (Liste: direkt
        # aus dem Nutzer -> kein N+1); sonst aus s.user (Detail-Einzelaufruf). Community = "normal".
        analysis=_analysis_out(
            s.result, slim=slim,
            sens=((sens if sens is not None else (s.user.foil_sensitivity or "normal") if (owned and s.user) else "normal")
                  if (with_analysis and owned) else "normal"),
            session=s,
            ort_verbergen=_ort_verborgen(_os, ort_echt),
        ) if with_analysis else None,
    )


def _equipment_beim_anlegen(user, sport, werte: dict) -> dict:
    from ..equipment_sport import beim_anlegen
    return beim_anlegen(user, sport, werte)


def _user_default_foil_id(user: models.User | None) -> int | None:
    """Standard-Foil aus den Nutzer-Einstellungen (settings_json.foil_id)."""
    if user and user.settings_json:
        try:
            return (json.loads(user.settings_json) or {}).get("foil_id")
        except ValueError:
            return None
    return None


def _resolve_foil(db: Session, s: models.Session) -> dict | None:
    """Foil für die Anzeige: explizites Session-Foil, sonst Standard-Foil des Besitzers."""
    fid = s.foil_id
    if fid is None and s.user and s.user.settings_json:
        try:
            fid = (json.loads(s.user.settings_json) or {}).get("foil_id")
        except ValueError:
            fid = None
    if not fid:
        return None
    f = db.get(models.Foil, fid)
    if f is None:
        return None
    ar = round((f.span_cm ** 2) / f.area_cm2, 2) if f.area_cm2 else None
    return {
        "id": f.id, "brand": f.brand, "model": f.model, "size": f.size,
        "span_cm": f.span_cm, "area_cm2": f.area_cm2,
        # 0 = unbekannt. In der DB darf die Dicke NULL sein (echte Luecke, s. models.Foil),
        # auf der Leitung bleibt es 0 — dieselbe Konvention wie bei span/area, und die
        # ausgelieferten Apps dekodieren `null` in diesem Feld NICHT (Android: Double mit
        # Default, iOS: nicht-optionales Double -> beide wuerfen beim Parsen).
        "thickness_mm": f.thickness_mm or 0,
        "thickness_estimated": bool(f.thickness_estimated),
        "aspect_ratio": ar, "is_default": s.foil_id is None,
    }


def _resolve_setup(db: Session, s: models.Session, owned: bool = True) -> dict | None:
    """Restliches Setup für die Anzeige: Stab/Mast/Shim/Board der Session, sonst der Standard
    des Besitzers (settings_json). Je Komponente `*_is_default`, damit die UI „geerbt" zeigen
    kann. None, wenn nichts gesetzt ist (dann blendet die UI den Block aus).

    Seit 16.10.2026 erben Stab/Mast/Shim/Board NICHT mehr: neu angelegte Sessions bekommen den
    Standard seit 10.09. als Schnappschuss (`app/setup_snapshot.py`); eine Session ohne Angabe
    bleibt leer. Vorher zeigten alle alten Sessions den HEUTIGEN Favoriten (Nutzer-Feedback: zwei
    Boards, ein Favorit, und die ganze Historie stand auf dem Favoriten). Nur das Gewicht erbt
    weiter (`_owner_weight_kg`) — es ist keine Ausruestung, und die Leistung rechnet damit."""
    st: dict = {}
    if s.user and s.user.settings_json:
        try:
            st = json.loads(s.user.settings_json) or {}
        except ValueError:
            st = {}
    out: dict = {}
    stab_id = s.stab_id
    if stab_id:
        stab = db.get(models.Stab, int(stab_id))
        if stab is not None:
            # Nur die Bezeichnung — Maße pflegen wir bei Stabs nicht (nichts rechnet damit).
            out["stab"] = {
                "id": stab.id, "brand": stab.brand, "model": stab.model, "size": stab.size,
                "is_default": s.stab_id is None,
            }
    mast = s.mast_len_cm
    if mast:
        out["mast_len_cm"] = int(mast)
        out["mast_is_default"] = s.mast_len_cm is None
    shim = s.shim_deg
    if shim is not None:   # 0° ist ein gültiger Wert
        out["shim_deg"] = round(float(shim), 1)
        out["shim_is_default"] = s.shim_deg is None
    board_id = s.board_id
    if board_id:
        b = db.get(models.Board, int(board_id))
        if b is not None:
            out["board"] = {
                "id": b.id, "name": b.name, "volume_l": b.volume_l, "length_cm": b.length_cm,
                "is_default": s.board_id is None,
            }
    # Weitere Ausruestung (Wing, Kite, Segel …, 28.11.2026, api/ausruestung.py)
    from .ausruestung import fuer_session
    ausr = fuer_session(db, s)
    if ausr:
        out["ausruestung"] = ausr
    # Fahrergewicht (06.10.2026) — fuer andere nur, wenn der Besitzer es nicht verborgen hat.
    w = _owner_weight_kg(s, owned)
    if w:
        out["weight_kg"] = w
        out["weight_is_default"] = s.rider_weight_kg is None
    return out or None


def _sport_cond(sport: str | None):
    """Sportart-Bedingung fuer EIGENE Sessions — dieselbe Lesart wie `_community` im Community-Feed:
    „pumpfoil" nimmt Altbestaende mit NULL mit, jede andere Sportart muss ausdruecklich gesetzt
    sein, „all"/leer schraenkt nicht ein. Nutzerwunsch 27.09.2026 („filter sessions … for
    Wakethief"); Default bleibt „alle" (Jan)."""
    if not sport or sport == "all":
        return None
    if sport == "pumpfoil":
        return or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil")
    return models.Session.sport_class == sport


# Von einem MENSCHEN einer anderen Sportart zugeordnet (Besitzer oder Admin) — eine gueltige
# Aufnahme dieser Sportart, kein Ausschuss, auch wenn die Pumpfoil-Erkennung darin keine Laeufe
# findet (Jan, 14.10.2026: „das waere imho ein bug … 'alle loeschen' sollte nur gelten fuer laeufe
# ohne zuordnung"). Damals 876 Sessions, v. a. Wingfoil/Kite, die ein Admin eingeordnet hatte, dazu
# Indoor-Aufnahmen ohne GPS. Import-Voreinstellungen („default"/„file") und die automatische
# Einordnung („auto") zaehlen NICHT — die 4.9k importierten Spaziergaenge bleiben aussortiert.
_MENSCH_QUELLEN = ("owner", "admin")


def _menschlich_zugeordnet():
    S = models.Session
    return and_(S.sport_source.in_(_MENSCH_QUELLEN), S.sport_class.isnot(None),
                S.sport_class != "pumpfoil")


def _in_liste_cond(user):
    """Bedingung „steht in der normalen Liste" (Gegenteil: „Aussortiert") — EINE Definition fuer
    Liste, Monate, Vor/Zurueck und „alle aussortierten loeschen". Liefert (Bedingung, braucht_join):
    mit persoenlicher Empfindlichkeit zaehlen auch Laeufe aus dem gecachten Preset, dafuer muss der
    Aufrufer AnalysisResult outer-joinen. Ohne NULL-Faelle: jeder Teil ist echt wahr/falsch, damit
    `not_()` nichts verschluckt."""
    S = models.Session
    teile = [S.is_pumpfoil.is_(True), _menschlich_zugeordnet(),
             func.coalesce(S.sport_class, "pumpfoil").in_(sorted(TRAINING)),    # Seilspringen ist nie „Foilen", aber gewollt
             func.coalesce(S.data_quality, "ok") == DQ_BETREIBER]    # eigene Messung des Betreibers: normale Liste
    sens = (user.foil_sensitivity or "normal")
    if sens != "normal":
        teile.append(func.coalesce(cast(func.jsonb_extract_path_text(
            cast(models.AnalysisResult.sensitivity_json, JSONB), sens, "num_runs"), Integer), 0) > 0)
        return or_(*teile), True
    return or_(*teile), False


def _apply_pump_filter(q, user, filter: str):
    """Filtert eine Session-Query auf die normale Liste ('pump') bzw. Aussortierte ('other'),
    s. `_in_liste_cond`. Fügt bei Bedarf einen Outer-Join auf AnalysisResult hinzu (Aufrufer darf
    danach KEIN zweites Mal joinen)."""
    cond, join = _in_liste_cond(user)
    if join:
        q = q.outerjoin(models.AnalysisResult, models.AnalysisResult.session_id == models.Session.id)
    return q.filter(cond if filter != "other" else not_(cond)), join


def _owned(db, user, session_id) -> models.Session:
    s = db.get(models.Session, session_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return s


def _readable(db, session_id, viewer: models.User | None = None) -> models.Session:
    """Lesezugriff für jeden eingeloggten Nutzer (Community-Ansicht, read-only).

    Dieselben Riegel wie der Feed (`community._community`, Security-Review 29.10.2026): Aufnahmen
    gesperrter oder versteckter Konten und gemeldete (`flagged`) Aufnahmen waren per fortlaufender ID
    weiter lesbar. Besitzer und Admins sehen sie weiterhin."""
    s = db.get(models.Session, session_id)
    if s is None or s.deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if viewer is not None and viewer.id == s.user_id:
        return s
    # Eigene Sperre gilt auch fuer Admins (06.12.2026, „admin-ausnahmen machen wir glaube nicht"); Admins selbst sind
    # nicht blockierbar (blocks.ids_fuer), Moderation bleibt also moeglich.
    if viewer is not None:
        from .. import blocks
        if s.user_id in blocks.ids_fuer(db, viewer):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if viewer is not None and viewer.is_admin:
        return s
    besitzer = s.user
    if s.flagged or (besitzer is not None and (besitzer.blocked or besitzer.hidden)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    # 06.12.2026 „blockieren soll alles, auch rueckwirkend, vom blockierte user blockieren": besteht zwischen Betrachter
    # und Besitzer eine Sperre (beide Richtungen), gibt es die Session fuer ihn nicht — wie jede andere unlesbare.
    if viewer is not None:
        from .. import blocks
        if s.user_id in blocks.ids_fuer(db, viewer):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return s


# FIT-Sport-Strings, die als Wassersport gelten (für water_only-Bulk-Import).
_WATER_SPORTS = {
    "surfing", "windsurfing", "kitesurfing", "wakeboarding", "wakesurfing",
    "sailing", "stand_up_paddleboarding", "paddling", "rowing", "kayaking",
    "open_water", "water_skiing", "foiling", "pumpfoil",
}


def import_parsed_session(db, user, raw: bytes, parsed: dict, *, src_label: str, uuid_prefix: str,
                          filename: str | None = None, sport_override: str | None = None,
                          von_hand: bool = False, ausser_id: int | None = None):
    """Geparsten Track (aus FIT/TCX/GPX) als Session anlegen: Dup-Check (Hash ODER Startzeit,
    pro Nutzer, idempotent) -> Session + Rohdaten -> analysieren. Wiederverwendet von /upload-fit
    UND vom Polar-Import. Rückgabe: Session (neu oder bestehend) oder None (bewusst gelöscht).

    von_hand=True (nur /upload-fit): eine geloeschte Session sperrt den Import NICHT. Jan, 01.11.2026,
    nach einem Nutzer, der seine Datei hochlud, die Session loeschte und sie dann nicht wieder hochladen
    konnte: „wer eine fit hochlaedt die schon da war soll die geloeschte ignorieren / ueberschreiben /
    automatisch restoren wenn die wirklich identisch ist ohne rueckfrage". Gleiche Datei (Hash) -> die
    geloeschte wird zurueckgeholt; andere Datei mit derselben Startzeit (z. B. zugeschnitten) -> neu
    angelegt, die geloeschte bleibt geloescht. Die Kontoverknuepfungen behalten die Sperre: dort holt
    jeder Abgleich alles erneut, und eine geloeschte Fahrt soll nicht bei jedem Lauf wiederkommen."""
    import hashlib
    import logging

    samples = parsed["gps_samples"]
    started_at = parsed["started_at"]
    if parsed.get("abbruch"):
        # Die Datei war nur bis zu einer Stelle lesbar (abgebrochene Aufzeichnung, falsche
        # Pruefsumme, Muell hinter dem Ende). Wir importieren, was da ist — aber es steht im Log,
        # damit „die Session ist kuerzer als meine Fahrt" nachvollziehbar bleibt.
        logging.getLogger(__name__).warning(
            "Import %s (user %s): Datei nur teilweise lesbar, %d Punkte uebernommen — %s",
            src_label, user.id, len(samples), parsed["abbruch"])
    content_hash = hashlib.sha256(raw).hexdigest()
    treffer = (
        db.query(models.Session)
        .filter(
            models.Session.user_id == user.id,
            (models.Session.content_hash == content_hash)
            | (models.Session.started_at == started_at),
            # `ausser_id`: die duenne eigene Aufnahme derselben Fahrt (Garmin-Import, api/garmin.py) — sie startet auf
            # die Sekunde gleich und wuerde sonst als „schon da" zaehlen.
            *([models.Session.id != ausser_id] if ausser_id else []),
        )
        .order_by(models.Session.id)
        .all()
    )
    lebend = next((t for t in treffer if not t.deleted), None)
    if lebend is not None:
        return lebend
    if treffer and not von_hand:
        return None
    gleich = next((t for t in treffer if t.content_hash == content_hash), None)
    if gleich is not None:
        gleich.deleted = False
        db.commit()
        logging.getLogger(__name__).info("Import %s (user %s): geloeschte Session #%s per gleicher Datei zurueckgeholt",
                                         src_label, user.id, gleich.id)
        _spot_nachziehen(db, gleich)
        return gleich

    accel_bytes = parsed["accel_bytes"]
    accel_hz = parsed["accel_hz"] or 25
    session_uuid = uuid_prefix + uuid.uuid4().hex
    # Ohne GPS-Punkte (Suunto-Workout ohne Fix) traegt die Dauer aus den Record-Zeitstempeln.
    last_ms = samples[-1][0] if samples else int(parsed.get("dauer_ms") or 0)
    # Standard-Sportart des Nutzers auch beim Datei-Import anwenden (sonst wäre die Voreinstellung
    # nur für Uhr-Uploads da und der Import wäre die Ausnahme, die niemand erwartet).
    try:
        _dsc = (json.loads(user.settings_json or "{}") or {}).get("default_sport_class") or "pumpfoil"
    except ValueError:
        _dsc = "pumpfoil"
    # Die Datei schlaegt die Voreinstellung, wenn sie etwas nennt, das mit Foilen nichts zu tun
    # haben KANN. Die beiden Listen stehen auf Modulebene (KEIN_FOILEN / UNKLAR_WASSER) —
    # dieselbe Definition nutzt `scripts/suunto-nachholen-vormerken.py`, damit eine Nachholaktion
    # genau die Sportarten meidet, die sofort als Pumpfoil zaehlen wuerden.
    _datei_sport = (parsed.get("sport") or "").lower()
    if _datei_sport in KEIN_FOILEN:
        _dsc = "other"
    # Der Zwischenfall: ein WASSERsport, der weder fuer noch gegen Foilen spricht. Hier wird
    # nicht geraten, sondern gefragt — `needs_classification` haengt ein Abzeichen an die
    # Session, weist auf der Startseite darauf hin und haelt sie so lange aus JEDER Auswertung
    # heraus (Jan, 05.09.: „needs classification find ich gut wenns nicht eindeutig ist").
    _unklar = _datei_sport in UNKLAR_WASSER and _dsc == "pumpfoil"
    # Vom Nutzer zugeordneter Modus (Suunto, 19.10.2026: settings.suunto_sport_je_modus) schlaegt
    # beides — er hat fuer genau diesen Modus gesagt, was er dort faehrt.
    _quelle = None
    if sport_override in SPORTS:
        _dsc, _unklar, _quelle = sport_override, False, "owner"
    s = models.Session(
        session_uuid=session_uuid,
        user_id=user.id,
        content_hash=content_hash,
        sport=parsed["sport"],
        sport_class=(_dsc if _dsc in SPORTS else "pumpfoil"),
        needs_classification=_unklar,
        **({"sport_source": _quelle} if _quelle else {}),
        started_at=started_at,
        ended_at=started_at + _ms(last_ms),
        gps_hz=1,
        accel_hz=accel_hz,
        # Garmin Connect: auf die Skala unserer Garmin-App (fitimport.GARMIN_APP_SKALA, 13.11.2026). Andere Importe
        # (FIT-Upload, Suunto, COROS, Polar …) bleiben bei 2048 — die Frage stellt sich dort erst mit einer Neu-Eichung.
        **({"accel_scale": GARMIN_APP_SKALA} if uuid_prefix == "garmin-" else {}),
        # Uhrname aus der Datei (fitimport `geraet_name`, z. B. Suunto), Garmin setzt ihn spaeter aus dem Push.
        **({"device_model": parsed["geraet_name"]} if parsed.get("geraet_name") else {}),
        status="complete",
        total_chunks=1,
        # Standard-Foil + Stab/Board/Mast/Shim fest zuordnen (s. setup_snapshot), angepasst an die
        # Sportart (Equipment je Sportart, 19.10.2026).
        **_equipment_beim_anlegen(user, (_dsc if _dsc in SPORTS else "pumpfoil"),
                                  {"foil_id": _user_default_foil_id(user), **standard_setup(db, user)}),
    )
    db.add(s)
    db.commit()
    db.refresh(s)

    storage.write_meta(session_uuid, {
        "session_uuid": session_uuid,
        "started_at": started_at,
        "sport": parsed["sport"],
        "gps_hz": 1,
        "accel_hz": accel_hz,
        "accel_scale": s.accel_scale,
        "source": src_label,
    })
    storage.save_gps_chunk(session_uuid, 0, samples)
    if parsed.get("accel_chunks"):
        # Bloecke mit echter Startzeit (GPX mit Zeitstempel je Wert, s. tcximport) -> exakte Achse.
        for i, (t0_ms, roh) in enumerate(parsed["accel_chunks"]):
            storage.save_accel_raw(session_uuid, i, roh, t0_ms=t0_ms)
    elif accel_bytes:
        storage.save_accel_raw(session_uuid, 0, accel_bytes)
    if parsed.get("gyro_bytes"):
        # Drehrate aus der FIT (gyroscope_data, 05.11.2026) — eigener Kanal wie bei den Uhren-Uploads.
        storage.save_gyro_chunk(session_uuid, 0, base64.b64encode(parsed["gyro_bytes"]).decode())
    # Originaldatei unveraendert danebenlegen: ohne sie liesse sich eine importierte Session nach
    # einem Backup-Ruecklauf nicht wiederherstellen (Jan, 07.08.). Kostet ein paar hundert kB und
    # wandert ueber data/ automatisch in die Backup-Kette.
    storage.save_original_upload(session_uuid, raw, filename)
    foil = parsed.get("foil_status") or []
    if any(v is not None for v in foil):
        storage.save_foil_status(session_uuid, foil)
    if parsed.get("uhr_takt"):
        storage.save_uhr_takt(session_uuid, parsed["uhr_takt"])
    if parsed.get("hoehe"):
        storage.save_hoehe(session_uuid, parsed["hoehe"])   # Hoehenmeter Ski/Snowboard (05.12.2026)

    run_analysis(db, s)

    _spot_nachziehen(db, s)
    if maybe_auto_trim(db, s):  # Heimfahrt o.ä. vor/nach der Session wegschneiden
        run_analysis(db, s)
        _spot_nachziehen(db, s)
    db.refresh(s)
    from ..doppelaufnahme import markieren   # Ski/Snowboard mit Uhr + Handy gleichzeitig (05.12.2026)
    markieren(db, s, ausser=ausser_id)
    from ..notify import notify_session_analyzed
    notify_session_analyzed(db, s)
    # Ort + Spot sofort bestimmen (Import-Pfad: FIT/TCX/GPX-Upload, Polar & Co.). Vorher hing das
    # allein am Oeffnen der Detailansicht — 280 der 661 ortslosen Sessions kamen aus genau diesem
    # Weg (s. Kommentar in ingest._analyze_in_background). Synchron ist hier vertretbar: der
    # Import wartet ohnehin auf die Analyse, und ohne Ort waere die Session halb fertig.
    # Federation (Knoten, Jan 19.11.2026: „nachgeliefert, aber nicht den ganzen prozess ausbremsen"): Ort/Spot im
    # Hintergrund statt synchron — auf Knoten ohne Overpass/Nominatim hing der Upload sonst bis ~170 s (Lauf 10).
    # Begrenzt auf EINEN Arbeiter (Lauf 10: ein Faden je Session hielt je eine DB-Verbindung, waehrend er auf Overpass
    # wartete -> QueuePool voll bei 200 Uploads). Warteschlange statt Faden-Flut.
    _geocode_arbeiter().submit(_geocode_place, s.id)
    # Wind-Sportart: Wind am Spot holen und cachen — in einem Faden, der Import wartet nicht darauf.
    import threading
    from ..sessionwind import vorholen
    threading.Thread(target=vorholen, args=(s.id,), daemon=True).start()
    return s


@router.post("/upload-fit")
async def upload_fit(
    file: UploadFile = File(...),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    min_start: str | None = None,
    water_only: bool = False,
    rueckfrage: bool = False,
    ersetzen: int | None = None,
):
    """Vorhandene Garmin-FIT-Datei importieren: GPS+Puss parsen, als Session anlegen,
    Rohdaten speichern und analysieren. (Beschleunigung ist in Standard-FITs nicht enthalten.)

    Bulk-Import-Filter (optional): min_start='YYYY-MM-DD' überspringt ältere, water_only=true
    überspringt Nicht-Wassersport. Übersprungen -> {"skipped": grund} statt Session."""
    data = await file.read(MAX_FIT_BYTES + 1)  # nie mehr als die Grenze + 1 Byte in den Speicher (Security-Review 29.10.2026)
    if len(data) == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty file")
    if len(data) > MAX_FIT_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
    # Entpacken, Parsen, Import und Analyse sind synchron und dauern Sekunden. Im Event-Loop legten sie den
    # ganzen Worker lahm (11.11.2026: ein Federation-Knoten mit einem Worker beantwortete waehrend eines
    # Uploads keine Anfrage mehr, der Partner brach ab) -> im Threadpool, der Loop bleibt frei.
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_upload_fit_sync, data, file.filename, user, db, min_start, water_only,
                                   rueckfrage, ersetzen)


def _upload_fit_sync(data: bytes, filename: str | None, user: models.User, db: Session, min_start: str | None,
                     water_only: bool, rueckfrage: bool, ersetzen: int | None):
    """Der synchrone Teil von `upload_fit` (laeuft im Threadpool)."""
    # Gepackt? Dann zuerst entpacken; ab hier sieht alles die ungepackte Datei und ihren Namen.
    data, dateiname = _gzip_entpacken(data, filename)

    # Format erkennen: TCX/GPX (XML) vs. FIT/ZIP.
    name = (dateiname or "").lower()
    head = data.lstrip()[:5].lower()
    is_xml = name.endswith((".tcx", ".gpx")) or head.startswith(b"<?xml") or head.startswith(b"<")
    try:
        if is_xml:
            from ..tcximport import parse_track_bytes
            parsed = parse_track_bytes(data, dateiname)
            raw = data
            src_label = "gpx-upload" if name.endswith(".gpx") else "tcx-upload"
            uuid_prefix = "imp-"
        else:
            raw = _fit_bytes_from_upload(data, dateiname)
            parsed = parse_fit_bytes(raw)
            src_label = "fit-upload"
            uuid_prefix = "fit-"
    except ValueError as exc:
        # Auch hier aufheben: der Nutzer bekommt eine Fehlermeldung und laedt die Datei
        # erfahrungsgemaess nie wieder hoch. Mit der Kopie kann ein spaeterer Fix sie nachholen.
        storage.quarantaene_ablegen(data, quelle="upload", user_id=user.id,
                                    grund=str(exc), filename=dateiname)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    samples = parsed["gps_samples"]
    started_at = parsed["started_at"]
    if not samples or started_at is None:
        # Konkret werden, statt alles als „keine GPS-Daten" abzutun: eine Tagesaufzeichnung
        # (type=monitoring_b, Schritte/Stress) hat gar keine Aktivitäts-Records und ist ein völlig
        # anderer Fehler als eine Indoor-Aktivität ohne GPS. Ein Nutzer hat genau deshalb gedacht,
        # seine Dateien würden „nicht als FIT erkannt".
        ftype = str(parsed.get("fit_type") or "")
        nrec = int(parsed.get("record_count") or 0)
        # KEIN Fehler, sondern „übersprungen" — wie before_cutoff/not_water/deleted. Grund: der
        # Garmin-Gesamtexport (DI_CONNECT/DI-Connect-Fitness-Uploaded-Files) enthält ALLES, was die
        # Uhr hochgeladen hat, Aktivitäten und Tagesaufzeichnungen gemischt, am Dateinamen nicht
        # unterscheidbar. Wer den Ordner hochlädt, bekäme sonst Dutzende „fehlgeschlagen" gemeldet,
        # obwohl gar nichts kaputt ist. Der Grund wird mitgeliefert, damit die UI es erklären kann.
        if ftype.startswith("monitoring") or ftype in ("daily_monitoring", "sleep", "metrics"):
            return {"skipped": "not_activity", "fit_type": ftype,
                    "detail": "Tagesaufzeichnung der Uhr (Schritte/Stress/Schlaf), keine Aktivität"}
        if ftype and ftype != "activity":
            return {"skipped": "not_activity", "fit_type": ftype,
                    "detail": f"FIT-Datei vom Typ '{ftype}', keine Aktivität"}
        if nrec == 0:
            return {"skipped": "empty", "fit_type": ftype or "activity",
                    "detail": "keine Aufzeichnungspunkte (leere Aktivität)"}
        return {"skipped": "no_gps", "fit_type": ftype or "activity",
                "detail": "Aktivität ohne GPS-Punkte (z. B. Indoor aufgezeichnet)"}

    # Bulk-Filter VOR der Dup-Prüfung -> Skip-Entscheidung unabhängig vom Import-Stand.
    sport = parsed["sport"]
    if min_start:
        from datetime import datetime as _dt
        try:
            cut = _dt.fromisoformat(min_start)
        except ValueError:
            cut = None
        if cut and started_at.replace(tzinfo=None) < cut.replace(tzinfo=None):
            return {"skipped": "before_cutoff", "sport": sport, "started_at": started_at.isoformat()}
    if water_only and sport not in _WATER_SPORTS:
        return {"skipped": "not_water", "sport": sport, "started_at": started_at.isoformat()}

    # Andere Datei zu einer Fahrt, die noch da ist (gleiche Startzeit, anderer Inhalt — z. B. zugeschnitten)?
    # Bis 01.11.2026 landete sie STILL auf der vorhandenen Session: „200 OK", nichts geaendert. Ein Nutzer
    # loeschte daraufhin seine Session, um die neue Datei hineinzubekommen. Jetzt fragt die Seite nach
    # (`rueckfrage=1`, Web) und ersetzt mit `ersetzen=<id>`. Ohne `rueckfrage` bleibt es beim alten
    # Verhalten — die Apps rufen denselben Endpunkt und kennen die Rueckfrage (noch) nicht.
    import hashlib
    neu_hash = hashlib.sha256(raw).hexdigest()
    vorhanden = (
        db.query(models.Session)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                models.Session.started_at == started_at,
                or_(models.Session.content_hash.is_(None), models.Session.content_hash != neu_hash))
        .order_by(models.Session.id)
        .first()
    )
    if vorhanden is not None and not db.query(models.Session.id).filter(
            models.Session.user_id == user.id, models.Session.deleted.isnot(True),
            models.Session.content_hash == neu_hash).first():
        if ersetzen == vorhanden.id:
            _loeschen(db, vorhanden)
        elif rueckfrage:
            return {"skipped": "exists_different", "existing_id": vorhanden.id,
                    "sport": sport, "started_at": started_at.isoformat()}

    # FIT-Datei unserer App zu einer eigenen Aufnahme derselben Fahrt (09.11.2026, garmin.fit_zur_eigenen_aufnahme):
    # keine zweite Session — die bessere Aufnahme wird die Session, die andere bleibt gespeichert und verknuepft.
    if uuid_prefix == "fit-" and not db.query(models.Session.id).filter(
            models.Session.user_id == user.id, models.Session.deleted.isnot(True),
            models.Session.content_hash == neu_hash).first():
        from .garmin import fit_zur_eigenen_aufnahme
        verknuepft = fit_zur_eigenen_aufnahme(db, user, raw, parsed, dateiname)
        if verknuepft is not None:
            return _session_out(verknuepft, with_analysis=True)
    s = import_parsed_session(db, user, raw, parsed, src_label=src_label, uuid_prefix=uuid_prefix,
                              filename=dateiname, von_hand=True)
    if s is None:  # bewusst gelöschte Aktivität nicht wieder importieren (mit von_hand=True nicht mehr erreichbar)
        return {"skipped": "deleted", "sport": sport, "started_at": started_at.isoformat()}
    return _session_out(s, with_analysis=True)


def _month_bounds(month: str):
    """'YYYY-MM' -> (start, exclusive_end) als datetime (DB-agnostisch)."""
    from datetime import datetime

    y, m = (int(x) for x in month.split("-")[:2])
    start = datetime(y, m, 1)
    end = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
    return start, end


# Sortierung der eigenen Liste (Filter-Knopf, Nutzerwunsch 24.11.2026) — nur vorhandene Spalten, keine Rechnung.
_LISTEN_SORT = {
    "lauf_m": models.AnalysisResult.best_distance_m,
    "lauf_s": models.AnalysisResult.best_duration_s,
    "foil_m": models.AnalysisResult.foiling_distance_m,
    "foil_s": models.AnalysisResult.foiling_time_s,
    "tempo": models.AnalysisResult.max_speed_mps,
}


@router.get("", response_model=list[SessionOut])
def list_sessions(
    request: Request,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int | None = None,
    offset: int = 0,
    month: str | None = None,
    filter: str = "pump",
    accel_only: bool = False,
    foil_id: int | None = None,
    sport: str = "all",
    board: bool = False,
    sort: str = "neu",
) -> list[SessionOut]:
    """`sort` (Filter-Knopf, Nutzerwunsch 24.11.2026): neu (Standard) | alt | lauf_m (laengster Lauf) | lauf_s
    (laengste Laufzeit) | foil_m | foil_s | tempo; unbekannt = neu. Fehlende Werte ans Ende, gleiche nach Datum.
    Ohne limit: alle (für Gesamt-Stats/Nachbarnavigation). Mit limit/offset:
    seitenweise (Infinite-Scroll). Optionaler Monatsfilter 'YYYY-MM'.
    filter='pump' (Default): nur Pumpfoilen; 'other': nur Aussortierte (kein Pumpfoil).
    accel_only=True: nur Sessions mit präzisem Accel-/Modell-Lauf (sonst auch GPS-only)."""
    # slim-Liste: result eager mitladen, aber die großen TEXT-Blobs (Track/Segmente/
    # Accel) NICHT — sonst zieht jeder Listeneintrag den ganzen GPS-Track aus der DB.
    q = db.query(models.Session).options(
        joinedload(models.Session.result).defer(models.AnalysisResult.track_geojson)
        .defer(models.AnalysisResult.segments_json)
        .defer(models.AnalysisResult.accel_windows_json)
    ).filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True))
    # Genau ein Foil (Foil-Detailseite): welche meiner Sessions bin ich mit diesem Fluegel
    # gefahren. Nutzer-Vorschlag 04.09. („make the foil model clickable").
    if foil_id:
        q = q.filter(models.Session.foil_id == foil_id)
    # Nur Handy am Brett (Sessions-Seite, dritter Filter neben Accel/alle; s. community._brett).
    if board:
        q = q.filter(models.Session.placement == "board")
    if (sc := _sport_cond(sport)) is not None:
        q = q.filter(sc)
    # Persönliche Empfindlichkeit: für den Besitzer entscheidet sein Preset (gecacht in
    # sensitivity_json), ob eine Session als Pumpfoil zählt — nicht nur das globale is_pumpfoil.
    # So taucht z. B. eine Session, die erst mit „attempts" Läufe zeigt, auch in seiner Pump-Liste
    # auf. Global is_pumpfoil bleibt für Community/Rekorde.
    sens = (user.foil_sensitivity or "normal")
    cond, join = _in_liste_cond(user)
    sort_spalte = _LISTEN_SORT.get(sort)
    if accel_only or join or sort_spalte is not None:
        q = q.outerjoin(models.AnalysisResult, models.AnalysisResult.session_id == models.Session.id)
    q = q.filter(cond if filter != "other" else not_(cond))
    if accel_only:
        q = q.filter(models.AnalysisResult.detection == "model")
    if month:
        try:
            start, end = _month_bounds(month)
            q = q.filter(models.Session.started_at >= start, models.Session.started_at < end)
        except (ValueError, IndexError):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "month must be YYYY-MM")
    if sort == "alt":
        q = q.order_by(models.Session.started_at.asc(), models.Session.id.asc())
    elif sort_spalte is not None:
        q = q.order_by(sort_spalte.desc().nulls_last(), models.Session.started_at.desc(), models.Session.id.desc())
    else:
        q = q.order_by(models.Session.started_at.desc())
    if offset:
        q = q.offset(offset)
    if limit is not None:
        q = q.limit(limit)
    rows = q.all()
    outs = [_session_out(s, with_analysis=True, slim=True, sens=sens) for s in rows]
    # Eigene Sessions: Besitzer = der anfragende Nutzer -> owner_name/-avatar mitgeben, damit
    # die Apps in Liste + Detail das Profilbild (bzw. Initialen-Kreis) zeigen (wie PWA).
    for o in outs:
        o.owner_name = owner_label(user.display_name, user.id)
        o.owner_avatar_url = user.avatar_url
    # Explizit gewähltes Foil je Session (nur foil_id gesetzt) im Batch — kein N+1.
    fids = {s.foil_id for s in rows if s.foil_id}
    if fids:
        fmap = {f.id: f for f in db.query(models.Foil).filter(models.Foil.id.in_(fids)).all()}
        for o in outs:
            f = fmap.get(o.foil_id) if o.foil_id else None
            if f:
                o.foil = {"id": f.id, "brand": f.brand, "model": f.model, "size": f.size,
                          "aspect_ratio": round((f.span_cm ** 2) / f.area_cm2, 2) if f.area_cm2 else None}
    # Restliches Setup (Stab/Mast/Shim/Board) je Session — die Karten in Liste und auf der
    # Startseite zeigen es an, wenn es hinterlegt ist. Batch statt _resolve_setup je Session;
    # kein Erben vom Standard (16.10.2026, s. _resolve_setup).
    _sids = {s.stab_id for s in rows}
    _bids = {s.board_id for s in rows}
    _smap = {x.id: x for x in db.query(models.Stab).filter(
        models.Stab.id.in_([int(i) for i in _sids if i])).all()} if any(_sids) else {}
    _bmap = {x.id: x for x in db.query(models.Board).filter(
        models.Board.id.in_([int(i) for i in _bids if i])).all()} if any(_bids) else {}
    for o, s in zip(outs, rows):
        setup: dict = {}
        sid = s.stab_id
        st_obj = _smap.get(int(sid)) if sid else None
        if st_obj is not None:
            setup["stab"] = {"id": st_obj.id, "brand": st_obj.brand, "model": st_obj.model,
                             "size": st_obj.size, "is_default": s.stab_id is None}
        mast = s.mast_len_cm
        if mast:
            setup["mast_len_cm"] = int(mast)
            setup["mast_is_default"] = s.mast_len_cm is None
        shim = s.shim_deg
        if shim is not None:
            setup["shim_deg"] = round(float(shim), 1)
            setup["shim_is_default"] = s.shim_deg is None
        bid = s.board_id
        b_obj = _bmap.get(int(bid)) if bid else None
        if b_obj is not None:
            setup["board"] = {"id": b_obj.id, "name": b_obj.name, "volume_l": b_obj.volume_l,
                              "length_cm": b_obj.length_cm, "is_default": s.board_id is None}
        o.setup = setup or None

    # Uhr-/Geräte-Bezeichnung je Session im Batch (kein N+1); nur erster Teil vor "/".
    dids = {s.device_id for s in rows if s.device_id}
    if dids:
        dmap = dict((i, _geraet_name(l, pl, pn)) for i, l, pl, pn in
                    db.query(models.DeviceToken.id, models.DeviceToken.label, models.DeviceToken.platform,
                             models.DeviceToken.part_number)
                    .filter(models.DeviceToken.id.in_(dids)).all())
        for o, s in zip(outs, rows):
            lbl = dmap.get(s.device_id) if s.device_id else None
            if lbl:
                o.device_label = lbl.split("/")[0].strip()
    for o, s in zip(outs, rows):
        if not getattr(o, "device_label", None) and import_geraet(s.session_uuid, s.device_model):
            o.device_label = s.device_model
    # Rueckfrage an der eigenen Bewertung (api/bewertung.py) -> Hinweis in der Liste, im Batch.
    ids = [s.id for s in rows]
    if ids:
        nb = {sid for (sid,) in db.query(models.SessionBewertung.session_id).filter(
            models.SessionBewertung.session_id.in_(ids), models.SessionBewertung.user_id == user.id,
            models.SessionBewertung.status == "rueckfrage")}
        for o in outs:
            if o.id in nb:
                o.neu_bewerten = True
    # Vorschaubilder (neuestes Foto je Session) in einem Rutsch nachladen (kein N+1).
    if ids:
        thumb: dict[int, str] = {}
        count: dict[int, int] = {}
        for sid, url in (
            db.query(models.SessionPhoto.session_id, models.SessionPhoto.url)
            .filter(models.SessionPhoto.session_id.in_(ids), models.SessionPhoto.blocked.isnot(True),
                    sichtbar(models.SessionPhoto))
            .order_by(models.SessionPhoto.id.desc()).all()
        ):
            count[sid] = count.get(sid, 0) + 1
            thumb.setdefault(sid, media.thumb_url(url))  # erstes = neuestes (id desc); kleines Thumb
        # Erstes Video (JEDE Plattform) je Session für den Listen-Indikator — nur an anzeige-
        # fähige Clients (Web/App>=Min). Batch, kein N+1. YouTube liegt eh im youtube_url-Spiegel.
        if client_wants_all_videos(request):
            vfirst: dict[int, str] = {}
            for sid, vurl in (
                db.query(models.SessionVideo.session_id, models.SessionVideo.youtube_url)
                .filter(models.SessionVideo.session_id.in_(ids), models.SessionVideo.blocked.isnot(True),
                        sichtbar(models.SessionVideo))
                .order_by(models.SessionVideo.id).all()
            ):
                vfirst.setdefault(sid, vurl)
            for o in outs:
                o.video_url = vfirst.get(o.id)
        # 06.12.2026 („blockieren soll alles, auch rueckwirkend …"): ohne Likes gesperrter Konten (app/blocks.py).
        from .. import blocks
        likes, mine = blocks.session_likes(db, ids, user)
        # Offene (ausgehende) Übertragungen dieser Sessions -> Empfängername fürs „Übertragung"-Badge.
        xfer: dict[int, str] = {}
        for sid, name in (
            db.query(models.SessionTransfer.session_id, models.User.display_name)
            .join(models.User, models.User.id == models.SessionTransfer.to_user_id)
            .filter(models.SessionTransfer.session_id.in_(ids),
                    models.SessionTransfer.from_user_id == user.id,
                    models.SessionTransfer.status == "pending").all()
        ):
            xfer[sid] = name or "?"
        from .. import kommentare
        kanz = kommentare.anzahl(db, ids, user)
        for o in outs:
            o.thumb_url = thumb.get(o.id)
            o.photo_count = count.get(o.id, 0)
            o.like_count = int(likes.get(o.id, 0))
            o.liked = o.id in mine
            o.comment_count = kanz.get(o.id, 0)
            o.transfer_to = xfer.get(o.id)
    return outs


@router.get("/in-progress")
def list_in_progress(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Eigene Sessions im Zwischenzustand (recording/live) der letzten 48 h, neueste zuerst —
    Datenquelle für die Live-Upload-Karte auf Home/Sessions. Bewusst NICHT über die normale Liste
    (die filtert auf is_pumpfoil): eine noch nicht analysierte Session hat is_pumpfoil=NULL und würde
    dort fehlen. Das 48-h-Fenster hält alte, hängengebliebene Uploads aus der prominenten Anzeige.
    upload_total ist NULL, bis die Clients expected_chunks senden (Phase 3) — die UI zeigt dann einen
    unbestimmten „lädt hoch"-Zustand statt %."""
    # Kein Zeitfenster mehr, sondern Jans Regel (03.09.): der Hinweis verschwindet erst, wenn
    # DANACH eine neuere Session vollstaendig angekommen ist.
    #
    # Warum das besser ist als „48 Stunden": kam seither nichts Neueres durch, kann die Aufnahme
    # noch auf der Uhr liegen und der Upload laesst sich fortsetzen — dann soll der Hinweis
    # bleiben, egal wie alt. Ist dagegen eine neuere Session komplett angekommen, ist die alte
    # nicht mehr zu vervollstaendigen (die Uhr hat ihren Puffer weitergedreht): dann ist sie
    # `ueberholt`, und der Nutzer braucht ein anderes Angebot — mit dem Vorhandenen auswerten
    # oder verwerfen.
    #
    # Vorher fielen 30 von 33 haengenden Uploads aus dem 48-Stunden-Fenster, und weil
    # `is_pumpfoil` bei ihnen NULL ist, standen sie auch nicht in der normalen Sessionliste. Ihre
    # Besitzer sahen die Aufnahme also NIRGENDS (gezaehlt am 03.09.).
    rows = (
        db.query(models.Session)
        .filter(models.Session.user_id == user.id,
                models.Session.deleted.isnot(True),
                models.Session.status.in_(("recording", "live")))
        .order_by(models.Session.started_at.desc())
        .all()
    )
    if not rows:
        return []
    ids = [s.id for s in rows]
    # Chunk-Zahlen je (Session, Kind) in EINER Abfrage — kein N+1.
    gps_n: dict[int, int] = {}
    accel_n: dict[int, int] = {}
    gyro_n: dict[int, int] = {}
    mag_n: dict[int, int] = {}
    for sid, kind, n in (
        db.query(models.IngestChunk.session_id, models.IngestChunk.kind, func.count())
        .filter(models.IngestChunk.session_id.in_(ids))
        .group_by(models.IngestChunk.session_id, models.IngestChunk.kind).all()
    ):
        # AUSDRUECKLICH je Kanal, nicht „alles ausser gps": seit es einen dritten gibt (`gyro`,
        # Handy-Recorder ab Android 1.1.31 / iOS 1.1.36) haette dessen Zahl sonst die Accel-Zahl
        # ueberschrieben.
        if kind == "gps":
            gps_n[sid] = int(n)
        elif kind == "accel":
            accel_n[sid] = int(n)
        elif kind == "gyro":
            gyro_n[sid] = int(n)
        elif kind == "mag":
            mag_n[sid] = int(n)
    # Zeitpunkt des zuletzt empfangenen Chunks je Session — Client erkennt darüber einen
    # ins Stocken geratenen Upload (>5 min still) und zeigt dann den „App auf der Uhr erneut
    # öffnen"-Hinweis.
    last_rx: dict[int, datetime] = dict(
        db.query(models.IngestChunk.session_id, func.max(models.IngestChunk.received_at))
        .filter(models.IngestChunk.session_id.in_(ids))
        .group_by(models.IngestChunk.session_id).all()
    )
    # Startzeit der juengsten VOLLSTAENDIG angekommenen Session des Nutzers — eine Abfrage. Alles,
    # was davor begann und noch haengt, ist damit ueberholt.
    jueng_fertig = (
        db.query(func.max(models.Session.started_at))
        .filter(models.Session.user_id == user.id,
                models.Session.deleted.isnot(True),
                models.Session.status.in_(("complete", "analyzed")))
        .scalar()
    )
    dids = {s.device_id for s in rows if s.device_id}
    dmap = dict((i, _geraet_name(l, pl, pn)) for i, l, pl, pn in
                db.query(models.DeviceToken.id, models.DeviceToken.label, models.DeviceToken.platform,
                         models.DeviceToken.part_number)
                .filter(models.DeviceToken.id.in_(dids)).all()) if dids else {}
    out = []
    for s in rows:
        g = gps_n.get(s.id, 0)
        a = accel_n.get(s.id, 0)
        gy = gyro_n.get(s.id, 0) + mag_n.get(s.id, 0)   # beide zaehlen im Fortschritt mit
        lbl = dmap.get(s.device_id) if s.device_id else None
        out.append({
            "id": s.id,
            "session_uuid": s.session_uuid,
            "started_at": s.started_at,
            "tz": tz_name(s.place_lat, s.place_lon),
            "status": s.status,
            "device_label": lbl.split("/")[0].strip() if lbl else import_geraet(s.session_uuid, s.device_model),
            # Handy-Recorder mit Live-Upload: die Karte sagt dann „nimmt auf" statt „Upload haengt"
            "placement": s.placement,
            # ALLE Kanaele, auch Gyro: `expected_chunks` kommt vom Client und zaehlt einen
            # gemeinsamen Chunk-Index ueber alle Kanaele hoch. Ohne das Gyro hier stuende der
            # Fortschritt bei einer Handy-Aufnahme mit Kreisel dauerhaft unter 100 %.
            "upload_received": g + a + gy,
            "upload_total": s.expected_chunks,   # None bis Clients es senden (Phase 3)
            "gps_received": g,
            "accel_received": a,
            "has_gps": g > 0,
            "last_received_at": last_rx.get(s.id),   # None, wenn noch kein Chunk da ist
            # True = danach ist eine neuere Session komplett angekommen, die alte ist also nicht
            # mehr von der Uhr zu holen. Der Client zeigt dann „auswerten oder verwerfen" statt
            # „App auf der Uhr oeffnen".
            "ueberholt": bool(jueng_fertig and s.started_at and s.started_at < jueng_fertig),
        })
    return out


WASSER_MIN_UEBERDECKUNG = 0.20   # Anteil der Trackpunkte, der im Polygon liegen muss


def _wasser_silhouette(db: Session, ar) -> list | None:
    """Wasserfläche für das Teilen-Bild — aus dem Cache, ohne Netz.

    Bis 2026-08-11 wurde der Rasterschlüssel aus dem Median ALLER Trackpunkte gebildet und das
    Ergebnis ungeprüft gezeichnet. Beides ging schief: liegt die Uhr nach der Session lange still,
    wandert der Median dorthin, und bei grossen Seen liefert Overpass ohnehin nur einen kleinen
    Nachbar-Way (Hafenbecken). Gemessen an 509 gezeichneten Bildern: bei **122** lag der Track zu
    praktisch 0 % im blauen Bereich — die Silhouette gehoerte gar nicht zu der Fahrt.

    Statt den Nachschlagepunkt weiter zu raten wird hier GEPRUEFT: beide Kandidaten (bewegter
    Median wie in der Analyse, plus der alte Median) werden gegen den Track gehalten, der bessere
    gewinnt, und unter WASSER_MIN_UEBERDECKUNG wird NICHTS gezeichnet. Die Verteilung ist
    zweigipfelig (133 Bilder unter 5 %, dann eine Luecke, ab 20 % die brauchbaren) — die Schwelle
    trennt also an der Luecke, nicht an einem gewuenschten Ergebnis.
    """
    try:
        gj = json.loads(ar.track_geojson or "{}")
        co = (gj.get("geometry") or {}).get("coordinates") or []
        if len(co) < 5:
            return None
        import numpy as _np

        from ..analysis import _water_lookup_point
        from ..analysis.gps import _in_water

        props = gj.get("properties") or {}
        spd = (props.get("speeds") or {}).get("3") or props.get("speeds_mps") or []
        keys: list[str] = []
        if len(spd) == len(co):
            p = _water_lookup_point([[0, q[1], q[0], v] for q, v in zip(co, spd)])
            if p:
                keys.append(f"{round(p[0], 3)},{round(p[1], 3)}")
        alt = (f"{round(float(_np.median([q[1] for q in co])), 3)},"
               f"{round(float(_np.median([q[0] for q in co])), 3)}")
        if alt not in keys:
            keys.append(alt)

        probe = co[:: max(len(co) // 40, 1)][:40]      # Stichprobe genuegt fuer den Anteil
        best, best_anteil = None, 0.0
        for key in keys:
            wp = db.query(models.WaterPolygon).filter_by(grid_key=key).first()
            if not (wp and wp.rings_json):
                continue
            ringe = json.loads(wp.rings_json)
            drin = sum(1 for q in probe if _in_water(q[1], q[0], ringe))
            anteil = drin / len(probe)
            if anteil > best_anteil:
                best, best_anteil = ringe, anteil
        return best if best_anteil >= WASSER_MIN_UEBERDECKUNG else None
    except Exception:
        return None


def compute_overall_stats(db: Session, user_id: int, accel_only: bool = True, sens: str = "normal",
                          period: str = "all", sport: str | None = None,
                          foil: int | str | None = None) -> dict:
    """Gesamt-Kennzahlen + Rekorde eines Nutzers (für Self-Stats UND Admin-Nutzer-Stats).
    sens != "normal" (nur Self-Stats des Besitzers): Foiling/Läufe/Segmente aus dem gecachten
    Preset (sensitivity_json). Admin/Community rufen mit "normal" -> Standard (unberührt).

    `period`: today | 10d | 30d | 365d | all — GENAU dieselben Fenster und dieselbe Grenzberechnung
    wie die Community-Ranglisten (`community.PERIODS` / `community._cutoff`), damit „30 Tage" auf
    der Startseite und in der Community dasselbe heißt. Default `all` = das bisherige Verhalten.

    `sport`: Sportart wie in der Community (`_community`), `None` = ALLE Sportarten.
    Anlass (ein Nutzer, 16.08.): seine Skate-Session war als „andere Sportart" markiert, fiel damit aus
    Community und Bestenlisten — zählte aber weiter in seinen eigenen Gesamtzahlen und „verfälscht
    meine Laufbahn auf dem Foil". Wir widersprachen uns dabei selbst: die Sessionliste filtert schon
    seit jeher nach Sportart (`list_sessions(filter="pump")`), nur die Statistik zählte alles.
    `None` bleibt der Admin-Weg — dort soll der volle Bestand sichtbar sein.
    """
    from .community import _cutoff        # lokal: vermeidet einen Import-Zirkel beim Laden

    grenze = _cutoff(period)
    # Nur benötigte Spalten — KEIN track_geojson/accel_windows_json (große TEXT-Spalten).
    q = (
        db.query(
            models.AnalysisResult.foiling_distance_m, models.AnalysisResult.foiling_time_s,
            PA.col_pump_count(), models.AnalysisResult.metrics_json,
            models.AnalysisResult.segments_json, models.AnalysisResult.sensitivity_json,
            models.Session.id, models.Session.started_at,
            models.Session.place_lat, models.Session.place_lon, models.Session.data_quality,
        )
        .join(models.Session, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user_id, models.Session.deleted.isnot(True),
                # eigene Messung des Betreibers: nicht vergleichbar, also auch nicht in Summen/Rekorden des Fahrers
                func.coalesce(models.Session.data_quality, "ok") != DQ_BETREIBER)
    )
    if sport:
        # Dieselbe Bedingung wie `community._community`: für „pumpfoil" zählen Altbestände mit
        # sport_class IS NULL mit (die Spalte kam erst am 27.07.), für jede andere Sportart muss
        # sie ausdrücklich gesetzt sein.
        q = q.filter(or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil")
                     if sport == "pumpfoil" else models.Session.sport_class == sport)
    if grenze is not None:
        q = _ab(q, grenze, models.Session.started_at)
    # `foil`: None = alle (bisheriges Verhalten) · "none" = nur Sessions OHNE Foil-Eintrag ·
    # int = genau dieses Foil. Fuer die Aufschluesselung je Foil auf der Startseite.
    if foil == "none":
        q = q.filter(models.Session.foil_id.is_(None))
    elif isinstance(foil, int):
        q = q.filter(models.Session.foil_id == foil)
    rows = q.all()
    tot_dist = tot_time = tot_pumps = tot_runs = 0.0
    # Sessions der Sportart, auch ohne Lauf (Jan 09.12.2026, Nutzermeldung: SUP-Anfaenger mit 4 Sessions sah „0 Sessions",
    # weil nur Sessions mit Foil-Lauf zaehlten). Als Muell/Doppel/Test markierte zaehlen nicht (wie die Jahresbilanz).
    n_sessions = 0
    rec = {k: {"session_id": None, "value": 0.0, "started_at": None, "run_idx": None, "tz": None} for k in ("distance", "duration", "speed", "runs", "glide")}

    def upd(key, value, sid, ts, run_idx=None, tz=None):
        if value is not None and value > rec[key]["value"]:
            rec[key] = {"session_id": sid, "value": value, "started_at": ts, "run_idx": run_idx, "tz": tz}

    for fdist, ftime, pumps, mj, sj, senj, sid, ts, lat, lon, dq in rows:
        if dq in (None, "ok"):
            n_sessions += 1
        metrics = {}
        if mj:
            try:
                metrics = json.loads(mj)
            except ValueError:
                metrics = {}
        # Persönliches Preset (falls gesetzt + gecacht): überlagert Foiling/Läufe/Segmente.
        preset = None
        if sens != "normal" and senj:
            try:
                preset = (json.loads(senj) or {}).get(sens)
            except ValueError:
                preset = None
        if preset:
            fdist = preset.get("foiling_distance_m", fdist)
            ftime = preset.get("foiling_time_s", ftime)
            sj = json.dumps(preset.get("segments") or [])
            if PA.an() and preset.get("pg_version"):
                pumps = preset.get("pg_pump_count")      # pg-1 des Presets (passt zu dessen Laeufen)
            is_pump = (preset.get("num_runs") or 0) > 0
            n_runs = preset.get("num_runs") or 0
        else:
            is_pump = bool(metrics.get("is_pumpfoil"))
            n_runs = metrics.get("num_segments") or 0
        # Nur Pumpfoilen zählt — angetriebenes/Nicht-Foil ignorieren.
        if not is_pump:
            continue
        tot_dist += fdist or 0.0
        tot_time += ftime or 0.0
        tot_pumps += pumps or 0
        tot_runs += n_runs
        # Rekorde optional nur aus Sessions mit Accel-Daten (präzise Erkennung).
        if accel_only and metrics.get("detection") != "model":
            continue
        # Rekorde JE LAUF (max. einzelnes Segment) und nur ON-FOIL — NICHT der
        # Session-Maxspeed (der enthielt Nicht-Foiling wie z. B. die Auto-Heimfahrt).
        bd = bdu = bs = bg = (0.0, None)  # (Wert, Lauf-Index) je Rekord
        if sj:
            try:
                for j, seg in enumerate(PA.segs(json.loads(sj))):
                    d = seg.get("distance_m") or 0.0
                    du = seg.get("duration_s") or 0.0
                    sp = seg.get("max_speed_mps") or 0.0
                    gl = seg.get("longest_glide_s") or 0.0
                    if d > bd[0]: bd = (d, j)
                    if du > bdu[0]: bdu = (du, j)
                    if sp > bs[0]: bs = (sp, j)
                    if gl > bg[0]: bg = (gl, j)
            except ValueError:
                pass
        tzn = tz_name(lat, lon)
        upd("distance", bd[0], sid, ts, bd[1], tzn)
        upd("duration", bdu[0], sid, ts, bdu[1], tzn)
        upd("speed", bs[0], sid, ts, bs[1], tzn)
        upd("runs", float(n_runs), sid, ts, None, tzn)
        upd("glide", bg[0], sid, ts, bg[1], tzn)

    return {
        "count": n_sessions,
        "foiling_km": round(tot_dist / 1000.0, 1),
        "foiling_min": round(tot_time / 60.0, 1),
        "pumps": int(tot_pumps),
        "runs_total": int(tot_runs),
        "records": rec,
    }


HR_MARKEN = (30, 60, 120, 300)   # Sekunden: nach 30 s, 1, 2 und 5 Minuten Lauf
# Feines Raster fuer den frei waehlbaren Punkt (Jan, 05.09.2026: „mich wuerde z. B. nach
# 45 Sekunden interessieren"). Es wird MIT gecacht, damit der Regler ohne Nachladen laeuft:
# wuerde der Server je Reglerstellung rechnen, muesste er die GPS-Spur JEDER Session neu lesen.
# 5-Sekunden-Schritte sind fein genug — die GPS-Punkte liegen bei 1 Hz, und der Puls aendert
# sich ohnehin nicht sekundenscharf.
HR_RASTER = tuple(range(10, 301, 5))
# Version des Cache-Inhalts. Aendert sich die Markenliste oder die Rechnung, hochzaehlen — der
# Leser rechnet dann von selbst neu, statt dass jemand die Spalte von Hand leeren muss.
HR_CACHE_V = 4   # 3: zusaetzlich das feine Raster (HR_RASTER) · 4: dazu der ANSTIEG je Marke


def _hr_by_min(uuid: str, segs_json: str | None) -> dict:
    """Puls-Anstieg einer Session: je Marke der MEDIAN des Höchstpulses bis Minute 1/2/5.

    Idee (Jan, 17.08.): „da macht sich der Trainingseffekt wenn man besser wird dann bemerkbar."
    Wer fitter wird, hat nach zwei Minuten Pumpen einen niedrigeren Puls als vorher — und weil die
    Anstrengung fast nur an der DAUER hängt und kaum am Foil („man ist nur schneller oder langsamer
    mit grösseren oder kleineren foils"), ist die Lauf-Dauer die richtige Achse.

    Je Lauf wird der höchste Puls in den ersten 60/120/300 s genommen; Läufe, die kürzer waren,
    zählen für diese Marke nicht mit. Über die Läufe der Session dann der Median, nicht der
    Bestwert — ein einzelner Ausreißer soll die Kurve nicht verziehen.

    Nur `{"v": …}` = geprüft, aber nichts zu holen (kein Puls oder keine Läufe). Der Aufrufer
    speichert auch das, sonst würde jede pulslose Session bei jedem Aufruf neu gelesen.
    """
    import statistics as _st
    from .. import storage
    leer = {"v": HR_CACHE_V}
    if not segs_json:
        return leer
    try:
        segs = json.loads(segs_json)
    except ValueError:
        return leer
    if not segs:
        return leer
    try:
        gps = storage.load_gps(uuid)
    except Exception:
        return leer
    if not gps:
        return leer
    # Puls je GPS-Punkt (Index 4 im Sample, s. docs/data-format.md). `i_start`/`i_end` der Läufe
    # sind Indizes auf DIESELBE Liste — an einer Session mit 3937 Punkten gegengeprüft.
    hr = [(r[4] if len(r) > 4 else None) for r in gps]
    if not any(hr):
        return leer
    out: dict[str, dict] = {"v": HR_CACHE_V}
    # Je Lauf EINMAL den laufenden Höchstpuls über die ersten 300 s bilden, statt für jede Marke
    # neu über das Fenster zu gehen. Bei 63 Marken (4 feste + 59 im Raster) ist das der
    # Unterschied zwischen „einmal lesen" und „63-mal lesen".
    # GPS liegt bei 1 Hz -> ein Index ≈ eine Sekunde. Dieselbe Näherung, mit der `gps_hz` überall
    # im Projekt geführt wird (docs/DATA-PIPELINE.md).
    # Je Lauf zusätzlich den START-Puls: der erste gemessene Wert des Laufs. Er ist die Bezugslinie
    # für die Anstiegs-Ansicht (Jan, 11.09.2026) — „wie weit ist mein Puls in dieser Zeit
    # gestiegen" statt „wie hoch war er". Das macht Läufe vergleichbar, deren Ausgangspuls
    # verschieden hoch lag (nach einer Pause, später am Tag, an einem kalten Tag).
    laeufe: list[tuple[float, list[int | None], int | None]] = []
    grenze = max(max(HR_MARKEN), max(HR_RASTER))
    for sg in segs:
        a, b = sg.get("i_start"), sg.get("i_end")
        if a is None or b is None:
            continue
        dauer = sg.get("duration_s") or 0
        ende = min(int(a) + grenze, int(b), len(hr) - 1)
        lauf_max: list[int | None] = []
        bisher = None
        for v in hr[int(a):ende + 1]:
            if v:
                bisher = v if bisher is None else max(bisher, v)
            lauf_max.append(bisher)
        # Erster GEMESSENER Wert, nicht hr[a]: am Laufanfang fehlt der Puls oft ein paar Sekunden.
        basis = next((v for v in hr[int(a):ende + 1] if v), None)
        laeufe.append((dauer, lauf_max, basis))

    def marke_werte(marke: int) -> tuple[list[int], list[int]]:
        """Je Lauf der Höchstpuls bis Sekunde `marke` — und der ANSTIEG gegenüber dem Start-Puls
        desselben Laufs. Läufe, die kürzer waren, zählen nicht mit.

        Der Anstieg wird JE LAUF gebildet und erst danach gemittelt. Median(Höchst) minus
        Median(Start) wäre etwas anderes und im Zweifel falsch: die beiden Mediane können von
        verschiedenen Läufen stammen."""
        werte, anstieg = [], []
        for dauer, lauf_max, basis in laeufe:
            if dauer < marke or not lauf_max:
                continue
            v = lauf_max[min(marke, len(lauf_max) - 1)]
            if v:
                werte.append(v)
                if basis:
                    anstieg.append(v - basis)
        return werte, anstieg

    for marke in HR_MARKEN:
        werte, anstieg = marke_werte(marke)
        if werte:
            # Median über die Läufe, nicht der Bestwert — ein Ausreißer soll die Kurve nicht
            # verziehen.
            eintrag = {"med": round(_st.median(werte)), "n": len(werte)}
            if anstieg:
                eintrag["dmed"] = round(_st.median(anstieg))
            out[str(marke)] = eintrag
    # Das Raster kompakt: zwei gleich lange Listen statt 59 Objekte. Fehlt ein Wert (kein Lauf
    # war so lang), steht dort `null`.
    med, anz, dmed = [], [], []
    for marke in HR_RASTER:
        werte, anstieg = marke_werte(marke)
        med.append(round(_st.median(werte)) if werte else None)
        anz.append(len(werte))
        dmed.append(round(_st.median(anstieg)) if anstieg else None)
    out["raster"] = {"med": med, "n": anz, "dmed": dmed}
    return out


def _user_sports(db: Session, user_id: int) -> list[dict]:
    """Sportarten des Nutzers mit Session-Zahl, häufigste zuerst — füllt das Auswahlfeld der
    eigenen Rekorde und bestimmt deren Voreinstellung (Jan, 17.08.: „Default ist die Sportart,
    von der es am meisten Sessions gibt"). `sport_class IS NULL` zählt als Pumpfoil, wie überall.
    Bewusst über den GANZEN Bestand und nicht über den gewählten Zeitraum: sonst verschwände die
    Auswahl, sobald jemand „heute" einstellt, und die Voreinstellung spränge von Tag zu Tag."""
    art = func.coalesce(models.Session.sport_class, "pumpfoil")
    rows = (db.query(art, func.count(models.Session.id))
            .filter(models.Session.user_id == user_id, models.Session.deleted.isnot(True))
            .group_by(art).all())
    out = [{"sport": k, "sessions": int(n)} for k, n in rows if n]
    out.sort(key=lambda x: (-x["sessions"], x["sport"]))
    return out


@router.get("/hr-progress")
def hr_progress(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    sport: str | None = None,
    grid: bool = False,
) -> dict:
    """Trainingskurve: je Session der Höchstpuls nach 1, 2 und 5 Minuten Lauf (Median über die
    Läufe), älteste zuerst. Fällt der Wert über die Wochen, ist der Fahrer fitter geworden.

    Der Wert je Session wird gecacht (`AnalysisResult.hr_by_min_json`) — sonst müsste jeder Aufruf
    die GPS-Spur JEDER Session lesen. Gemessen am Bestand: ~4 ms pro Session beim ersten Mal,
    danach nichts mehr; `run_analysis` setzt den Cache bei Reanalyse/Trim zurück.
    """
    sports = _user_sports(db, user.id)
    gewaehlt = sport or (sports[0]["sport"] if sports else "pumpfoil")
    q = (db.query(models.Session.session_uuid, models.Session.started_at, models.Session.id,
                  models.AnalysisResult)
         .join(models.AnalysisResult, models.AnalysisResult.session_id == models.Session.id)
         .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True)))
    q = q.filter(or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil")
                 if gewaehlt == "pumpfoil" else models.Session.sport_class == gewaehlt)
    reihe, dirty = [], False
    for uuid, ts, sid, ar in q.order_by(models.Session.started_at).all():
        try:
            werte = json.loads(ar.hr_by_min_json) if ar.hr_by_min_json else None
        except ValueError:
            werte = None
        if not isinstance(werte, dict) or werte.get("v") != HR_CACHE_V:
            werte = _hr_by_min(uuid, ar.segments_json)
            ar.hr_by_min_json = json.dumps(werte)
            dirty = True
        raster = werte.get("raster") if isinstance(werte, dict) else None
        werte = {k: v for k, v in werte.items() if k not in ("v", "raster")}
        if werte:
            eintrag = {"session_id": sid, "started_at": ts.isoformat() if ts else None,
                       **{f"hr{k}": v["med"] for k, v in werte.items()},
                       **{f"n{k}": v["n"] for k, v in werte.items()},
                       # Anstieg gegenüber dem Start-Puls, je Marke. Fehlt, wenn kein Lauf einen
                       # Start-Puls hatte — dann zeigt die Umschaltung für diese Session nichts.
                       **{f"d{k}": v["dmed"] for k, v in werte.items() if v.get("dmed") is not None}}
            # Das Raster nur auf Anforderung mitschicken: es ist je Session eine Liste mit 59
            # Zahlen. Die festen Marken brauchen das nicht, und die nativen Apps holen es
            # (noch) nicht — ohne `grid=1` bleibt die Antwort so klein wie bisher.
            if grid and isinstance(raster, dict):
                eintrag["g"] = raster.get("med")
                eintrag["gn"] = raster.get("n")
                eintrag["dg"] = raster.get("dmed")
            reihe.append(eintrag)
    if dirty:
        db.commit()
    aus = {"sport": gewaehlt, "sports": sports, "marks": list(HR_MARKEN), "series": reihe}
    if grid:
        aus["grid"] = list(HR_RASTER)
    return aus


@router.get("/stats")
def overall_stats(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    accel_only: bool = True,
    period: str = "all",
    sport: str | None = None,
) -> dict:
    """`period`: today | 10d | 30d | 365d | all (dieselben Fenster wie die Community-Ranglisten).
    Unbekannte Werte behandelt `_cutoff` wie `all` — ein Tippfehler blendet also nichts aus.

    `sport`: ohne Angabe die häufigste Sportart des Nutzers. Die Antwort trägt die tatsächlich
    verwendete Sportart (`sport`) und die Auswahlliste (`sports`) mit, damit der Client für die
    Startseite nur EINEN Aufruf braucht."""
    sports = _user_sports(db, user.id)
    gewaehlt = sport or (sports[0]["sport"] if sports else "pumpfoil")
    out = compute_overall_stats(db, user.id, accel_only,
                                sens=(user.foil_sensitivity or "normal"), period=period,
                                sport=gewaehlt)
    out["sport"] = gewaehlt
    out["sports"] = sports
    return out


def _fahrer_fuer_admin(db: Session, user: models.User, user_id: int | None) -> models.User:
    """Admin-Kontrollansicht (Jan, 20.10.2026: „das waere eine gute Kontrollfunktion fuer mich"):
    ein Admin darf die Startseiten-Auswertungen eines anderen Fahrers abrufen (`?user_id=`), die
    Foiler-Seite zeigt sie ihm orange umrandet. Alle anderen bekommen nur die eigenen."""
    if user_id is None or user_id == user.id:
        return user
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin only")
    ziel = db.get(models.User, user_id)
    if ziel is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    return ziel


@router.get("/manoever-verlauf")
def manoever_verlauf(
    user_id: int | None = Query(None),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Wenden/Halsen-Quote im Verlauf (19.10.2026, Stand-Buch: quote_verlauf): je Monat, wie viele der
    eigenen Wenden und Halsen auf dem Foil blieben. Nur aus dem Manoever-Cache (data/manoever/), der
    beim Ansehen einer Session und per scripts/manoever-nachholen.py entsteht — dieser Aufruf rechnet nichts."""
    user = _fahrer_fuer_admin(db, user, user_id)
    wind = [k for k, g in sportprofil.GRUPPE.items() if g == "wind"]
    rows = (db.query(models.Session)
            .filter(models.Session.user_id == user.id, models.Session.sport_class.in_(wind),
                    models.Session.deleted.isnot(True), models.Session.started_at.isnot(None))
            .order_by(models.Session.started_at).all())
    monate: dict[str, dict] = {}
    for s in rows:
        e = manoever_gecacht(db, s, nur_cache=True)
        z = (e or {}).get("zahlen")
        if not z:
            continue
        m = monate.setdefault(s.started_at.strftime("%Y-%m"), {"monat": s.started_at.strftime("%Y-%m"), "sessions": 0,
                                                             "wende_durch": 0, "wende": 0, "halse_durch": 0, "halse": 0})
        m["sessions"] += 1
        for typ in ("wende", "halse"):
            m[f"{typ}_durch"] += z[typ]["durch"]
            m[typ] += z[typ]["durch"] + z[typ]["ab"]
    return {"monate": list(monate.values())}


@router.get("/sport-rekorde")
def sport_rekorde(
    period: str = "all",
    user_id: int | None = Query(None),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Eigene Bestwerte je Sportart (20.10.2026, app/sportrekorde.py): eine Zeile je Sportart mit Daten.
    `user_id` nur fuer Admins (Kontrollansicht); fremde Profile bekommen sie ueber die Foiler-Seite."""
    from .. import sportrekorde
    from .community import PERIODS, _cutoff
    user = _fahrer_fuer_admin(db, user, user_id)
    return {"sportarten": sportrekorde.persoenlich(db, user.id, _cutoff(period) if period in PERIODS else None)}


@router.get("/jahresbilanz")
def jahresbilanz(
    user_id: int | None = Query(None),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Jahresbilanz je Sportart (19.10.2026, Stand-Buch: jahresbilanz): je Kalenderjahr und Sportart
    Sessions, Stunden, Gesamtstrecke und Strecke auf dem Foil. Nur die eigenen, ohne geloeschte und
    ohne als Muell/Doppel/Test markierte. Jahr nach UTC — eine Session um Mitternacht an Silvester
    ist der einzige Fall, in dem das daneben liegen kann."""
    user = _fahrer_fuer_admin(db, user, user_id)
    from sqlalchemy import extract
    jahr = extract("year", models.Session.started_at)
    rows = (
        db.query(jahr, models.Session.sport_class, func.count(models.Session.id),
                 func.sum(func.extract("epoch", models.Session.ended_at - models.Session.started_at)),
                 func.sum(models.AnalysisResult.total_distance_m),
                 func.sum(models.AnalysisResult.foiling_distance_m))
        .outerjoin(models.AnalysisResult, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                models.Session.started_at.isnot(None),
                or_(models.Session.data_quality.is_(None), models.Session.data_quality == "ok"))
        .group_by(jahr, models.Session.sport_class)
        .all()
    )
    out: dict[int, list] = {}
    for j, sport, n, sek, gesamt_m, foil_m in rows:
        out.setdefault(int(j), []).append({
            "sport": sport or "pumpfoil", "sessions": int(n),
            "stunden": round(float(sek or 0) / 3600.0, 1),
            "km": round(float(gesamt_m or 0) / 1000.0, 1),
            "foil_km": round(float(foil_m or 0) / 1000.0, 1),
        })
    for liste in out.values():
        liste.sort(key=lambda x: (-x["sessions"], x["sport"]))
    return {"jahre": [{"jahr": j, "sportarten": out[j]} for j in sorted(out, reverse=True)]}


@router.get("/longest-runs")
def my_longest_runs(
    n: int = Query(5, ge=1, le=20),
    accel_only: bool = False,
    # Nur Laeufe mit „Handy am Brett" (Jan, 02.10.2026: im Lage-Abschnitt die 5 laengsten MIT
    # Phone-on-board-Daten, unabhaengig von der Gesamtliste oben).
    nur_brett: bool = False,
    # Auswahl (Jan, 02.12.2026, angeregt durch eine Nutzermeldung: „compare my fastest runs (minute and 100 m)"):
    # dauer | tempo (3-s-Hoechsttempo) | minute / m100 (bester fliegender Sprint im Lauf, sprint_json) | effizienz
    # (Strecke je Pump, nur Laeufe ab EFFIZIENZ_MIN_PUMPS). foil_id: nur Sessions mit diesem Foil, 0 = ohne Foil.
    # Seit 02.12.2026 abends auch: ruhig (niedrigste Pumpfrequenz bei mindestens mittlerem Tempo), gleiten (laengste
    # Gleitphase), puls (niedrigster Durchschnittspuls, Laeufe ab PULS_MIN_S), foilwechsel (aktuelles gegen vorheriges
    # Foil, je n nach Dauer). stab_id: gleiches Setup (Fluegel + Stab); aehnlich: Foils mit +-10 % Flaeche von foil_id.
    nach: str = Query("dauer", pattern="^(dauer|tempo|minute|m100|effizienz|ruhig|gleiten|puls|foilwechsel)$"),
    foil_id: int | None = None,
    stab_id: int | None = None,
    aehnlich: bool = False,
    # Gleiches Foil gegen andere (Jan, 02.12.2026): mit gewaehltem Foil auch die Laeufe anderer Fahrer — dieselben
    # Sichtbarkeitsregeln wie die Community-Bestenlisten (_community), gegenseitig Blockierte nie; fremde Laeufe mit
    # ihren normalen Laeufen (keine persoenliche Empfindlichkeit), nicht bei puls/foilwechsel (Puls anderer ranken
    # waere eine Gesundheitsangabe).
    andere: bool = False,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Die laengsten EIGENEN Laeufe ueber alle Sessions (Jan, 02.10.2026: „die 50 laengsten Laeufe
    von mir … Puls ueber die Zeit, die Tabelle mit den Stats und bei Phone on Board Nicken und
    Rollen … erstmal die fuenf laengsten"). Nur lesend, nur die eigenen.

    Dieselbe Auswahl wie die Rekorde der Startseite (`compute_overall_stats`): nur Pumpfoil-
    Sessions, das persoenliche Empfindlichkeits-Preset ueberlagert die Laeufe. Sortiert nach DAUER.
    Die Kurven (Puls, Lage) holt die Seite danach je Session selbst — hier nur die Auswahl, damit
    die Liste schnell bleibt (kein track_geojson).
    """
    sens = user.foil_sensitivity or "normal"
    andere = bool(andere and foil_id and nach not in ("puls", "foilwechsel"))
    spalten = (models.AnalysisResult.metrics_json, models.AnalysisResult.segments_json,
               models.AnalysisResult.sensitivity_json, models.Session.id, models.Session.started_at,
               models.Session.place_name, models.Session.placement,
               models.Session.place_lat, models.Session.place_lon,
               models.AnalysisResult.sprint_json, models.Session.foil_id, models.Session.user_id)
    zusatz = (*((models.Session.placement == "board",) if nur_brett else ()),
              *_foil_filter(db, foil_id, aehnlich),
              *(() if stab_id is None else
                ((models.Session.stab_id.is_(None),) if stab_id == 0 else (models.Session.stab_id == stab_id,))))
    rows = (
        db.query(*spalten)
        .join(models.Session, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil"), *zusatz)
        .all()
    )
    namen: dict[int, str] = {}
    if andere:
        from .community import NAME, _community
        gesperrt = {b for (b,) in db.query(models.UserBlock.blocked_id).filter(models.UserBlock.blocker_id == user.id)}
        gesperrt |= {a for (a,) in db.query(models.UserBlock.blocker_id).filter(models.UserBlock.blocked_id == user.id)}
        fremd = (_community(db.query(*spalten, NAME), viewer_id=user.id, accel_only=False)
                 .filter(models.Session.user_id != user.id, models.Session.user_id.notin_(gesperrt or {-1}), *zusatz).all())
        for z in fremd:
            namen[z[11]] = z[12]
        rows = list(rows) + [tuple(z[:12]) for z in fremd]
    laeufe: list[dict] = []
    for mj, sj, senj, sid, ts, spot, placement, lat, lon, spj, fid, uid_s in rows:
        eigen = uid_s == user.id
        try:
            metrics = json.loads(mj) if mj else {}
        except ValueError:
            metrics = {}
        preset = None
        if eigen and sens != "normal" and senj:
            try:
                preset = (json.loads(senj) or {}).get(sens)
            except ValueError:
                preset = None
        if preset:
            segs = preset.get("segments") or []
            is_pump = (preset.get("num_runs") or 0) > 0
        else:
            try:
                segs = json.loads(sj) if sj else []
            except ValueError:
                segs = []
            is_pump = bool(metrics.get("is_pumpfoil"))
        if not is_pump or (accel_only and metrics.get("detection") != "model"):
            continue
        # Sprints je Lauf gehoeren zu den normalen Laeufen (Index in segments_json). Bei einem Empfindlichkeits-Preset
        # sind es andere Laeufe — dann ueber die Zeit zuordnen: ein Sprint zaehlt fuer den Lauf, in dessen Zeitraum sein
        # Fenster liegt (laeufe_fenster, Session-ms wie t_start_ms/t_end_ms; Jan 02.12.2026: „fastest 100m … bei mir
        # eigentlich gehen sollte" — sein Preset ist light).
        sprints: list = []
        if spj:
            try:
                spd = json.loads(spj) or {}
            except ValueError:
                spd = {}
            basis = (spd.get("laeufe") or []) if isinstance(spd, dict) else []
            if not preset:
                sprints = basis
            else:
                # Zuordnung nach groesster zeitlicher Ueberschneidung (nicht „ganz enthalten"): bei „attempts" zerfaellt
                # ein Lauf in Stuecke, das Fenster ragt dann ueber eine Grenze. Ohne Fenster je Lauf (Sprintdaten vor dem
                # 16.11.2026) gilt der Zeitraum des normalen Laufs. Gemessen 02.12.: sonst fehlten 36 Fahrern die Sprints.
                fen = spd.get("laeufe_fenster") or []
                normal = PA.segs(json.loads(sj)) if sj else []
                sprints = [{} for _ in segs]
                for k, werte in enumerate(basis):
                    for name, v in (werte or {}).items():
                        if not v:
                            continue
                        f = ((fen[k] if k < len(fen) else None) or {}).get(name)
                        if not f and k < len(normal) and isinstance(normal[k], dict):
                            f = [_t_aufnahme(normal[k], "start"), _t_aufnahme(normal[k], "end")]
                        if not f or f[0] is None or f[1] is None:
                            continue
                        best_j, best_ue = None, 0
                        for j, sg in enumerate(segs):
                            a, b = _t_aufnahme(sg, "start"), _t_aufnahme(sg, "end")
                            if a is None or b is None:
                                continue
                            ue = min(b, f[1]) - max(a, f[0])
                            if ue > best_ue:
                                best_j, best_ue = j, ue
                        if best_j is not None:
                            sprints[best_j][name] = max(sprints[best_j].get(name) or 0, v)
        for j, seg in enumerate(PA.segs(segs)):
            sp = sprints[j] if j < len(sprints) and isinstance(sprints[j], dict) else {}
            laeufe.append({
                "session_id": sid, "run_idx": j,
                "started_at": ts.isoformat() if ts else None,
                "tz": tz_name(lat, lon), "spot": spot, "placement": placement,
                "duration_s": seg.get("duration_s"), "distance_m": seg.get("distance_m"),
                "avg_speed_mps": seg.get("avg_speed_mps"), "max_speed_mps": seg.get("max_speed_mps"),
                "pumps": seg.get("pumps"), "avg_pump_hz": seg.get("avg_pump_hz"),
                "longest_glide_s": seg.get("longest_glide_s"),
                "t_start_ms": seg.get("t_start_ms"),
                "max_3s_mps": seg.get("max_3s"), "dist_per_pump_m": seg.get("dist_per_pump_m"),
                "sprint_60s_mps": sp.get("sprint_60s") or None, "sprint_100m_mps": sp.get("sprint_100m") or None,
                "foil_id": fid,
                "t_lauf_ms": [_t_aufnahme(seg, "start"), _t_aufnahme(seg, "end")],
                "user_id": uid_s,
                # fremde Laeufe: Name, kein Ort/keine Uhrzeit (die Liste zeigt nur das Datum)
                **({} if eigen else {"fahrer": namen.get(uid_s) or "—", "spot": None, "tz": None,
                                     "started_at": (ts.astimezone(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
                                                    .isoformat() if ts else None)}),
            })
    if nach == "foilwechsel":
        return _foilwechsel(db, laeufe, n)
    if nach == "effizienz":
        laeufe = [x for x in laeufe if (x.get("pumps") or 0) >= EFFIZIENZ_MIN_PUMPS and x.get("dist_per_pump_m")]
    if nach == "ruhig":
        # „bei vergleichbarem Tempo": nur Laeufe ab RUHIG_MIN_S mit mindestens dem mittleren Tempo dieser Laeufe —
        # sonst gewinnt, wer langsam dahintreibt
        kand = [x for x in laeufe if (x.get("duration_s") or 0) >= RUHIG_MIN_S and x.get("avg_pump_hz") and x.get("avg_speed_mps")]
        if kand:
            tempi = sorted(x["avg_speed_mps"] for x in kand)
            mitte = tempi[len(tempi) // 2]
            kand = [x for x in kand if x["avg_speed_mps"] >= mitte]
        kand.sort(key=lambda x: x["avg_pump_hz"])
        return _je_fahrer(kand, n, andere)
    if nach == "puls":
        return _niedrigster_puls(db, [x for x in laeufe if (x.get("duration_s") or 0) >= PULS_MIN_S], n)
    feld = {"dauer": "duration_s", "tempo": "max_3s_mps", "minute": "sprint_60s_mps", "m100": "sprint_100m_mps",
            "effizienz": "dist_per_pump_m", "gleiten": "longest_glide_s"}[nach]
    if nach != "dauer":
        laeufe = [x for x in laeufe if x.get(feld)]
    laeufe.sort(key=lambda x: x.get(feld) or 0, reverse=True)
    return _je_fahrer(laeufe, n, andere)


def _je_fahrer(sortiert: list[dict], n: int, andere: bool) -> list[dict]:
    """Mit anderen Fahrern: je Fahrer nur sein bester Lauf (sonst belegt ein Vielfahrer alle Plaetze — gemessen
    02.12.2026: Top 10 des meistgefahrenen Foils von 2 Fahrern). Eigene Liste: unveraendert."""
    if not andere:
        return sortiert[:n]
    gesehen: set = set()
    aus = []
    for x in sortiert:
        if x.get("user_id") in gesehen:
            continue
        gesehen.add(x.get("user_id"))
        aus.append(x)
        if len(aus) >= n:
            break
    return aus


RUHIG_MIN_S = 20
PULS_MIN_S = 60
PULS_MAX_SESSIONS = 40          # Puls kommt aus den Rohdaten (mcp._puls_reihe) — nur fuer so viele Sessions laden


def _foil_filter(db: Session, foil_id: int | None, aehnlich: bool) -> tuple:
    if foil_id is None:
        return ()
    if foil_id == 0:
        return (models.Session.foil_id.is_(None),)
    if not aehnlich:
        return (models.Session.foil_id == foil_id,)
    f = db.get(models.Foil, foil_id)
    if f is None or not f.area_cm2:
        return (models.Session.foil_id == foil_id,)
    ids = [i for (i,) in db.query(models.Foil.id).filter(models.Foil.area_cm2.between(f.area_cm2 * 0.9, f.area_cm2 * 1.1))]
    return (models.Session.foil_id.in_(ids or [foil_id]),)


def _niedrigster_puls(db: Session, kand: list[dict], n: int) -> list[dict]:
    """Durchschnittspuls je Kandidat aus den Rohdaten (dieselbe Reihe wie der Connector: eingefrorene Werte raus).
    Laengste Laeufe zuerst, hoechstens PULS_MAX_SESSIONS Sessions — dann aufsteigend nach Puls."""
    from .mcp import _puls_reihe, _puls_zusammen
    kand = sorted(kand, key=lambda x: x.get("duration_s") or 0, reverse=True)
    sids: list[int] = []
    for x in kand:
        if x["session_id"] not in sids:
            sids.append(x["session_id"])
    sids = sids[:PULS_MAX_SESSIONS]
    reihen = {}
    for s in db.query(models.Session).filter(models.Session.id.in_(sids)).all():
        reihen[s.id] = _puls_reihe(s)
    aus = []
    for x in kand:
        r = reihen.get(x["session_id"])
        if r is None or not x.get("t_lauf_ms") or None in x["t_lauf_ms"]:
            continue
        z = _puls_zusammen(r[0], r[1], x["t_lauf_ms"][0], x["t_lauf_ms"][1])
        if z["avg_puls"]:
            aus.append({**x, "avg_hr": z["avg_puls"]})
    aus.sort(key=lambda x: x["avg_hr"])
    return aus[:n]


def _foilwechsel(db: Session, laeufe: list[dict], n: int) -> list[dict]:
    """Aktuelles gegen vorheriges Foil: das Foil der neuesten Session mit Foil, davor das zuletzt gefahrene andere —
    je die n laengsten Laeufe, mit `gruppe` (aktuell/vorher) und dem Foil-Namen."""
    mit = sorted((x for x in laeufe if x.get("foil_id")), key=lambda x: x.get("started_at") or "", reverse=True)
    if not mit:
        return []
    akt = mit[0]["foil_id"]
    vorher = next((x["foil_id"] for x in mit if x["foil_id"] != akt), None)
    namen = {f.id: " ".join(v for v in (f.brand, f.model, f.size) if v)
             for f in db.query(models.Foil).filter(models.Foil.id.in_([i for i in (akt, vorher) if i])).all()}
    aus = []
    for gruppe, fid in (("aktuell", akt), ("vorher", vorher)):
        if fid is None:
            continue
        top = sorted((x for x in laeufe if x.get("foil_id") == fid), key=lambda x: x.get("duration_s") or 0, reverse=True)[:n]
        aus += [{**x, "gruppe": gruppe, "foil": namen.get(fid)} for x in top]
    return aus


def _t_aufnahme(seg: dict, wo: str):
    """Laufgrenze in der Zeitachse der GANZEN Aufnahme (wie die Sprint-Fenster): t_*_session_ms, sonst t_*_ms — die
    zaehlen ab dem Zuschnitt, bei abgeschnittenem Anfang um den Zuschnitt versetzt (gemessen bis ~400 s)."""
    v = seg.get(f"t_{wo}_session_ms")
    return v if v is not None else seg.get(f"t_{wo}_ms")


@router.get("/longest-runs/foils")
def my_run_foils(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Auswahl „Foil" auf der Vergleichsseite (02.12.2026): die Foils der eigenen Pumpfoil-Sessions, meistgenutzt
    zuerst; Sessions ohne Foil als foil_id 0. Je Foil die damit gefahrenen Stabs (gleiches Setup) und die Flaeche
    (aehnliche Foils +-10 %)."""
    gruppen = (db.query(models.Session.foil_id, models.Session.stab_id, func.count(models.Session.id))
               .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                       or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil"))
               .group_by(models.Session.foil_id, models.Session.stab_id).all())
    fmap = {f.id: f for f in db.query(models.Foil).filter(models.Foil.id.in_({g[0] for g in gruppen if g[0]})).all()}
    smap = {x.id: x for x in db.query(models.Stab).filter(models.Stab.id.in_({g[1] for g in gruppen if g[1]})).all()}
    je: dict[int, dict] = {}
    for fid, sid, n in gruppen:
        f = fmap.get(fid) if fid else None
        if fid and not f:
            continue
        e = je.setdefault(fid or 0, {"foil_id": fid or 0, "label": _bezeichnung(f) if f else None,
                                     "area_cm2": f.area_cm2 if f else None, "sessions": 0, "stabs": []})
        e["sessions"] += int(n)
        st = smap.get(sid) if sid else None
        e["stabs"].append({"stab_id": sid or 0, "label": _bezeichnung(st) if st else None, "sessions": int(n)})
    out = list(je.values())
    for e in out:
        e["stabs"].sort(key=lambda x: (x["stab_id"] == 0, -x["sessions"]))
    out.sort(key=lambda x: (x["foil_id"] == 0, -x["sessions"]))
    return out


def _bezeichnung(x) -> str:
    return " ".join(str(v) for v in (getattr(x, "brand", None), getattr(x, "model", None), getattr(x, "size", None)) if v)


# Effizienteste Laeufe (Strecke je Pump): erst ab so vielen Pumps — sonst gewinnt ein kurzer Lauf mit zwei Pumps und
# langem Ausgleiten (Jan, 02.12.2026).
EFFIZIENZ_MIN_PUMPS = 10


@router.get("/stats-by-foil")
def stats_by_foil(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    accel_only: bool = True,
    period: str = "all",
    sport: str | None = None,
) -> list[dict]:
    """Dieselben Kennzahlen wie `/stats`, aber EINZELN je Foil — die Aufschluesselung unter den
    Rekord-Kacheln der Startseite (Jans Wunsch 30.08., angeregt durch eine Nutzermeldung).

    Nur Foils, die im gewaehlten Zeitfenster ueberhaupt vorkommen: bei „Heute" bleibt die Liste
    damit kurz, bei „Allzeit" sieht man alles. Sessions ohne Foil-Eintrag bilden eine eigene
    Gruppe (`foil_id: null`) — sonst fehlten sie in der Summe und niemand wuesste warum.

    Ein Aufruf je Gruppe: gemessen hat der fleissigste Nutzer 7 verschiedene Foils, die Haelfte
    genau eines. Das ist billiger als die Kennzahlen-Schleife zu verallgemeinern."""
    from .community import _cutoff

    sports = _user_sports(db, user.id)
    gewaehlt = sport or (sports[0]["sport"] if sports else "pumpfoil")
    grenze = _cutoff(period)
    q = (db.query(models.Session.foil_id, func.count(models.Session.id))
         .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True)))
    if gewaehlt:
        q = q.filter(or_(models.Session.sport_class.is_(None), models.Session.sport_class == "pumpfoil")
                     if gewaehlt == "pumpfoil" else models.Session.sport_class == gewaehlt)
    if grenze is not None:
        q = _ab(q, grenze, models.Session.started_at)
    gruppen = q.group_by(models.Session.foil_id).all()
    if not gruppen:
        return []
    fmap = {f.id: f for f in db.query(models.Foil)
            .filter(models.Foil.id.in_([g[0] for g in gruppen if g[0]])).all()}
    out = []
    for fid, n in gruppen:
        f = fmap.get(fid) if fid else None
        if fid and not f:
            continue                      # Foil geloescht -> Gruppe waere namenlos
        st = compute_overall_stats(db, user.id, accel_only,
                                   sens=(user.foil_sensitivity or "normal"), period=period,
                                   sport=gewaehlt, foil=(fid if fid else "none"))
        out.append({
            "foil_id": fid,
            "brand": f.brand if f else None,
            "model": f.model if f else None,
            "size": f.size if f else None,
            "aspect_ratio": (round((f.span_cm ** 2) / f.area_cm2, 2)
                             if f and f.area_cm2 else None),
            "sessions": int(n),
            "stats": st,
        })
    # Sortiert nach dem LAENGSTEN Lauf (Zeit), nicht nach der Session-Zahl (Jan, 30.08.):
    # die Frage beim Vergleich zweier Fluegel ist „womit stehe ich am laengsten oben", nicht
    # „welches habe ich oefter mitgenommen". Gleichstand -> mehr Sessions zuerst.
    def _laengster(g: dict) -> float:
        return float(((g["stats"].get("records") or {}).get("duration") or {}).get("value") or 0.0)
    out.sort(key=lambda g: (-_laengster(g), -g["sessions"]))
    return out


@router.get("/has-accel")
def has_accel(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Hat der Nutzer mind. einen präzisen Accel-/Modell-Lauf? -> steuert den UI-Default
    des accel|alle-Umschalters (accel, wenn Accel-Daten vorhanden; sonst alle)."""
    row = (
        db.query(models.AnalysisResult.id)
        .join(models.Session, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                models.AnalysisResult.detection == "model")
        .first()
    )
    return {"has_accel": row is not None}


@router.get("/sport-verlauf")
def sport_verlauf(
    user_id: int | None = Query(None),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Erfolg auf dem Foil im Verlauf (Jan, 20.10.2026: „Verlaufsansicht … die %zahl der on-foil erfolgreichen
    dinge (wingfoil/kite-foil/paddle-up)"): je eigener Session der Sportarten mit Anzeige-Cache die Zaehler,
    aus denen /verlauf die Quoten je Fenster rechnet (Summe Zaehler / Summe Nenner). Nur aus den Caches
    (app/sportrekorde.py), rechnet nichts nach."""
    from .. import sportrekorde
    user = _fahrer_fuer_admin(db, user, user_id)
    S = models.Session
    rows = (db.query(S.id, S.started_at, S.sport_class)
            .filter(S.user_id == user.id, S.deleted.isnot(True), S.flagged.isnot(True),
                    S.status.notin_(("recording", "live")), S.sport_class.in_(list(sportrekorde.JE_SPORT)),
                    or_(S.data_quality.is_(None), S.data_quality == "ok"), S.started_at.isnot(None))
            .order_by(S.started_at.asc()).all())
    out = []
    for sid, ts, sport in rows:
        p = {"session_id": sid, "started_at": ts.isoformat(), "sport": sport}
        gruppe = sportprofil.profil(sport)["gruppe"]
        if gruppe == "wind":
            e = sportrekorde._lies("manoever", sid) or {}
            z = e.get("zahlen") or {}
            if not z:
                continue
            for typ in ("halse", "wende"):
                d = int((z.get(typ) or {}).get("durch") or 0)
                p[f"{typ}_durch"], p[typ] = d, d + int((z.get(typ) or {}).get("ab") or 0)
        elif sport == "sup_paddle":
            e = sportrekorde._lies("paddel", sid) or {}
            if not e.get("versuche"):
                continue
            p["paddle_durch"], p["paddle"] = int(e.get("auf_foil") or 0), len(e["versuche"])
        elif sport == "wakethief":
            e = sportrekorde._lies("welle_pumpen", sid) or {}
            if not e:
                continue
            p["welle_s"], p["lauf_s"] = int(e.get("welle_s") or 0), int(e.get("welle_s") or 0) + int(e.get("gepumpt_s") or 0)
        else:
            continue
        out.append(p)
    return out


@router.get("/history")
def history(
    user: models.User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict]:
    """Pro Session (chronologisch) der jeweils beste Lauf je Kennzahl — Grundlage
    für die Verlauf-Kurven (kumulierter Bestwert / 30-Tage-Fenster). Nur Sessions
    mit Beschleunigungsdaten (präzise).

    AUSSORTIERTE Sessions (`is_pumpfoil = False`) bleiben draussen: gemeldet 16.08. — eine als
    andere Sportart markierte Skate-Runde stand weiter in der eigenen Verlaufskurve und
    „verfaelscht meine Laufbahn auf dem Foil". NULL bleibt drin (Sportart noch nicht geklaert).
    """
    rows = (
        db.query(
            models.AnalysisResult.metrics_json, models.AnalysisResult.segments_json,
            models.AnalysisResult.foiling_distance_m, PA.col_pump_count(),
            models.Session.id, models.Session.started_at, models.Session.sport_class,
        )
        .join(models.Session, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                models.Session.is_pumpfoil.isnot(False))
        .order_by(models.Session.started_at.asc())
        .all()
    )
    out = []
    for mj, sj, fdist, pumpcnt, sid, ts, sport in rows:
        if ts is None:
            continue
        metrics = {}
        if mj:
            try:
                metrics = json.loads(mj)
            except ValueError:
                metrics = {}
        # Verlauf = nur Pumpfoilen (muskelgetrieben). Angetriebenes/Nicht-Foil raus.
        if not metrics.get("is_pumpfoil"):
            continue
        # je Kennzahl Bestwert + Index des ausschlaggebenden Laufs (zum Verlinken).
        best = {"distance": (0.0, None), "duration": (0.0, None), "speed": (0.0, None), "glide": (0.0, None)}
        seg_keys = {"distance": "distance_m", "duration": "duration_s", "speed": "max_speed_mps", "glide": "longest_glide_s"}
        # Ø Laufzeit (Nutzerwunsch im Feedback 20.11.2026: „temps moyen par run … voir si l'on augmente la duree"):
        # Summe und Zahl der Laufzeiten — die Kurve rechnet Σ Zeit / Σ Laeufe ueber das Fenster.
        run_s, run_n = 0.0, 0
        if sj:
            try:
                for j, seg in enumerate(PA.segs(json.loads(sj))):
                    for k, sk in seg_keys.items():
                        v = seg.get(sk) or 0.0
                        if v > best[k][0]:
                            best[k] = (v, j)
                    if (seg.get("duration_s") or 0) > 0:
                        run_s += float(seg["duration_s"])
                        run_n += 1
            except ValueError:
                pass
        out.append({
            "session_id": sid,
            "started_at": ts.isoformat(),
            # Sportart (NULL = Pumpfoil wie ueberall): die Seite trennt danach (Jan, 10.12.2026: „schmeisst alle
            # sportarten durcheinander") — Feld nur ergaenzt, aeltere Apps ignorieren es.
            "sport": sport or "pumpfoil",
            "distance": round(best["distance"][0], 1),
            "duration": round(best["duration"][0], 1),
            "speed": round(best["speed"][0], 2),
            "glide": round(best["glide"][0], 2),
            "pump_hz": metrics.get("max_pump_hz"),
            "avg_pump_hz": ((metrics.get("pumpgleit") or {}).get("avg_pump_hz") or metrics.get("avg_pump_hz"))
                           if PA.an() and metrics.get("pumpgleit") else metrics.get("avg_pump_hz"),
            "avg_speed": round(metrics["avg_speed_mps"], 2) if metrics.get("avg_speed_mps") is not None else None,
            "pumps": int(pumpcnt or 0),
            "runs": int(metrics.get("num_segments") or 0),
            "foiling_km": round((fdist or 0.0) / 1000.0, 2),
            "run_s": round(run_s, 1),
            "run_n": run_n,
            "run_idx": {k: best[k][1] for k in seg_keys},
        })
    return out


@router.get("/months")
def list_months(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
    filter: str = "pump",
    sport: str = "all",
) -> list[dict]:
    """Verfügbare Monate (YYYY-MM) mit Anzahl, neueste zuerst — für den Filter."""
    q = db.query(models.Session.started_at).filter(
        models.Session.user_id == user.id, models.Session.deleted.isnot(True))
    if (sc := _sport_cond(sport)) is not None:
        q = q.filter(sc)
    q, _ = _apply_pump_filter(q, user, filter)
    rows = q.all()
    counts: dict[str, int] = {}
    for (ts,) in rows:
        if ts is None:
            continue
        key = f"{ts.year:04d}-{ts.month:02d}"
        counts[key] = counts.get(key, 0) + 1
    return [{"month": k, "count": counts[k]} for k in sorted(counts, reverse=True)]


# --- Spot-Entwicklung (Verlauf): eigene Spots + Bulk-Tracks für die Karten-Animation ---
# WICHTIG: vor der /{session_id}-Route definieren, sonst matcht "my-spots"/"spot-tracks"
# als session_id (int) -> 422.
@router.get("/my-spots")
def my_spots(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Alle Gewässer/Spots des Nutzers (ALLE Sessions, auch GPS-only), neueste zuerst.

    AUSSORTIERTE Sessions zaehlen nicht mit (`is_pumpfoil = False`): wer eine Aufnahme als
    „kein Pumpfoil" markiert hat, will den Ort nicht weiter in seiner Spot-Liste sehen. Gemeldet
    22.08. („noch ein aussortierter Spot (Burgweiler(1)) vorhanden"). NULL bleibt drin — das sind
    die noch nicht klassifizierten, die gehoeren dem Nutzer weiterhin. GPS-only bleibt ebenfalls
    drin, das ist eine Frage der Sensorik und nicht der Sportart.
    """
    from datetime import datetime
    rows = (
        db.query(models.Session.place_name, func.count(), func.max(models.Session.started_at),
                 func.max(models.Session.spot_id))
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                models.Session.is_pumpfoil.isnot(False),
                models.Session.place_name.isnot(None), models.Session.place_name != "")
        .group_by(models.Session.place_name).all()
    )
    rows.sort(key=lambda r: r[2] or datetime.min, reverse=True)
    return [{"spot": p, "count": int(n), "spot_id": sid} for p, n, _, sid in rows]


@router.get("/my-spots-stats")
def my_spots_stats(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Home › Homespot › „Meine Spots" (Jan, 03.11.2026): jeder Spot mit eigenen Sessions und ein paar Zahlen
    (Sessions, erste/letzte, On-Foil-Zeit/-Strecke, Laeufe, Pumps), zuletzt besuchte zuerst. Gezaehlt wie `my_spots`:
    aussortierte Aufnahmen (`is_pumpfoil = False`) nicht, GPS-only und jede Sportart schon; nur Spots mit id."""
    from sqlalchemy import case, or_
    from ..sportarten import FOIL, SPORTS
    from ..sportprofil import profil
    S, AR, Sp = models.Session, models.AnalysisResult, models.Spot
    # On-Foil-Zeit/-Strecke nur aus Sportarten MIT Foil, Pumps nur aus denen mit Pump-Zahlen (Jan, 04.11.2026: Burgweiler 3
    # zeigte 466 Pumps aus einer Kite-ATB-Session). Ohne Sportart gilt Pumpfoil, wie ueberall.
    mit_foil = [sp for sp in SPORTS if FOIL.get(sp, True)]
    mit_pumps = [sp for sp in SPORTS if profil(sp).get("pumpzahlen") is not False]
    ist_foil = or_(S.sport_class.is_(None), S.sport_class.in_(mit_foil))
    ist_pump = or_(S.sport_class.is_(None), S.sport_class.in_(mit_pumps))
    rows = (
        db.query(S.spot_id, Sp.name, Sp.water_name, func.count(S.id), func.min(S.started_at), func.max(S.started_at),
                 func.coalesce(func.sum(case((ist_foil, AR.foiling_time_s), else_=0)), 0),
                 func.coalesce(func.sum(case((ist_foil, AR.foiling_distance_m), else_=0)), 0),
                 func.coalesce(func.sum(AR.num_runs), 0),
                 func.coalesce(func.sum(case((ist_pump, PA.col_pump_count()), else_=0)), 0),
                 func.count(case((ist_foil, S.id))))
        .join(Sp, Sp.id == S.spot_id).outerjoin(AR, AR.session_id == S.id)
        .filter(S.user_id == user.id, S.deleted.isnot(True), S.is_pumpfoil.isnot(False),
                S.status.notin_(("recording", "live")), Sp.merged_into.is_(None))
        .group_by(S.spot_id, Sp.name, Sp.water_name).all()
    )
    rows.sort(key=lambda r: r[5] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    # Sportarten je Spot, meiste Sessions zuerst — die Seite zeigt sie, wenn sie vom eigenen Standard abweichen.
    sports: dict[int, list[str]] = {}
    for sid, sp, _n in (db.query(S.spot_id, S.sport_class, func.count(S.id))
                        .filter(S.user_id == user.id, S.spot_id.isnot(None), S.deleted.isnot(True),
                                S.is_pumpfoil.isnot(False), S.status.notin_(("recording", "live")))
                        .group_by(S.spot_id, S.sport_class).order_by(func.count(S.id).desc()).all()):
        sports.setdefault(sid, []).append(sp)
    return [{"spot_id": sid, "name": name, "water": water, "sessions": int(n), "first": a.isoformat() if a else None,
             "last": b.isoformat() if b else None, "time_s": round(float(zeit or 0), 1),
             "distance_m": round(float(dist or 0), 1), "runs": int(runs or 0), "pumps": int(pumps or 0),
             "sports": sports.get(sid, []), "foil_sessions": int(nfoil or 0)}
            for sid, name, water, n, a, b, zeit, dist, runs, pumps, nfoil in rows]


@router.get("/spot-mine")
def spot_mine(spot_id: int, user: models.User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    """Hat dieser Nutzer an DIESEM Spot schon einmal aufgenommen? (fuer „Namen vorschlagen")

    Vorgabe Jan (12.09.2026): den Knopf nur zeigen, „bei spots an denen man selber auch mind.
    eine session gefahren ist (egal ob pumpfoil oder nicht oder on-foil erkannt)".

    Genau dieses „egal" macht `my-spots` als Quelle untauglich, gleich zweimal:
      1. `my-spots` laesst `is_pumpfoil = False` bewusst weg (aussortierte Orte sollen aus der
         eigenen Spotliste verschwinden) — hier sollen sie aber zaehlen.
      2. **Wichtiger:** eine Aufnahme bekommt ueberhaupt nur dann eine `spot_id`, wenn sie
         Pumpfoil IST und mindestens ein Lauf erkannt wurde (`spots.assign_one`). Wer hier war,
         aber ohne erkannten Lauf, haengt also an gar keinem Spot — er traegt nur
         `place_lat`/`place_lon`. Deshalb reicht ein Blick auf `spot_id` nicht.

    Also zwei Wege, und einer genuegt:
      · eine eigene Aufnahme traegt diese `spot_id`, ODER
      · der Startpunkt einer eigenen Aufnahme liegt IM Spot-Polygon.

    Der Punkt-in-Polygon-Test laeuft direkt in Grad. Das ist erlaubt, weil unsere Projektion
    (`spots._project`) beide Achsen nur linear skaliert — Enthaltensein bleibt dabei erhalten.
    Vorfilter ueber eine grobe Grad-Schachtel, damit nicht der ganze eigene Bestand durch Shapely
    muss.

    Geloeschte Aufnahmen zaehlen nicht.
    """
    n = (db.query(func.count()).select_from(models.Session)
         .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                 models.Session.spot_id == spot_id).scalar() or 0)
    if n:
        return {"mine": True, "sessions": int(n)}

    sp = db.get(models.Spot, spot_id)
    if sp is None or not sp.poly_wkt or sp.lat is None:
        return {"mine": False, "sessions": 0}
    try:
        from shapely import wkt as _wkt
        from shapely.geometry import Point
        poly = _wkt.loads(sp.poly_wkt)
    except Exception:  # noqa: BLE001
        return {"mine": False, "sessions": 0}
    kandidaten = (db.query(models.Session.place_lat, models.Session.place_lon)
                  .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                          models.Session.place_lat.isnot(None),
                          models.Session.place_lat.between(float(sp.lat) - 0.25, float(sp.lat) + 0.25),
                          models.Session.place_lon.between(float(sp.lon) - 0.25, float(sp.lon) + 0.25))
                  .all())
    treffer = sum(1 for la, lo in kandidaten if poly.contains(Point(float(lo), float(la))))
    return {"mine": treffer > 0, "sessions": int(treffer)}


SPOT_TRACK_MAX_PTS = 150   # je Session herunterrechnen -> Bulk-Payload bleibt klein


@router.get("/spot-tracks")
def spot_tracks(spot: str, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)) -> list[dict]:
    """Alle eigenen Sessions an einem Spot (chronologisch), je als komplette Spur
    [[lat,lon,speed_mps]] (3s-Speed aus track_geojson, heruntergerechnet). Bulk-Load für die
    Verlaufs-Animation — fixer Ausschnitt, keine Optionen; inkl. GPS-only-Sessions."""
    rows = (
        db.query(models.AnalysisResult.track_geojson, models.AnalysisResult.foiling_distance_m,
                 models.Session.id, models.Session.started_at,
                 models.AnalysisResult.segments_json)
        .join(models.Session, models.AnalysisResult.session_id == models.Session.id)
        .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                # Wie in `my_spots`: aussortierte Aufnahmen gehoeren nicht in die Animation.
                models.Session.is_pumpfoil.isnot(False),
                (models.Session.spot_id == int(spot)) if str(spot).isdigit()
                else (models.Session.place_name == spot))
        .order_by(models.Session.started_at.asc()).all()
    )
    out = []
    for gj_json, fdist, sid, ts, seg_json in rows:
        if not gj_json:
            continue
        try:
            gj = json.loads(gj_json)
        except ValueError:
            continue
        coords = (gj.get("geometry") or {}).get("coordinates") or []
        props = gj.get("properties") or {}
        speeds = (props.get("speeds") or {}).get("3") or props.get("speeds_mps") or []
        if len(coords) < 2:
            continue
        stride = max(1, -(-len(coords) // SPOT_TRACK_MAX_PTS))  # ceil-Division
        track = []
        for i in range(0, len(coords), stride):
            c = coords[i]
            sp = speeds[i] if i < len(speeds) else None
            track.append([round(c[1], 6), round(c[0], 6),
                          round(float(sp), 2) if sp is not None else None])
        # `runs`: dieselbe Spur, aber JE LAUF eine eigene Linie — und der stride nur ueber die
        # Lauf-Punkte gerechnet.
        #
        # Warum das noetig ist (Meldung eines Nutzers 31.08., Feedback #116): `track` ist die KOMPLETTE
        # Aufnahme, heruntergerechnet auf SPOT_TRACK_MAX_PTS. Bei seiner Session waren das 2087
        # Punkte -> jeder 14. — und weil zwischen den Laeufen getrieben/gepaddelt wird (bei ihm
        # 83 % aller Punkte), verbinden lange Geraden Stellen, die 14 Sekunden auseinanderliegen.
        # Zusammen mit den GPS-Ausreissern DORT (alle 12 Spruenge > 30 m lagen ausserhalb jedes
        # Laufs) sieht das aus wie ein Glitch. Gemessen an 25 Sessions, groesste gezeichnete
        # Strecke im Median/Maximum: ganze Spur 52/124 m, Laeufe aneinandergehaengt 60/206 m
        # (schlechter! die Gerade von Lauf-Ende zu Lauf-Start quert den See), je Lauf eine eigene
        # Linie **6/32 m**. Nebengewinn: dieselben 150 Punkte reichen dann fuer volle
        # 1-Hz-Aufloesung auf den Laeufen (stride 1 in 17 von 25 Sessions).
        #
        # `track` BLEIBT unveraendert — draussen laufen App-Versionen, die nur das kennen.
        # Neue Clients nehmen `runs`, wenn es nicht leer ist, sonst weiter `track`.
        runs: list[list[list]] = []
        try:
            segs = json.loads(seg_json) if seg_json else []
        except ValueError:
            segs = []
        gesamt = sum(max(0, min(g.get("i_end", 0), len(coords) - 1) - g.get("i_start", 0) + 1)
                     for g in segs)
        if gesamt >= 2:
            r_stride = max(1, -(-gesamt // SPOT_TRACK_MAX_PTS))
            for g in segs:
                a, b = g.get("i_start", 0), min(g.get("i_end", 0), len(coords) - 1)
                linie = []
                for i in range(a, b + 1, r_stride):
                    if i < 0 or i >= len(coords):
                        continue
                    c = coords[i]
                    sp = speeds[i] if i < len(speeds) else None
                    linie.append([round(c[1], 6), round(c[0], 6),
                                  round(float(sp), 2) if sp is not None else None])
                if len(linie) >= 2:
                    runs.append(linie)
        out.append({
            "session_id": sid, "started_at": ts.isoformat() if ts else None,
            "foiling_km": round((fdist or 0.0) / 1000.0, 2), "track": track, "runs": runs,
        })
    return out


def _spot_aufraeumen(db: Session, spot_id: int | None) -> bool:
    """Spot loeschen, wenn keine GUELTIGE Session mehr an ihm haengt (Vorgabe Jan, 26.08.:
    „aussortierte und geloeschte sessions sollten keine Spots erzeugen, und auch beim aussortieren
    selber ggf. den spot wieder loeschen wenn es keine anderen gueltigen sessions an dem spot mehr
    gibt danach").

    Gueltig = nicht geloescht UND nicht aussortiert (`spots.gueltig_fuer_spot`: Erkennung sagt Pumpfoil
    ODER ein Mensch hat eine andere Sportart zugeordnet; bis 16.10.2026 nur `is_pumpfoil` nicht False,
    damit fielen zugeordnete Wing-/Kite-Spots mit weg). Beim ANLEGEN war
    das schon richtig — `assign_one` vergibt einen Spot nur fuer Pumpfoil mit Laeufen —, aber beim
    nachtraeglichen Aussortieren/Loeschen blieb die Spot-Zeile stehen und tauchte als Waise auf der
    Karte auf.

    Zwei Vorsichtsmassnahmen:
      * Hat jemand eine SPOT-BESCHREIBUNG dazu geschrieben, bleibt der Spot stehen — fremde Inhalte
        loeschen wir nicht wegen einer Umklassifizierung.
      * Sessions, die noch auf den Spot zeigen (die gerade aussortierte selbst), werden vorher
        losgekoppelt, sonst haelt der Fremdschluessel die Zeile.
    Rueckgabe: True, wenn der Spot geloescht wurde.
    """
    if not spot_id:
        return False
    from ..spots import gueltig_fuer_spot
    gueltig = (db.query(models.Session.id)
               .filter(models.Session.spot_id == spot_id, gueltig_fuer_spot())
               .first())
    if gueltig is not None:
        return False
    if db.query(models.SpotNote.id).filter(models.SpotNote.spot_id == spot_id).first() is not None:
        return False
    (db.query(models.Session).filter(models.Session.spot_id == spot_id)
     .update({models.Session.spot_id: None}))
    sp = db.get(models.Spot, spot_id)
    if sp is not None:
        db.delete(sp)
    db.commit()
    return True


def _spot_nachziehen(db: Session, s: models.Session) -> None:
    """Spot-Zuordnung nachholen, wenn sie beim ersten Durchlauf noch nicht moeglich war.

    Befund 24.08.: `assign_one` lief AUSSCHLIESSLICH im Geocode-Hintergrundtask, und der stieg
    sofort aus, sobald `place_name` gesetzt war. Bei GPS-first-Uploads (Accel kommt spaeter) und
    bei noch offener Sportart-Klassifikation ist die Session in der ersten Runde aber weder
    `is_pumpfoil` noch hat sie Laeufe — `assign_one` vergibt dann nur den NAMEN und setzt
    `spot_id = None`. Danach hat niemand mehr zugeordnet, auch keine Reanalyse. Ergebnis: die
    Session haengt ohne Spot in der Karte und erscheint dort als zweiter Marker mit demselben
    Namen (belegt an Session A, „Pasohlávky", 12 Laeufe). (Fall 2026-08-24-c)

    Deshalb nach JEDER Analyse: fehlt der Spot und qualifiziert die Session inzwischen, zuordnen.
    Idempotent und billig — mit Spot passiert nichts. Seit 25.10.2026 auch fuer Sessions, die einer anderen Sportart
    zugeordnet sind (spots.spot_berechtigt).
    """
    from ..spots import ist_zugeordnet, spot_berechtigt
    if s.spot_id is not None:
        # Hat die Session einen Spot, aber ist inzwischen aussortiert (Detektor oder Admin), muss
        # der Spot geprueft werden: haengt keine gueltige Session mehr dran, ist er eine Waise.
        if s.is_pumpfoil is False and not ist_zugeordnet(s):
            _spot_aufraeumen(db, s.spot_id)
        return
    if s.place_lat is None:
        return
    ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    if not (ar and spot_berechtigt(s, ar.num_runs)):
        return
    try:
        from ..spots import assign_one
        assign_one(db, s)
    except Exception:      # Spot-Zuordnung darf niemals einen Analyse-Pfad scheitern lassen
        db.rollback()


_GEOCODE_ARBEITER = None


def _geocode_arbeiter():
    """ein Hintergrund-Arbeiter fuer Ort/Spot nach dem Import (keine Faden-Flut, s. oben)."""
    global _GEOCODE_ARBEITER
    if _GEOCODE_ARBEITER is None:
        from concurrent.futures import ThreadPoolExecutor
        _GEOCODE_ARBEITER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="geocode")
    return _GEOCODE_ARBEITER


def _geocode_place(session_id: int) -> None:
    """Gewässer-Name per OSM (Overpass) auflösen + cachen — als BACKGROUND-Task, damit der
    Session-Endpoint NICHT auf Overpass wartet (is_in kann Sekunden dauern). Eigene DB-Session.
    Punkt = Start des ersten Foiling-Laufs (nah am Ufer/Steg, sicher auf Wasser); Median-Fallback."""
    import numpy as _np

    from ..db import SessionLocal
    from ..spots import assign_one

    db = SessionLocal()
    try:
        s = db.get(models.Session, session_id)
        if s is None:
            return
        if s.place_name is not None:
            # Name steht schon (z. B. aus einem frueheren Durchlauf) -> Geocoding sparen, aber die
            # SPOT-Zuordnung trotzdem versuchen: genau hier fehlte sie bisher (s. _spot_nachziehen).
            _spot_nachziehen(db, s)
            return
        gps = storage.load_gps(s.session_uuid)
        if not gps:
            return
        # Repraesentativpunkt (Start des ersten Foiling-Laufs, nah am Ufer) fuer place_lat/lon.
        pt = None
        ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
        if ar and ar.segments_json:
            try:
                segs = json.loads(ar.segments_json)
                i0 = segs[0].get("i_start") if segs else None
                if i0 is not None and 0 <= i0 < len(gps):
                    pt = (float(gps[i0][1]), float(gps[i0][2]))
            except ValueError:
                pass
        if pt is None:
            pt = (float(_np.median([g[1] for g in gps])), float(_np.median([g[2] for g in gps])))
        s.place_lat, s.place_lon = pt
        db.commit()
        # Spot-Zuordnung (Track-Ueberlappung) setzt place_name/place_water/spot_id.
        assign_one(db, s)
        if s.place_name:
            _autojoin_spot_chat(db, s.user_id, s.place_name)
    finally:
        db.close()


def _autojoin_spot_chat(db: Session, user_id: int, place_name: str) -> None:
    """Neue Session an einem Spot -> Ersteller automatisch in den Spot-Chat aufnehmen — aber NUR,
    wenn er dort noch nie war (kein ChatRoomState). Wer bewusst verlassen hat (left=True) bleibt
    draußen. last_read_id=0 -> die bestehende Unterhaltung erscheint als ungelesen (Badge)."""
    scope = f"spot:{place_name}"
    exists = db.query(models.ChatRoomState.id).filter_by(user_id=user_id, scope=scope).first()
    if exists is None:
        # push=True: Spot-Chat gleich abonnieren (Benachrichtigungen), bis der Nutzer es abstellt.
        db.add(models.ChatRoomState(user_id=user_id, scope=scope, left=False, last_read_id=0, push=True))
        db.commit()


@router.post("/merge")
def merge_own_sessions(
    body: dict,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Mehrere EIGENE Sessions zu einer zusammenfuehren (Rohdaten + Reanalyse).
    Quellen werden archiviert (reversibel). body = {session_ids: [..]}."""
    from .. import merge
    ids = body.get("session_ids") or []
    ss = [db.get(models.Session, int(i)) for i in ids if isinstance(i, (int, float, str)) and str(i).isdigit()]
    ss = [s for s in ss if s and s.user_id == user.id and not s.deleted]
    if len(ss) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mindestens 2 eigene Sessions waehlen")
    ok, why = merge.can_merge(ss)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, why)
    # VOR dem Zusammenfuehren zaehlen, wie viele Quellen einen Teilen-Link hatten: `merge_sessions`
    # loescht die Quellen und raeumt den Token dabei ab (s. dort). Der Link war ohnehin ab dem
    # Moment tot, in dem die Quelle geloescht ist — der oeffentliche Endpunkt filtert `deleted` —,
    # das galt auch schon, bevor der Token mit geleert wurde. Neu ist nur, dass wir es SAGEN:
    # Jan, 25.09.2026: „mir wuerde ja ein hinweis beim mergen reichen".
    geteilt = sum(1 for s in ss if s.share_token)
    try:
        ns = merge.merge_sessions(db, ss)
    except ValueError as e:
        # z. B. dieselbe Zusammenfuehrung lief parallel schon und ist nicht mehr eindeutig
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"id": ns.id, "geteilte_links": geteilt}


@router.post("/{session_id}/unmerge")
def unmerge_session_endpoint(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Zusammenfuehrung wieder aufloesen: Quell-Sessions zurueckholen, gemergte entfernen."""
    from .. import merge
    s = _owned(db, user, session_id)
    try:
        sources = merge.unmerge_session(db, s)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"ids": [x.id for x in sources]}


@router.post("/{session_id}/split")
def split_session_endpoint(
    session_id: int, body: dict, background_tasks: BackgroundTasks,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Eigene Session an `t_ms` (Session-ms) in zwei Sessions teilen bzw. an `cuts` in mehrere (Nutzerwunsch
    25.10.2026: Wingfoilen und Pumpfoilen in einer Aufnahme). Original wird archiviert, s. app/split.py."""
    from .. import split
    s = _owned(db, user, session_id)
    # `t_ms` = eine Stelle, `cuts` = mehrere (n+1 Teile, 05.11.2026); hoechstens 20 Stellen.
    try:
        roh = body.get("cuts")
        t_ms = [int(x) for x in roh][:20] if isinstance(roh, list) and roh else int(body.get("t_ms"))
    except (TypeError, ValueError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "t_ms fehlt")
    geteilt = bool(s.share_token)
    try:
        sp = body.get("sports")
        teile = split.split_session(db, s, t_ms, sp if isinstance(sp, list) else None)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    background_tasks.add_task(split.teile_auswerten, [t.id for t in teile])
    return {"ids": [t.id for t in teile], "geteilter_link": geteilt}


@router.post("/{session_id}/unsplit")
def unsplit_session_endpoint(
    session_id: int,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Teilung aufheben: Original zurueck, alle Teile weg."""
    from .. import split
    s = _owned(db, user, session_id)
    try:
        orig = split.unsplit_session(db, s)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"id": orig.id}


@router.get("/merge-suggestions")
def merge_suggestions_endpoint(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> list[dict]:
    """Vorschlag NUR fuer HEUTIGE eigene Sessions, die zusammengehoeren koennten
    (aufeinanderfolgend, <=1 h Luecke). Aeltere gehen manuell ueber Vergleichen."""
    from datetime import datetime
    from .. import merge
    today = datetime.now().astimezone().date()
    out = []
    for g in merge.merge_suggestions(db, user.id):
        if max(g, key=lambda s: s.started_at).started_at.astimezone().date() != today:
            continue
        g = sorted(g, key=lambda s: s.started_at)
        out.append({
            "ids": [s.id for s in g],
            "count": len(g),
            "place": next((s.place_name for s in g if s.place_name), None),
            "date": g[0].started_at.astimezone().date().isoformat(),
            "tz": tz_name(g[0].place_lat, g[0].place_lon),   # Uhrzeiten in Spot-Ortszeit
            "sessions": [
                {"id": s.id,
                 "start": s.started_at.astimezone().isoformat(),
                 "end": merge._end(s).astimezone().isoformat()}
                for s in g
            ],
        })
    return out


# WICHTIG: DIESE ROUTE MUSS VOR `/{session_id}` STEHEN. FastAPI probiert der Reihe
# nach; steht sie danach, landet `GET /api/sessions/geteilte` in der Platzhalter-Route
# und scheitert mit 422, weil „geteilte" keine Zahl ist.
@router.get("/geteilte")
def geteilte_links(user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)) -> list[dict]:
    """Die EIGENEN Aufnahmen, fuer die gerade ein Teilen-Link existiert.

    Jans Anstoss (25.09.2026): „damit man ueberhaupt weiss was noch geteilt ist und da die links
    dann auch per knopfdruck easy wiederrufen kann … der teilen link umgeht ja auch das login auf
    die seite komplett." Man kann nur zumachen, was man sieht.

    `share_token` ist NULL, bis jemand den Teilen-Knopf drueckt — ein gesetzter Token heisst also
    wirklich „hier wurde ein Link erzeugt", nicht „koennte mal". Was wir NICHT wissen und deshalb
    auch nicht behaupten: ob ihn je jemand geoeffnet hat (kein Zugriffs-Protokoll, und eines dafuer
    anzulegen waere Tracking). Seit 29.10.2026 laeuft er nach teilen.GUELTIG ab; abgelaufene raeumt
    diese Liste gleich mit ab.

    Der Token selbst geht MIT zurueck — der Besitzer soll den Link hier auch kopieren koennen,
    ohne erst die Session zu oeffnen. Oeffentlich ist er ohnehin nur fuer den, der ihn hat.
    """
    zeilen = (db.query(models.Session)
                .filter(models.Session.user_id == user.id,
                        models.Session.share_token.isnot(None),
                        models.Session.deleted.isnot(True))
                .order_by(models.Session.started_at.desc()).all())
    zeilen = [s for s in zeilen if not teilen.aufraeumen(db, s)]
    return [{
        "id": s.id,
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "tz": tz_name(s.place_lat, s.place_lon),
        "place_name": s.place_name,
        "sport": s.sport,
        "path": f"/s/{s.share_token}",
        "gueltig_bis": teilen.gueltig_bis(s).isoformat() if teilen.gueltig_bis(s) else None,
    } for s in zeilen]


def _session_events(db: Session, s: models.Session, user_id: int) -> list | None:
    try:
        from .. import teams as _teams
        return _teams.session_events(db, s, user_id)
    except Exception:  # noqa: BLE001 — die Session-Seite darf daran nie scheitern
        logging.getLogger(__name__).exception("session_events fuer Session %s", s.id)
        return None


def _detail_out(db: Session, s: models.Session, user: models.User, *, ort_echt: bool, events: list | None,
                quelle: str | None = None, likes: tuple[int, bool, int]) -> SessionOut:
    """Volle Detail-Antwort — fuer GET /sessions/{id} und fuer alles, was die Session aendert und neu rechnet (`_nach_aenderung`)."""
    from .. import kommentare
    like_count, liked, comment_count = likes
    out = _session_out(
        s, with_analysis=True, owned=(s.user_id == user.id),
        owner_name=owner_label(s.user.display_name, s.user.id) if s.user else None,
        owner_avatar_url=s.user.avatar_url if s.user else None,
        ort_echt=ort_echt,
    )
    out.foil = _resolve_foil(db, s)
    out.setup = _resolve_setup(db, s, s.user_id == user.id)
    # Uhr-/Geräte-Bezeichnung der Aufnahme (nur Detailansicht — ein gezielter Lookup, kein N+1).
    if s.device_id:
        dev = db.get(models.DeviceToken, s.device_id)
        # label kann eine lange partNumber-Gruppe sein (z. B. "fēnix® 6X Pro / 6X Sapphire / …").
        # Fürs Badge nur den ersten (repräsentativen) Teil vor dem "/".
        lbl = _geraet_name(dev.label, dev.platform, dev.part_number) if dev else None
        out.device_label = mit_garmin_marke(lbl.split("/")[0].strip(), dev.platform) if lbl else None
    elif import_geraet(s.session_uuid, s.device_model):
        out.device_label = s.device_model
    out.device_model = s.device_model  # Aufnahme-Gerät (Modell + OS) — nur zur Fehlersuche
    # Events, fuer die diese Session zaehlt (Wertung je Lauf, 16.11.2026): Kennzeichen + Event-Kategorie-Dropdown.
    out.events = events
    out.app_version = s.app_version    # App-Version DIESER Aufnahme (Fehlersuche, s. models.py)
    # Kreisel vorhanden? Ein gezielter Treffer, kein Zählen — die Oberfläche will nur wissen, ob
    # es die Lage-Ansicht überhaupt geben kann. `device_model` taugt dafür NICHT: das setzen die
    # Uhren-Apps auch ("Watch7,12 · watchOS 26.6").
    out.has_gyro = db.query(models.IngestChunk.id).filter(
        models.IngestChunk.session_id == s.id, models.IngestChunk.kind == "gyro").first() is not None
    if s.user_id == user.id:
        teilen.aufraeumen(db, s)         # abgelaufener Link -> weg, als haette er ihn widerrufen
        out.share_token = s.share_token  # nur der Besitzer sieht den (ggf. gesetzten) Teilen-Token
        out.share_gueltig_bis = teilen.gueltig_bis(s)
    # Endzeit für die Anzeige: viele (chunk-hochgeladene) Sessions haben kein ended_at.
    # Aus dem letzten GPS-Zeitstempel ableiten (nur Anzeige, nicht persistiert).
    if out.ended_at is None and s.started_at is not None:
        gps = storage.load_gps(s.session_uuid)
        if gps and gps[-1] and gps[-1][0]:
            out.ended_at = out.started_at + timedelta(milliseconds=int(gps[-1][0]))   # out: ggf. verschoben
    # Like-Zustand (oben schon berechnet, in den ETag eingeflossen).
    out.like_count = like_count
    out.liked = liked
    out.comment_count = comment_count
    out.comments_off = kommentare.aus(s.user)
    # nur echte Zusammenfuehrungen (sonst zeigen Web und Apps „Aufloesen" an einer normalen Aufnahme mit Doppel, s. merge.py)
    from ..merge import ist_zusammengefuehrt
    out.merged_count = int(db.query(func.count()).select_from(models.Session)
                           .filter(models.Session.merged_into == s.id).scalar() or 0) if ist_zusammengefuehrt(s) else 0
    out.split_from = s.split_from
    _garmin_varianten(db, s, out, quelle, owned=(s.user_id == user.id), ort_echt=ort_echt)
    out.aufnahmen = _aufnahmen(db, s, out)
    if s.split_from is not None:
        out.split_teile = [x.id for x in db.query(models.Session)
                           .filter(models.Session.split_from == s.split_from, models.Session.deleted.is_(False))
                           .order_by(models.Session.started_at).all()]
    return out


def _nach_aenderung(db: Session, s: models.Session, user: models.User) -> SessionOut:
    """Antwort nach Zuschnitt, Aussortieren, Zurueckholen, Neurechnen: dieselbe wie beim Laden. Web und iOS uebernehmen sie
    direkt als neue Session — mit der blossen `_session_out` fehlten danach Name, Geraet, Foil, Likes, Events und bei
    getrennten Sessions „Trennung aufheben“ (Befund 25.12.2026)."""
    from .. import blocks, kommentare
    lk, mine = blocks.session_likes(db, [s.id], user)
    return _detail_out(db, s, user, ort_echt=_sieht_echten_ort(db, s, user.id), events=_session_events(db, s, user.id),
                       likes=(int(lk.get(s.id, 0)), s.id in mine, kommentare.anzahl(db, [s.id], user).get(s.id, 0)))


@router.get("/{session_id}", response_model=SessionOut)
def get_session(
    session_id: int,
    background_tasks: BackgroundTasks,
    request: Request,
    response: Response,
    brett: str | None = Query(None),
    v3: str | None = Query(None),
    pumpgleit: str | None = Query(None),
    quelle: str | None = Query(None),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    # `?brett=neu` (nur Admin): Laeufe nach den Brett-Regeln ueberlagert, s. brett_vorschau.py.
    brett_neu = brett == "neu" and user.is_admin
    # `?v3=<kandidat>` (nur Admin): Analyse mit einem v3-Kandidatenmodell, nur lesend, s. v3_vorschau.py.
    v3_name = v3 if (v3 and user.is_admin) else None
    # `?pumpgleit=1` (nur Admin): Pumps/Gleitphasen nach pg-1 ueberlagert, nichts gespeichert, s. pumpgleit_vorschau.py.
    pg_neu = pumpgleit == "1" and user.is_admin
    # Zusammengefuehrt/verknuepft (merge.py, garmin.nach_eigener_aufnahme): alte Links (Benachrichtigungen, geteilte
    # Adressen, Feed-Cache) fuehren auf die Session, in der sie jetzt steckt (05.11.2026). fetch folgt dem 307 selbst.
    _alt = db.get(models.Session, session_id)
    if _alt is not None and _alt.deleted and _alt.merged_into and not user.is_admin:
        _q = f"?{request.url.query}" if request.url.query else ""
        raise HTTPException(status.HTTP_307_TEMPORARY_REDIRECT, headers={"Location": f"/api/sessions/{_alt.merged_into}{_q}"})
    # Admin darf alles sehen (auch gelöschte) — sonst kann er Wiederherstellung nicht beurteilen.
    if user.is_admin:
        s = db.get(models.Session, session_id)
        if s is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
        # eigene Sperre gilt auch fuer Admins (06.12.2026, app/blocks.py)
        from .. import blocks as _blocks
        if s.user_id != user.id and s.user_id in _blocks.ids_fuer(db, user):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    else:
        s = _readable(db, session_id, user)
    # Age-Gate (unter 13): fremde Sessions NUR ansehen ist erlaubt (read-only, wie Spots) — gesperrt
    # sind Feed-Navigation (community.router), Likes/Votes (Schreiben) und Chaträume (chat.router).
    # ETag/304 (PWA-Caching): Stempel aus updated_at + Like-Zustand (Likes bumpen updated_at
    # nicht, sonst wäre der Like-Count aus dem Cache veraltet). Passt If-None-Match -> 304 ohne
    # das schwere Detail (Track/Segmente/Accel/GPS) zu bauen. Browser liefert dann seine Kopie.
    # 4a: In-Progress-Session (recording/live) mit vorhandener GPS, aber noch ohne Analyse -> beim
    # Öffnen der Detailseite eine gps_only-Vorabanalyse im Hintergrund triggern (final=False), damit
    # der Nutzer nicht auf eine leere Seite schaut. MUSS VOR dem ETag/304-Return stehen: sonst
    # antwortet der Poll dauerhaft 304 (updated_at ändert sich ohne Analyse nie) -> Trigger feuert
    # nie -> Deadlock. Nur Besitzer, nur mit GPS-Chunks, nur wenn (noch) kein Ergebnis existiert.
    if s.user_id == user.id and s.status in ("recording", "live"):
        has_gps = db.query(models.IngestChunk.id).filter_by(session_id=s.id, kind="gps").first() is not None
        # Frueher stand hier `s.result is None`, die Vorabanalyse lief also GENAU EINMAL. Wer eine
        # Session waehrend des Uploads oeffnete, sah danach fuer immer den Stand dieses Moments —
        # belegt an einer Apple Watch mit leerem Akku: 4 statt 13 Laeufe, und nichts deutete darauf
        # hin, dass die Zahl nur ein Zwischenstand war. Jetzt wird auch nachgerechnet, wenn seit
        # der letzten Analyse Chunks angekommen sind (Jan, 06.09.: „immer wenn zusaetzliche Daten
        # ankamen dann nochmal neu die ganze Analyse"). `updated_at` ist der Zeitpunkt der letzten
        # Analyse — sie schreibt in die Session-Zeile, ein Chunk-Upload nicht.
        from .ingest import _analyze_in_background, _nachrechnen_faellig
        # Erste Vorschau sofort (sonst schaut der Nutzer auf eine leere Seite); danach nur noch,
        # wenn seit der letzten Analyse Chunks angekommen sind UND der Upload zur Ruhe gekommen
        # oder vollstaendig ist — dieselbe Regel wie beim Chunk-Empfang. Ohne die zweite Haelfte
        # wuerde der Poll dieser Seite waehrend eines Uploads bei jedem Durchlauf eine komplette
        # Analyse ausloesen.
        if has_gps and (s.result is None or _nachrechnen_faellig(db, s)):
            # Schon abgeschlossen (spaete Chunks, s. `_nachrechnen_faellig`) -> final rechnen.
            background_tasks.add_task(_analyze_in_background, s.id, s.status == "analyzed")
    # SICHERHEITSNETZ (15.09.2026): eine Session, die `/complete` bekommen hat, deren FINALE
    # Analyse aber gestorben ist, kam bisher NIE mehr weiter — es gab keinen Weg zurueck.
    # Sie stand fuer immer als „wird verarbeitet" in der Liste, ohne Benachrichtigung und ohne
    # Auto-Zuschnitt. Genau so passiert an #8517 und Session A (beide 15.09.), als zwei Analysen (Fall 2026-09-15-e)
    # gleichzeitig die Ergebniszeile anlegen wollten. Die Ursache ist behoben (s. run_analysis),
    # aber ein Weg zurueck muss es geben — sonst kostet der naechste unbekannte Fehler wieder
    # eine Aufnahme. Der Lauf setzt `analyzed` und hoert damit von selbst auf.
    #
    # ERST NACH EINER RUHEFRIST (14.10.2026): vorher griff das Netz bei JEDEM Abruf einer
    # `complete`-Session — auch zwei Sekunden nach `/complete`, waehrend dessen finale Analyse
    # noch lief. Belegt an #16754: `/complete` 23:47:32, Detail-Abruf der App 23:47:34 -> zweite
    # finale Analyse daneben, bei haengendem Overpass gut eine Minute lang doppelt. Die Apps
    # fragen alle paar Sekunden ab, das konnte sich stapeln. `updated_at` setzt `/complete`
    # selbst und jede Analyse; steht es laenger als die Frist still, ist die Analyse tot.
    elif (s.user_id == user.id and s.status == "complete"
          and _complete_haengt(s)):
        import logging as _logging

        from .ingest import _analyze_in_background
        _logging.getLogger(__name__).info(
            "sessions: %s haengt auf 'complete' — finale Analyse nachgeholt", s.id)
        background_tasks.add_task(_analyze_in_background, s.id, True)
    # 06.12.2026 („blockieren soll alles, auch rueckwirkend …"): Likes gesperrter Konten zaehlen nicht (app/blocks.py).
    from .. import blocks
    _lk, _mine = blocks.session_likes(db, [s.id], user)
    like_count = int(_lk.get(s.id, 0))
    liked = s.id in _mine
    from .. import kommentare
    comment_count = kommentare.anzahl(db, [s.id], user).get(s.id, 0)
    dv = int((s.updated_at or s.created_at).timestamp()) if (s.updated_at or s.created_at) else 0
    if zeitverbergen.gilt(s.user, user.id):
        dv = zeitverbergen.stempel(dv)   # R2-G2: das ETag ist fuer jeden lesbar
    # `_OUT_VERSION` MUSS mit ins ETag: es beschreibt die FORM der Antwort, nicht die Daten.
    # Ohne das bekommt ein Client, dessen Session sich nicht geaendert hat, ewig 304 und behaelt
    # seinen alten Rumpf — ein NEUES FELD kommt bei ihm dann nie an, egal wie oft er neu laedt
    # oder die PWA aktualisiert. Genau das ist am 02.09. passiert: `start_attempts` steckte im
    # Server, im frischen Bundle und im Service Worker, aber die Detailseite zeigte weiter
    # „4 Laeufe" statt „4/4" — der Server antwortete auf das If-None-Match brav mit 304.
    # Foil/Setup gehoeren ebenfalls hinein: sie stehen in eigenen Tabellen, und eine Umbenennung
    # im Katalog aendert die Session nicht. Ohne das zeigte die Detailseite nach der
    # Zusammenfuehrung „Gong TRAIL V3 / V3 ATMO PERF" weiter den alten Namen (Jans Befund 04.10.).
    import zlib as _zlib
    # Echter Ort fuer Besitzer und Freunde (18.11.2026): haengt am Betrachter -> ins ETag, sonst bekaeme ein neuer Freund
    # per 304 weiter die versetzte Fassung.
    _ort_echt = _sieht_echten_ort(db, s, user.id)
    _events = _session_events(db, s, user.id)
    _ausr = json.dumps([_resolve_foil(db, s), _resolve_setup(db, s, s.user_id == user.id), _events,
                        (s.result.sprint_json if s.result else None)],
                       sort_keys=True, default=str)
    etag = f'W/"{_OUT_VERSION}-{dv}-{like_count}-{int(liked)}-c{comment_count}{"k" if kommentare.aus(s.user) else ""}-{_zlib.crc32(_ausr.encode()):08x}{"-brett" if brett_neu else ""}{("-v3" + v3_name) if v3_name else ""}{"-pg" if pg_neu else ""}{PA.etag_teil()}{"-oe" if _ort_echt else ""}{"-qa" if quelle == "app" else ""}"'
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "private, no-cache"})
    # Gewässer-Name per OSM auflösen — im HINTERGRUND (nicht blockierend). place_name is None
    # = noch nicht (oder zuletzt fehlgeschlagen). Der Task setzt den Namen; er erscheint beim
    # nächsten Laden. So kommt die Session sofort zurück (Overpass/is_in kann Sekunden dauern).
    if s.place_name is None:
        background_tasks.add_task(_geocode_place, s.id)
    out = _detail_out(db, s, user, ort_echt=_ort_echt, events=_events, quelle=quelle, likes=(like_count, liked, comment_count))
    if brett_neu:
        from .brett_vorschau import ueberlagern
        ueberlagern(db, s, out)
    if v3_name:
        from .v3_vorschau import ueberlagern as v3_ueberlagern
        v3_ueberlagern(s, out, v3_name, _session_out)
    if pg_neu:
        from .pumpgleit_vorschau import ueberlagern as pg_ueberlagern
        pg_ueberlagern(db, s, out)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "private, no-cache"
    return out


@router.post("/{session_id}/share")
def create_share_link(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Öffentlichen Teilen-Link für die EIGENE Session erzeugen (idempotent — bestehenden wiederverwenden).
    Jeder mit dem Link sieht die Session read-only ohne Login."""
    s = _owned(db, user, session_id)   # nur eigene Sessions (wirft 404 sonst)
    teilen.aufraeumen(db, s)           # abgelaufen -> neu wuerfeln statt den alten wiederzubeleben
    if not s.share_token:
        s.share_token = secrets.token_urlsafe(12)
        s.share_created_at = datetime.now(timezone.utc)
        db.commit()
    bis = teilen.gueltig_bis(s)
    return {"token": s.share_token, "path": f"/s/{s.share_token}",
            "gueltig_bis": bis.isoformat() if bis else None}


@router.delete("/{session_id}/share")
def revoke_share_link(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Teilen-Link widerrufen — der Link funktioniert danach nicht mehr."""
    s = _owned(db, user, session_id)
    s.share_token = None
    s.share_created_at = None
    db.commit()
    return {"ok": True}


@public_router.get("/session/{token}")
def public_shared_session(token: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Öffentliche, read-only Session-Ansicht über den Teilen-Token — KEIN Login.
    Liefert dieselben reichen Daten wie die Detailansicht (Track/Karte/Segmente/Puls/Pumps/Foto-URLs/
    Bezeichnung/Foil/Uhr) plus die Fotoliste. Nur die EINE Session; keine owner-only Aktionen."""
    s = (db.query(models.Session)
         .filter(models.Session.share_token == token, models.Session.deleted.isnot(True))
         .first())
    if s is None or teilen.aufraeumen(db, s):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein geteilter Link (oder widerrufen)")
    # Gemeldete Sessions und die gesperrter Konten auch nicht ueber den Teilen-Link (R2-G6, wie `_readable`).
    if s.flagged or (s.user is not None and s.user.blocked):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein geteilter Link (oder widerrufen)")
    out = _session_out(
        s, with_analysis=True, owned=False,
        owner_name=owner_label(s.user.display_name, s.user.id) if s.user else None,
        owner_avatar_url=s.user.avatar_url if s.user else None,
    )
    out.foil = _resolve_foil(db, s)
    out.setup = _resolve_setup(db, s, False)   # Teilen-Link: nie der Besitzer
    if s.device_id:
        dev = db.get(models.DeviceToken, s.device_id)
        lbl = _geraet_name(dev.label, dev.platform, dev.part_number) if dev else None
        out.device_label = mit_garmin_marke(lbl.split("/")[0].strip(), dev.platform) if lbl else None
    elif import_geraet(s.session_uuid, s.device_model):
        out.device_label = s.device_model
    out.device_model = s.device_model
    out.app_version = s.app_version
    if out.ended_at is None and s.started_at is not None:
        gps = storage.load_gps(s.session_uuid)
        if gps and gps[-1] and gps[-1][0]:
            out.ended_at = out.started_at + timedelta(milliseconds=int(gps[-1][0]))   # out: ggf. verschoben
    out.like_count = int(db.query(func.count()).select_from(models.SessionLike)
                         .filter_by(session_id=s.id).scalar() or 0)
    out.liked = False
    out.share_token = None   # den Token NICHT im öffentlichen Payload zurückspiegeln
    out.owner_id = None      # kein Link auf die Foiler-Seite: die verlangt eine Anmeldung
    photos = [{"id": p.id, "url": p.url, "thumb_url": media.thumb_url(p.url)}
              for p in db.query(models.SessionPhoto)
              .filter_by(session_id=s.id, blocked=False, freigabe_offen=False).order_by(models.SessionPhoto.id).all()]
    data = out.model_dump(mode="json")
    data["photos"] = photos
    data["videos"] = filter_videos(
        [{"id": v.id, "youtube_url": v.youtube_url}
         for v in db.query(models.SessionVideo)
         .filter_by(session_id=s.id, blocked=False, freigabe_offen=False).order_by(models.SessionVideo.id).all()],
        request)
    return data


@router.get("/{session_id}/share.png")
def share_card(
    session_id: int,
    color: str = "cyan",
    stats: str | None = None,
    # navy | transparent | satellit | karte. Die beiden Karten-Werte legen einen echten
    # Kartenausschnitt unter das Bild (Esri-Luftbild bzw. OpenStreetMap, dieselben Ebenen wie in
    # der PWA) und brennen die Quellennennung hinein — Freigabe Jan, 16.09.2026.
    bg: str = "navy",
    # Schleier ueber der Karte. <0 = automatisch aus der gemessenen Helligkeit des
    # Ausschnitts (s. sharecard._schleier); der Regler im Teilen-Dialog setzt ihn fest.
    dim: float = -1.0,
    track: int = 1,
    title: str = "",
    shade: str = "light",
    highlight: int = -1,   # einzelnen Lauf hervorheben (0-basiert); <0 = alle
    # Sprache der Beschriftung. Der Client schickt seine UI-Sprache mit — sie ist das, was der
    # Mensch gerade sieht; ohne Angabe gilt die Profilsprache. Bis 13.09.2026 gab es den
    # Parameter nicht und die Karte war fuer ALLE deutsch beschriftet.
    lang: str | None = None,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Teilbare Social-Media-Card (PNG). color=cyan|speed|hr, stats=komma-Keys,
    bg=navy|transparent (transparent = nur Elemente, fuers Foto-Compositing im Client)."""
    from fastapi.responses import Response
    from .. import sharecard

    # Teilen nur der EIGENEN Sessions (Admin darf zwecks Debug auch fremde).
    s = db.get(models.Session, session_id) if user.is_admin else _owned(db, user, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    ar = db.query(models.AnalysisResult).filter_by(session_id=session_id).first()
    if ar is None or not ar.track_geojson:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Track-Daten")
    # "none" = bewusst KEINE Stat-Boxen (leer/None hieße Default=alle) — Fix „alle abgewählt → alle sichtbar".
    stat_keys = [] if stats == "none" else ([k for k in (stats.split(",") if stats else []) if k] or None)
    rings = _wasser_silhouette(db, ar)
    if _ort_verborgen(s):
        # „Ort verbergen" (Security-Review 29.10.2026): die Karte ist zum oeffentlichen Teilen da. Spur
        # nach Point Nemo, Name Point Nemo, keine Wasser-Silhouette (die Uferform ist der Ort) — Kartenkacheln
        # zeigen dort leeres Meer. Nur Kopien, gespeichert bleibt die Wahrheit.
        from types import SimpleNamespace
        ar = SimpleNamespace(**{**{c.key: getattr(ar, c.key) for c in models.AnalysisResult.__table__.columns},
                                "track_geojson": json.dumps(_spur_fuer_ausgabe(ar, True))})
        s = SimpleNamespace(**{c.key: getattr(s, c.key) for c in models.Session.__table__.columns},
                            user=s.user)
        s.place_name, s.place_water = ortverbergen.NEMO_NAME, None
        rings = None
    ttl = (title or "").strip()[:40] or None
    sh = shade if shade in ("light", "dark") else "light"
    info: dict = {}
    png = sharecard.render_share_png(s, ar, rings, color=color, stats=stat_keys, bg=bg,
                                     track=bool(track), title=ttl, shade=sh,
                                     highlight=highlight if highlight >= 0 else None,
                                     lang=(lang or user.language), dim=(None if dim < 0 else dim), info=info)
    kopf = {"Cache-Control": "private, max-age=300"}
    # Bei automatisch bestimmtem Schleier den verwendeten Wert mitschicken — der Teilen-Dialog
    # setzt damit seinen Helligkeitsregler an die gemessene Stelle (Jan, 16.09.2026: „wir haben
    # einen slider fuer die helligkeit bei bilder, den bitte auch fuer die karte verwenden").
    if "dim" in info:
        kopf["X-Card-Dim"] = str(info["dim"])
    art = "image/jpeg" if info.get("format") == "jpeg" else "image/png"
    return Response(content=png, media_type=art, headers=kopf)


@router.get("/{session_id}/neighbors")
def session_neighbors(
    session_id: int,
    scope: str = "mine",
    spot: str | None = None,
    sport: str = "all",
    accel_only: bool = False,
    filter: str | None = None,
    month: str | None = None,
    foil_id: int | None = None,
    name: str | None = None,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Vorherige/nächste Session (nach Startzeit) — für die Detail-Navigation, ohne die ganze
    Liste zu laden.

    Die Nachbarn folgen GENAU der Liste, aus der man gekommen ist (Jan, 17.09.2026: „wenn ich
    auf meine bin, mit nur Accel, dann auch bei meinen nur Accel die frühere oder nächste
    Session … wenn ich aber an diesem Spot bin, die nächste an meinem Spot von allen Fahrern").
    Die Parameter heißen deshalb wie die der Listen-Endpunkte:

    - `scope="mine"` (Default) + `filter`/`month`/`accel_only`/`foil_id` -> eigene Sessions,
      identisch zu `GET /api/sessions`.
    - `scope="all"` oder gesetztes `spot` -> community-sichtbare Sessions ALLER Fahrer,
      identisch zu `GET /api/community/sessions` (inkl. `sport`, `accel_only`, `name`).

    OHNE Parameter bleibt es beim bisherigen Verhalten (eigene Sessions, gleiche Art wie die
    aktuelle) — ältere App-Versionen fragen genau so und ändern sich nicht.
    """
    s = db.get(models.Session, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")

    if scope in ("all", "friends") or spot:
        # Fremde Fahrer: dieselben Sichtbarkeits- und Sportfilter wie der Community-Feed.
        base = _community(db.query(models.Session.id), user.id, accel_only, sport)
        if scope == "friends":
            # Liste „Freunde" (15.10.2026): ich + meine Freunde, wie `?friends=1` an der Liste.
            from ..freunde import freund_ids
            base = base.filter(models.Session.user_id.in_(freund_ids(db, user.id) | {user.id}))
        if spot:
            base = base.filter(_spot_cond(spot, db))
        if name:
            base = base.filter(_such_alles(name, [models.User.display_name]))
        if foil_id:
            base = base.filter(models.Session.foil_id == foil_id)
        if name:
            # S-043/R2-G5: die Namenssuche zeigt je fremdem Fahrer hoechstens NAMENSSUCHE_PRO_NUTZER Sessions — die
            # Nachbarn bleiben in genau dieser Liste, sonst blaettert man per „weiter" durch alle Sessions einer Person.
            from .community import NAMENSSUCHE_PRO_NUTZER, NAMENSSUCHE_VORRAT, _feed_ordnung
            je: dict[int, int] = {}
            erlaubt = []
            for i, o in (base.with_entities(models.Session.id, models.Session.user_id)
                         .order_by(_feed_ordnung(db).desc()).limit(NAMENSSUCHE_VORRAT).all()):
                if o != user.id:
                    je[o] = je.get(o, 0) + 1
                    if je[o] > NAMENSSUCHE_PRO_NUTZER:
                        continue
                erlaubt.append(i)
            base = base.filter(models.Session.id.in_(erlaubt or [-1]))
        # R2-G4: Reihenfolge wie im Feed — bei „Uhrzeit verbergen" der Tag statt der Uhrzeit, sonst grenzen die
        # Nachbarn mit sichtbarer Zeit die verborgene ein.
        from .community import _feed_ordnung
        _ord = _feed_ordnung(db)
        hier_k = db.query(_ord).filter(models.Session.id == s.id).scalar()
        paar = tuple_(_ord, models.Session.id)
        hier = (hier_k, s.id)
        older = base.filter(paar < hier).order_by(_ord.desc(), models.Session.id.desc()).first()
        newer = base.filter(paar > hier).order_by(_ord.asc(), models.Session.id.asc()).first()
        return {"older": older[0] if older else None, "newer": newer[0] if newer else None}
    else:
        # „Gleiche Art" mit der IDENTISCHEN Definition wie die Liste (inkl. persönlichem
        # Empfindlichkeits-Preset) — sonst springt man im Aussortiert-Filter zu Pump-Sessions.
        # Ohne `filter` entscheidet die aktuelle Session, welche Art gemeint ist.
        # Nur von einer EIGENEN Session aus: sonst liess sich die verborgene Uhrzeit einer fremden an den eigenen Startzeiten
        # eingrenzen (Security-Review 22.12.2026).
        if s.user_id != user.id:
            return {"older": None, "newer": None}
        sens = (user.foil_sensitivity or "normal")
        andere = filter == "other" if filter in ("pump", "other") else None
        if andere is None:
            # Die aktuelle Session selbst: gleiche Definition wie `_in_liste_cond`, nur in Python.
            s_pump = bool(s.is_pumpfoil) or (
                s.sport_source in _MENSCH_QUELLEN and (s.sport_class or "pumpfoil") != "pumpfoil")
            if not s_pump and sens != "normal":
                ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
                if ar and ar.sensitivity_json:
                    try:
                        s_pump = int((json.loads(ar.sensitivity_json).get(sens) or {}).get("num_runs") or 0) > 0
                    except (ValueError, AttributeError, TypeError):
                        pass
            andere = not s_pump
        cond, join = _in_liste_cond(user)
        base = db.query(models.Session.id).filter(
            models.Session.user_id == user.id,
            models.Session.deleted.isnot(True),
        )
        if join or accel_only:
            base = base.outerjoin(models.AnalysisResult,
                                  models.AnalysisResult.session_id == models.Session.id)
        base = base.filter(not_(cond) if andere else cond)
        if accel_only:
            base = base.filter(models.AnalysisResult.detection == "model")
        if (sc := _sport_cond(sport)) is not None:
            base = base.filter(sc)
        if foil_id:
            base = base.filter(models.Session.foil_id == foil_id)
        if month:
            try:
                m_start, m_end = _month_bounds(month)
            except (ValueError, IndexError):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "month must be YYYY-MM")
            base = base.filter(models.Session.started_at >= m_start, models.Session.started_at < m_end)

    # Sekundär nach id sortieren: zwei Sessions mit identischem Startzeitpunkt (zwei Fahrer am
    # selben Spot, gleiche Sekunde) hätten sich sonst gegenseitig übersprungen.
    hier = (s.started_at, s.id)
    paar = tuple_(models.Session.started_at, models.Session.id)
    older = base.filter(paar < hier).order_by(models.Session.started_at.desc(),
                                              models.Session.id.desc()).first()
    newer = base.filter(paar > hier).order_by(models.Session.started_at.asc(),
                                              models.Session.id.asc()).first()
    return {"older": older[0] if older else None, "newer": newer[0] if newer else None}


@router.delete("/other/all")
def delete_all_other_sessions(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Soft-Delete ALLER eigenen AUSSORTIERTEN Sessions (filter='other') auf einmal.

    Sicherheit (bewusst mehrfach abgesichert, das läuft direkt live):
    - NUR eigene Sessions (user_id == aktueller Nutzer), NUR nicht-gelöschte.
    - „Aussortiert" = exakt dieselbe Definition wie die Liste (list_sessions filter='other'):
      mit persönlichem Empfindlichkeits-Preset zählt eine Session mit preset-Läufen als Pumpfoil
      und wird hier NICHT gelöscht; sonst global is_pumpfoil IS NOT TRUE.
    - Von Besitzer/Admin einer anderen Sportart zugeordnet -> steht in der normalen Liste und wird
      hier NIE gelöscht (s. `_menschlich_zugeordnet`, Jan 14.10.2026).
    - Soft-Delete wie beim Einzel-Löschen (Tombstone bleibt, FIT-Reimport legt sie nicht neu an).
    """
    q = db.query(models.Session).filter(
        models.Session.user_id == user.id,          # NUR eigene
        models.Session.deleted.isnot(True),
    )
    q, _ = _apply_pump_filter(q, user, "other")   # NUR aussortierte, NIE menschlich zugeordnete
    rows = q.all()
    for s in rows:
        s.deleted = True
        s.share_token = None   # s. delete_session
    db.commit()
    return {"ok": True, "deleted": len(rows)}


@router.delete("/{session_id}")
def delete_session(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Soft-Delete der eigenen Session: überall ausgeblendet, aber der Tombstone
    (content_hash/started_at) bleibt -> ein erneuter Import aus einer Kontoverknuepfung legt sie nicht
    wieder an. Eine von Hand hochgeladene Datei holt sie zurueck bzw. legt sie neu an (s. import_parsed_session)."""
    _loeschen(db, _owned(db, user, session_id))
    return {"ok": True, "deleted": True}


def _loeschen(db: Session, s: models.Session) -> None:
    """Weiches Loeschen einer eigenen Session (Loesch-Knopf und „Ersetzen" beim Datei-Upload)."""
    alter_spot = s.spot_id
    s.deleted = True
    # Den Teilen-Link mit abraeumen (Jan, 25.09.2026). Der Link war schon vorher tot — der
    # oeffentliche Endpunkt filtert `deleted` —, aber der Token blieb in der Zeile stehen. Das
    # ist aus zwei Gruenden falsch: wer seine Aufnahme loescht, will sie weg haben und nicht
    # einen stillen Schluessel darauf behalten, und jede Liste „was ist von mir noch geteilt?"
    # zaehlt sonst Aufnahmen mit, die es gar nicht mehr gibt. Gilt an ALLEN vier Loesch-Wegen:
    # hier, beim Massen-Loeschen der Aussortierten, im Admin-Bereich und beim Zusammenfuehren.
    s.share_token = None
    db.commit()
    # War das die letzte gueltige Session an dem Spot? Dann faellt der Spot mit (s. _spot_aufraeumen).
    _spot_aufraeumen(db, alter_spot)


@router.post("/{session_id}/reanalyze", response_model=SessionOut)
def reanalyze(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Analyse mit der aktuellen Algorithmus-Version neu rechnen (nach Tuning).

    Zweiter Zweck seit 11.09.2026: eine haengengebliebene Aufnahme BEWUSST mit dem abschliessen,
    was da ist. `run_analysis` laeuft hier final -> `status` wird „analyzed", die Session
    verlaesst damit die Upload-Karte. Das braucht die Detailseite fuer den Knopf „jetzt
    auswerten": bis dahin gab es dort nur den Hinweis, dass nichts mehr nachkommt, aber keine
    Handlung (Jans Befund).
    """
    s = _owned(db, user, session_id)
    # Endzeit nachtragen, falls die Uhr nie ein `/complete` geschickt hat — sonst bleibt sie NULL
    # und die Session hat auf Dauer keine Dauer (und der Zuschnitt-Regler keine Laenge).
    # Wanduhr-Rechnung wie in `ingest.complete_session`: letzter GPS-Zeitstempel + Pausen.
    if s.ended_at is None and s.started_at is not None:
        lm = storage.gps_last_ms(s.session_uuid)
        if lm:
            s.ended_at = s.started_at + timedelta(milliseconds=lm + gesamt_pause_ms(s))
    run_analysis(db, s, erzwingen=bool(user.is_admin))   # festgehaltene Auswertung: nur ein Admin rechnet neu
    _spot_nachziehen(db, s)
    db.refresh(s)
    return _nach_aenderung(db, s, user)


def _export_punkte(s: models.Session):
    """Trackpunkte einer Session fuer den Datei-Export — dieselbe Achse wie die Analyse.

    Accel wird bewusst NICHT geladen (leeres Array durchgereicht): der Export braucht nur GPS,
    und `load_accel` liest sonst je Session mehrere Megabyte von der Platte.
    """
    from ..analysis.timebase import build_timebase_for_session

    tb = build_timebase_for_session(s, accel=np.empty((0, 3), dtype=np.int16))
    pts = export_track.punkte(tb.gps, s.started_at)
    if not pts:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine GPS-Daten zum Exportieren")
    return pts


def _export_sensoren(s: models.Session) -> dict:
    """Bewegungssensoren fuer den FIT-Export, im selben Fenster wie die Trackpunkte (Zuschnitt +
    aussortierte Bereiche), in FIT-Einheiten: Accel milli-g, Kreisel Grad/s, Magnetfeld Gauss.
    Achsen wie in der Analyse bzw. im Rohdaten-Export (je Kanal aus den eigenen Blockzeiten)."""
    from ..analysis.timebase import build_timebase_for_session
    from .mcp_dateien import GYRO_SCALE, _achse

    tb = build_timebase_for_session(s)
    lo, hi = tb.window_start_ms, tb.window_end_ms
    weg = list(tb.excluded_ranges or [])

    def im_fenster(t: np.ndarray) -> np.ndarray:
        m = (t >= lo) & (t <= hi)
        for a, b in weg:
            m &= ~((t >= a) & (t <= b))
        return m

    aus: dict = {}
    if tb.has_accel:
        aus["accel"] = (tb.t_accel_ms.astype(float),
                        tb.accel.astype(float) / float(s.accel_scale or 2048) * 1000.0)
    for art, laden, faktor in (("gyro", storage.load_gyro, 180.0 / np.pi / GYRO_SCALE),
                               ("mag", storage.load_mag, 1.0 / storage.MAG_SCALE / 100.0)):
        roh = laden(s.session_uuid)
        if not roh.shape[0]:
            continue
        t = _achse(s, roh, art)
        n = min(len(t), roh.shape[0])
        t, w = t[:n], roh[:n].astype(float) * faktor
        m = im_fenster(t)
        if m.any():
            aus[art] = (t[m], w[m])
    return aus


@router.get("/{session_id}/export.zip")
def export_rohdaten(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Alle Rohdaten der eigenen Session als CSV je Sensor (ZIP) — die GANZE Aufnahme, ohne
    Zuschnitt. Wunsch eines Nutzers (03.10.2026): „export all data (including accelerometer)"."""
    from . import mcp_dateien as md
    from ..analysis.timebase import build_timebase_for_session

    s = _owned(db, user, session_id)
    d = storage.session_dir(s.session_uuid)
    dateien: dict[str, bytes] = {}
    if (d / "gps").is_dir() and any((d / "gps").glob("*.json")):
        dateien["gps.csv"] = md._gps_csv(s, False)      # eigene Daten: echter Ort
    for art in ("accel", "gyro", "mag"):
        if (d / art).is_dir() and any((d / art).glob("*.bin")):
            dateien[f"{art}.csv"] = md._sensor_csv(s, art)
    if not dateien:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Rohdaten vorhanden")
    tb = build_timebase_for_session(s, accel=np.empty((0, 3), dtype=np.int16))
    m = json.loads(s.result.metrics_json) if s.result and s.result.metrics_json else {}
    meta = {
        "session_id": s.id, "started_at_utc": s.started_at, "sport": s.sport,
        "device_model": s.device_model, "app_version": s.app_version, "placement": s.placement,
        "accel_hz_requested": s.accel_hz, "accel_hz_measured": m.get("accel_hz_measured"),
        "time_base": m.get("time_base"), "accel_scale_per_g": s.accel_scale,
        "trim_ms": [s.trim_start_ms, s.trim_end_ms],
        "excluded_ranges_ms": [list(x) for x in (tb.excluded_ranges or [])],
    }
    daten = export_track.rohdaten_zip(s, dateien, meta)
    return Response(
        content=daten, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{export_track.dateiname(s, "zip")}"',
                 "Cache-Control": "private, no-store"},
    )


# Was aus dem Session-Ordner 1:1 als „Original" hinausgeht — nur diese bekannten Teile, damit
# nie etwas Abgeleitetes oder Internes mitwandert, das spaeter dazukommt.
_ORIGINAL_TEILE = ("meta.json", "gps", "accel", "gyro", "mag")


@router.get("/{session_id}/export-original")
def export_original(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Die Originaldaten UNVERAENDERT (Jan, 04.10.2026): bei einem Import die hochgeladene Datei
    Byte fuer Byte, bei einer Aufnahme unserer Apps die empfangenen Datenbloecke so, wie sie
    ankamen (das IST dort das Original, s. storage.save_original_upload). Format der Bloecke:
    docs/data-format.md im oeffentlichen Repo."""
    import io
    import zipfile

    s = _owned(db, user, session_id)
    d = storage.session_dir(s.session_uuid)
    orig = sorted(d.glob("original.*")) if d.is_dir() else []
    if orig:
        name = export_track.dateiname(s, orig[0].suffix.lstrip(".") or "bin").replace(
            f"-{s.id}.", f"-{s.id}-original.")
        return Response(
            content=orig[0].read_bytes(), media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{name}"',
                     "Cache-Control": "private, no-store"},
        )
    puffer = io.BytesIO()
    n = 0
    with zipfile.ZipFile(puffer, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for teil in _ORIGINAL_TEILE:
            p = d / teil
            if p.is_file():
                z.writestr(teil, p.read_bytes()); n += 1      # read_bytes: Bloecke koennen gepackt sein (rohpfad.py)
            elif p.is_dir():
                for f in sorted(p.iterdir()):
                    if f.is_file():
                        z.writestr(f"{teil}/{f.name}", f.read_bytes()); n += 1
        z.writestr("README.txt", (
            f"pumpfoil.org - original data of session {s.id}, unchanged.\n\n"
            "For recordings made with the Pumpfoil apps, these are the data blocks exactly as the "
            "watch or phone sent them. (For files imported before 7 August 2026 the uploaded file "
            "was not kept - then these are the converted data.) Layout: gps/<n>.json "
            "([t_ms, lat, lon, speed_mps, hr, h_acc_m] per fix), accel|gyro|mag/<n>.bin "
            "(int16 little-endian x,y,z per sample) with <n>.t0 (block start time in ms).\n"
            "Full format description: https://github.com/kechel/pumpfoil/blob/main/docs/data-format.md\n"
            "For ready-to-use CSV files, use the raw data export instead.\n"))
    if n == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Originaldaten vorhanden")
    name = export_track.dateiname(s, "zip").replace(f"-{s.id}.", f"-{s.id}-original.")
    return Response(
        content=puffer.getvalue(), media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"',
                 "Cache-Control": "private, no-store"},
    )


@router.get("/{session_id}/export.gpx")
def export_gpx(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Eigene Session als GPX (Track + Puls). Nur der Besitzer — auch Admins nicht."""
    s = _owned(db, user, session_id)
    daten = export_track.gpx_bytes(s, _export_punkte(s))
    return Response(
        content=daten, media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="{export_track.dateiname(s, "gpx")}"',
                 "Cache-Control": "private, no-store"},
    )


@router.get("/{session_id}/export.fit")
def export_fit(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Eigene Session als FIT-Aktivitaet (Garmin Connect, Strava, jedes FIT-Werkzeug)."""
    s = _owned(db, user, session_id)
    daten = export_track.fit_bytes(s, _export_punkte(s), _export_sensoren(s))
    return Response(
        content=daten, media_type="application/vnd.ant.fit",
        headers={"Content-Disposition": f'attachment; filename="{export_track.dateiname(s, "fit")}"',
                 "Cache-Control": "private, no-store"},
    )


@router.patch("/{session_id}/trim", response_model=SessionOut)
@router.put("/{session_id}/trim", response_model=SessionOut)  # PUT-Alias (Android HttpURLConnection kann kein PATCH)
def set_trim(
    session_id: int,
    body: TrimIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Session zuschneiden (ms ab Start). null/null hebt den Zuschnitt auf. Danach
    wird neu analysiert -> alle Kennzahlen beziehen sich nur auf den gewählten Teil."""
    s = _owned(db, user, session_id)
    a, b = body.trim_start_ms, body.trim_end_ms
    if a is not None and a < 0:
        a = 0
    if a is not None and b is not None and b <= a:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "trim_end_ms must be > trim_start_ms")
    s.trim_start_ms = a
    s.trim_end_ms = b
    from .. import manuell
    manuell.merken(s, "trim")
    # Vom NUTZER gesetzt: ab jetzt zaehlen Startversuche nur innerhalb dieses Fensters
    # (s. models.trim_auto). Beim Aufheben (null/null) wieder offen fuer die Automatik.
    s.trim_auto = None if (a is None and b is None) else False
    db.commit()
    run_analysis(db, s)
    _spot_nachziehen(db, s)
    db.refresh(s)
    return _nach_aenderung(db, s, user)


# --- Läufe aussortieren (Zeitfenster, nicht Index) -------------------------------------
def _shown_runs(s: models.Session, viewer: models.User | None) -> list[dict]:
    """Die Lauf-Liste, die DIESER Aufrufer in der Tabelle sieht — gleiche Auflösung wie
    _analysis_out: persönliches Empfindlichkeits-Preset (falls gecacht), sonst die
    kanonischen Segmente. Nur so trifft die vom Client geschickte Lauf-NUMMER denselben Lauf.

    `viewer` ist zwingend, weil das Preset nur in EIGENEN Ansichten überlagert wird
    (_session_out: `sens=… if owned else "normal"`). Ein Admin, der eine fremde Session
    aufräumt, sieht also die kanonischen Läufe — nähme man hier trotzdem das Preset des
    Besitzers, träfe sein Klick bei Preset light/attempts einen ANDEREN Lauf."""
    res = s.result
    if res is None:
        return []
    owned = viewer is not None and viewer.id == s.user_id
    sens = ((getattr(s.user, "foil_sensitivity", None) or "normal") if (owned and s.user) else "normal")
    if sens != "normal" and res.sensitivity_json:
        try:
            p = (json.loads(res.sensitivity_json) or {}).get(sens)
        except ValueError:
            p = None
        if p and p.get("segments"):
            return p["segments"]
    return json.loads(res.segments_json) if res.segments_json else []


def _add_window(wins: list[tuple[int, int]], a: int, b: int) -> list[tuple[int, int]]:
    """Fenster [a, b] zur Liste hinzufügen und mit überlappenden/berührenden verschmelzen.
    Damit ist zweimal dasselbe Fenster ausschließen idempotent (und ein durch eine Neuanalyse
    zerteilter Lauf ergibt am Ende EIN Fenster, keine Schnipsel-Liste)."""
    keep = [(x, y) for (x, y) in wins if y < a or x > b]
    for (x, y) in wins:
        if not (y < a or x > b):
            a, b = min(a, x), max(b, y)
    return sorted(keep + [(a, b)])


def _save_excluded(db: Session, s: models.Session, wins: list[tuple[int, int]],
                   user: models.User) -> SessionOut:
    """Fenster speichern + dieselbe Session neu analysieren (wie beim Trim)."""
    s.excluded_ranges = dump_excluded_windows(wins)
    from .. import manuell
    manuell.merken(s, "excluded_ranges")
    db.commit()
    run_analysis(db, s)
    _spot_nachziehen(db, s)
    db.refresh(s)
    # `user` MUSS mitgegeben werden (daraus `owned`): bei owned=True nimmt `_session_out` die Lauf-Liste im
    # Empfindlichkeits-Preset des BESITZERS. Ein Admin, der an einer fremden Session einen Lauf
    # aussortiert, bekaeme dann eine andere Lauf-Nummerierung zurueck, als er angeklickt hat
    # (aufgeloest wird ueber die kanonische Liste, s. `_shown_runs`) — der naechste Klick traefe
    # den falschen Lauf.
    return _nach_aenderung(db, s, user)


@router.post("/{session_id}/runs/exclude", response_model=SessionOut)
def exclude_run(
    session_id: int,
    body: ExcludeRunIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Einen Lauf ODER ein freies Zeitfenster dauerhaft aus der Auswertung nehmen (Besitzer
    ODER Admin). Beim Lauf schickt der Client die Lauf-NUMMER, gespeichert wird deren
    ZEITFENSTER — ein Index wäre nach der nächsten Neuanalyse ein anderer Lauf. Danach wird
    neu analysiert, damit Läufe/Foil-Zeit/Distanz/Pumps/Rekorde stimmen. Kein Datenverlust:
    die Rohdaten bleiben, umkehrbar."""
    s = _owned_or_admin(db, user, session_id)
    if (body.run_index is None) == (body.start_ms is None and body.end_ms is None):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Either run_index or start_ms+end_ms")

    if body.run_index is not None:
        runs = _shown_runs(s, user)
        if body.run_index < 0 or body.run_index >= len(runs):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
        seg = runs[body.run_index]
        off = s.trim_start_ms or 0   # Segment-Zeiten sind auf den Trim-Beginn re-based
        a = max(int(seg["t_start_ms"]) + off - EXCLUDE_MARGIN_MS, 0)
        b = int(seg["t_end_ms"]) + off + EXCLUDE_MARGIN_MS
    else:
        # Freies Fenster: kommt schon in Session-Koordinaten (wie trim_*), also KEIN Offset.
        if body.start_ms is None or body.end_ms is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "start_ms and end_ms required")
        a, b = max(int(body.start_ms), 0), int(body.end_ms)
        if b - a < 1000:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Range too short")
    return _save_excluded(db, s, _add_window(excluded_windows(s), a, b), user)


class PoweredKeepIn(BaseModel):
    start_ms: int          # Session-Koordinaten, wie sie in metrics["fremdkraft_laeufe"] stehen
    end_ms: int
    keep: bool = True      # True = „der zählt doch" · False = Rücknahme (wieder beurteilen lassen)


@router.post("/{session_id}/powered-runs/keep", response_model=SessionOut)
def keep_powered_run(
    session_id: int,
    body: PoweredKeepIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Einen von der Fremdkraft-Erkennung (v2) abgetrennten Lauf zurückholen — oder das wieder
    rückgängig machen (Besitzer ODER Admin, Jans Vorgabe: der Nutzer kann die Maschine immer
    überstimmen). Gespeichert wird das ZEITFENSTER des Laufs (Session-ms, wie excluded_ranges);
    danach Neuanalyse, damit Läufe/Foil-Zeit/Rekorde stimmen. Kein Datenverlust, umkehrbar."""
    s = _owned_or_admin(db, user, session_id)
    a, b = max(int(body.start_ms), 0), int(body.end_ms)
    if b - a < 1000:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Range too short")
    try:
        wins = [(int(x[0]), int(x[1])) for x in json.loads(s.fremdkraft_keep or "[]")]
    except (ValueError, TypeError, IndexError):
        wins = []
    if body.keep:
        if not any(ka < b and kb > a for ka, kb in wins):
            wins.append((a, b))
    else:
        wins = [(ka, kb) for ka, kb in wins if not (ka < b and kb > a)]
    s.fremdkraft_keep = json.dumps(sorted(wins)) if wins else None
    from .. import manuell
    manuell.merken(s, "fremdkraft_keep")
    db.commit()
    run_analysis(db, s)
    _spot_nachziehen(db, s)
    db.refresh(s)
    # owned: s. `_save_excluded` — ein Admin an fremder Session bekaeme sonst die Lauf-Liste im
    # Preset des Besitzers zurueck und damit eine andere Nummerierung als die angeklickte.
    return _nach_aenderung(db, s, user)


@router.post("/{session_id}/runs/include", response_model=SessionOut)
def include_run(
    session_id: int,
    body: IncludeRangeIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Ein aussortiertes Zeitfenster wieder in die Auswertung aufnehmen (Besitzer ODER Admin).
    range_index = Position in excluded_ranges. Danach wird neu analysiert."""
    s = _owned_or_admin(db, user, session_id)
    wins = excluded_windows(s)
    if body.range_index < 0 or body.range_index >= len(wins):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Excluded range not found")
    del wins[body.range_index]
    return _save_excluded(db, s, wins, user)


CAPTION_MAX = 30
MAX_VIDEOS_PER_SESSION = 12
# Erlaubte Video-Plattformen (Host-Suffixe). YouTube wird eingebettet (youtube-nocookie),
# Instagram/TikTok als Link-Kachel geöffnet (kein Dritt-Skript, CSP/Datenschutz).
_VIDEO_HOST_SUFFIXES = (
    "youtube.com", "youtu.be",           # YouTube (inkl. m./www.)
    "instagram.com",                      # Instagram (Reels/Posts)
    "tiktok.com",                         # TikTok (inkl. vm./www.)
)

# Legacy-Spiegel (Session.youtube_url = erstes Video) — lebt in merge.py, weil auch
# Merge/Unmerge ihn pflegen muss (sessions.py importiert merge, nicht umgekehrt).
from ..merge import sync_video_mirror as _sync_video_mirror  # noqa: E402


def _clean_youtube(raw: str | None) -> str | None:
    """Leer -> None. Sonst muss es ein Video-Link einer erlaubten Plattform sein
    (YouTube/Instagram/TikTok), https erzwungen. Name historisch (Feld heißt youtube_url)."""
    from urllib.parse import urlparse

    url = (raw or "").strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    # Backslash, Leerzeichen, Steuerzeichen und Zugangsdaten raus (Security-Review 29.10.2026): Browser lesen
    # `https://evil.de\@youtube.com` als evil.de, urlparse als youtube.com.
    teile = urlparse(url)
    if any(c in url for c in "\\ \t\r\n") or teile.username or teile.password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nur YouTube-, Instagram- oder TikTok-Links erlaubt")
    host = (teile.hostname or "").lower()
    if not any(host == h or host.endswith("." + h) for h in _VIDEO_HOST_SUFFIXES):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nur YouTube-, Instagram- oder TikTok-Links erlaubt")
    return "https://" + url.split("://", 1)[1]


def _handy_aufnahme(db: Session, s: models.Session) -> bool:
    """Kam die Aufnahme von einem HANDY-Recorder? Nur dort ist die Brett-Markierung sinnvoll.

    Zwei Merkmale, und das erste ist das verlaessliche:

    1. `placement` ist gesetzt. Das meldet der Handy-Recorder schon bei `/api/ingest/session`
       ("phone"), die Uhren-Apps melden es nie — in der Datenbank steht es bei 128 Aufnahmen und
       ist bei 7206 leer. Es ist ab der ersten Sekunde da, unabhaengig davon, welche Chunks schon
       angekommen sind.
    2. Sonst der KREISEL: den liefern ebenfalls allein die Handy-Recorder. Faengt den Fall ab,
       dass `placement` einmal auf leer gesetzt wurde — sonst waere die Aufnahme danach fuer
       immer gesperrt. `device_model` taugt als Merkmal NICHT, das setzen die Uhren-Apps auch
       ("Watch7,12 · watchOS 26.6").

    Der Kreisel ALLEIN war zu streng (Tests 21.09.): eine Aufnahme ist ein Handy-Recording,
    sobald sie angemeldet ist — die Gyro-Chunks kommen erst spaeter, und ohne Bewegungsrechte
    gar nicht.
    """
    if s.placement is not None:
        return True
    return db.query(models.IngestChunk.id).filter(
        models.IngestChunk.session_id == s.id, models.IngestChunk.kind == "gyro").first() is not None


@router.patch("/{session_id}/meta", response_model=SessionOut)
@router.put("/{session_id}/meta", response_model=SessionOut)  # PUT-Alias für Clients ohne PATCH (Android HttpURLConnection)
def set_meta(
    session_id: int,
    body: SessionMetaIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    """Eigene Beschriftung (max 30 Zeichen) + optionale YouTube-URL setzen (nur Besitzer).
    Nur mitgeschickte Felder werden geändert; "" leert das jeweilige Feld."""
    s = _owned(db, user, session_id)
    # MONTAGE-ANGABEN: jeder Besitzer, aber nur bei HANDY-Aufnahmen.
    #
    # Bis 21.09.2026 durften das nur Admins (Jan, 20.09.: „ausser admins kann ja keiner seine
    # session so markieren") — solange die Lage-Rechnung noch wackelte. Jetzt steht sie, und Jan
    # am 21.09.: „der Stand ist ok so solange der nur bei Phone-Recordings angeboten wird, dann
    # darf ab jetzt jeder selber entscheiden ob das am Board war oder nicht, falls nicht wuerden
    # wir das eh merken anhand der Daten."
    #
    # Die verbleibende Schranke ist also keine Rechte-, sondern eine SINN-Frage: an einer
    # Uhren-Session gibt es keinen Kreisel und damit keine Lage — die Markierung waere dort
    # nur eine Falle. Sie steht hier und nicht nur in der Oberflaeche, weil eine ausgeblendete
    # Schaltflaeche keine Zugriffskontrolle ist.
    if body.placement is not None or body.attitude_rot_deg is not None:
        if not _handy_aufnahme(db, s):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Nur bei Handy-Aufnahmen: ohne Kreisel gibt es keine Lage")
    placement_vorher = s.placement
    if body.placement is not None:
        wert = body.placement.strip().lower()
        if wert not in ("", "board", "phone"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "placement: board | phone | (leer)")
        s.placement = wert or None
        # Der Besitzer hat entschieden — die Brett-Automatik fasst die Aufnahme nie wieder an,
        # auch wenn er „phone" nur bestaetigt oder „board" wieder herausnimmt.
        s.placement_quelle = "nutzer"
    if body.ort_sichtbarkeit is not None:
        wert = body.ort_sichtbarkeit.strip().lower()
        if wert not in ("", "show", "hide"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "ort_sichtbarkeit: show | hide | (leer = wie im Profil)")
        # "" -> NULL: „wie im Profil". Das ist NICHT dasselbe wie "show", und genau darauf
        # beruht, dass eine spaetere Aenderung im Profil diese Aufnahme noch erreicht.
        s.ort_sichtbarkeit = wert or None
        # Doppel derselben Fahrt (Garmin Connect / eigene Aufnahme) und die Teile einer Zusammenfuehrung ziehen mit, sonst
        # taucht der Ort wieder auf, wenn eine von ihnen spaeter die sichtbare wird.
        if s.ort_sichtbarkeit == "hide":
            db.query(models.Session).filter(models.Session.merged_into == s.id, models.Session.user_id == s.user_id).update(
                {models.Session.ort_sichtbarkeit: "hide"}, synchronize_session=False)
    if body.attitude_rot_deg is not None:
        # -1 = zurueck auf AUTOMATIK (NULL). Noetig, weil `None` im Body schon „nicht
        # mitgeschickt" bedeutet und deshalb nicht zum Loeschen taugt.
        if int(body.attitude_rot_deg) < 0:
            s.attitude_rot_deg = None
        else:
            g = int(body.attitude_rot_deg) % 360
            if g not in (0, 90, 180, 270):
                raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                    "attitude_rot_deg: -1 (auto) | 0 | 90 | 180 | 270")
            # 0 ausdruecklich SPEICHERN: „ungedreht" ist eine Aussage, „automatisch" eine andere.
            s.attitude_rot_deg = g
    if body.caption is not None:
        cap = body.caption.strip()
        if len(cap) > CAPTION_MAX:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Beschriftung max. {CAPTION_MAX} Zeichen")
        s.caption = cap or None
    if body.youtube_url is not None:
        # Legacy-Feld (Apps): operiert auf dem ERSTEN Video — Wert ersetzt es (bzw. legt es an),
        # "" entfernt es. Weitere Videos (session_videos) bleiben unangetastet.
        newyt = _clean_youtube(body.youtube_url)
        first = (
            db.query(models.SessionVideo)
            .filter_by(session_id=s.id, blocked=False)
            .order_by(models.SessionVideo.id).first()
        )
        if newyt is None:
            if first is not None:
                db.delete(first)
        elif first is None:
            db.add(models.SessionVideo(session_id=s.id, user_id=user.id, youtube_url=newyt,
                                       freigabe_offen=braucht_freigabe(user)))
        elif first.youtube_url != newyt:
            first.youtube_url = newyt
            first.created_at = datetime.now(timezone.utc)
        db.flush()
        _sync_video_mirror(db, s)
    if "foil_id" in body.model_fields_set:  # explizit gesetzt (auch null = zurücksetzen)
        fid = body.foil_id or None
        if fid is not None and db.get(models.Foil, fid) is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekanntes Foil")
        s.foil_id = fid
    # Restliches Setup je Session — je null = zurück auf den Standard des Nutzers.
    if "stab_id" in body.model_fields_set:
        sid = body.stab_id or None
        if sid is not None:
            # Katalog (user_id NULL) oder EIGENER Eintrag — fremde private Bezeichnungen nicht.
            stab = db.get(models.Stab, sid)
            if stab is None or stab.user_id not in (None, user.id):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Stab")
        s.stab_id = sid
    if "board_id" in body.model_fields_set:
        bid = body.board_id or None
        if bid is not None and db.query(models.Board).filter_by(
                id=bid, user_id=user.id).first() is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekanntes Board")
        s.board_id = bid
    if body.ausruestung_ids is not None:
        from .ausruestung import ids_schreiben
        ids = {int(i) for i in body.ausruestung_ids[:20]}
        eigene = {i for (i,) in db.query(models.Ausruestung.id).filter(
            models.Ausruestung.user_id == s.user_id, models.Ausruestung.id.in_(ids or {-1}))}
        if ids - eigene:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannte Ausruestung")
        s.ausruestung_json = ids_schreiben(ids)
    if "mast_len_cm" in body.model_fields_set:
        v = body.mast_len_cm
        s.mast_len_cm = max(30, min(130, int(v))) if v else None
    if "shim_deg" in body.model_fields_set:
        v = body.shim_deg
        s.shim_deg = round(max(-5.0, min(5.0, float(v))), 1) if v is not None else None
    if "rider_weight_kg" in body.model_fields_set:
        v = body.rider_weight_kg
        if v is not None and not 20 <= int(v) <= 300:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gewicht 20-300 kg")
        s.rider_weight_kg = int(v) if v is not None else None
    # Von Hand gesetzt (app/manuell.py): geht beim Verknuepfen mit Garmin/FIT nie verloren.
    from .. import manuell
    manuell.merken(s, *[f for f in ("foil_id", "stab_id", "board_id", "mast_len_cm", "shim_deg", "rider_weight_kg")
                        if f in body.model_fields_set],
                   *(["ausruestung"] if body.ausruestung_ids is not None else []),
                   *(["placement"] if body.placement is not None else []),
                   *(["ort_sichtbarkeit"] if body.ort_sichtbarkeit is not None else []),
                   *(["attitude_rot_deg"] if body.attitude_rot_deg is not None else []))
    db.commit()
    # „Am Brett" entscheidet den Erkennungsweg (am Brett kein Handgelenk-Modell, keine Pumps) —
    # wer es NACH der Auswertung umstellt, braucht eine neue Auswertung. Ohne das blieb der alte
    # Stand stehen, bis irgendeine Reanalyse kam (Befund 03.10.2026: #10968, Session A, #12610, #12611 (Fall 2026-10-03-e)
    # zeigten Pumps aus dem Handgelenk-Modell, obwohl sie als „am Brett" markiert waren).
    if s.placement != placement_vorher and s.status == "analyzed":
        run_analysis(db, s)
    db.refresh(s)
    out = _session_out(
        s, with_analysis=True,
        owner_name=owner_label(s.user.display_name, s.user.id) if s.user else None,
        owner_avatar_url=s.user.avatar_url if s.user else None,
    )
    out.foil = _resolve_foil(db, s)
    out.setup = _resolve_setup(db, s)
    return out


@router.get("/{session_id}/raw", response_model=RawDataOut)
def get_raw(
    session_id: int,
    accel_downsample: int = 4,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> RawDataOut:
    """Rohdaten für die Labeling-/Chart-Ansicht (kolumnar, kompakt).

    GPS bleibt voll (1 Hz). Accel wird als Magnitude (+ bandpass-gefiltert fürs
    Sichtbarmachen des Pump-Rhythmus) ausgegeben und um accel_downsample reduziert,
    damit der Chart-Payload klein bleibt.
    """
    s = _owned(db, user, session_id)  # Rohdaten nur fürs eigene Labeling (nicht Community)
    gps = storage.load_gps(s.session_uuid)
    gps_t = [int(r[0]) for r in gps]
    gps_speed = [float(r[3]) if len(r) > 3 and r[3] is not None else None for r in gps]
    gps_lat = [round(float(r[1]), 6) if len(r) > 2 and r[1] is not None else None for r in gps]
    gps_lon = [round(float(r[2]), 6) if len(r) > 2 and r[2] is not None else None for r in gps]
    # ORT VERBERGEN: die Rohdaten sind der direkteste Weg an die Koordinaten — hier ist die
    # Versetzung am wichtigsten. Versetzt wird die ganze Spur auf einmal, damit die Abstaende
    # untereinander stimmen; Luecken (None) bleiben Luecken.
    if _ort_verborgen(s, _sieht_echten_ort(db, s, user.id)):
        paare = [(la, lo) for la, lo in zip(gps_lat, gps_lon) if la is not None and lo is not None]
        if paare:
            versetzt = iter(ortverbergen.versetzen(paare))
            neu_lat, neu_lon = [], []
            for la, lo in zip(gps_lat, gps_lon):
                if la is None or lo is None:
                    neu_lat.append(None); neu_lon.append(None)
                else:
                    a, b = next(versetzt)
                    neu_lat.append(round(a, 6)); neu_lon.append(round(b, 6))
            gps_lat, gps_lon = neu_lat, neu_lon

    accel = storage.load_accel(s.session_uuid)
    ds = max(int(accel_downsample), 1)
    accel_t: list[int] = []
    accel_mag: list[float] = []
    accel_band: list[float] = []
    fs_eff = float(s.accel_hz) / ds
    # Zeit je Probe von DERSELBEN Achse wie die Auswertung (echte Blockzeiten, Sensor-Pausen als Luecke). Bis 08.12.2026 hiess
    # es hier „Nummer / angeforderte Rate ab 0": Bei Uhren, die den Sensor pausieren (Wear, Nutzermeldung 08.12.: 9 von 33 min
    # mit Daten), lagen alle Bewegungsdaten zusammengeschoben am Anfang der Label-Ansicht. Rueckfall: der alte Weg.
    t_ms = None
    if accel.shape[0] > 0:
        try:
            from ..analysis.timebase import build_timebase_for_session
            tb = build_timebase_for_session(s, gps=gps, accel=accel)
            if tb.has_accel and tb.accel.shape[0] == tb.t_accel_ms.shape[0] and tb.accel_hz:
                accel, t_ms, rate = tb.accel, np.asarray(tb.t_accel_ms, dtype=float), float(tb.accel_hz)
                # accel_hz_effective bleibt wie bisher (angefordert / ds) — nur die Zeit je Probe kommt von der Achse
        except Exception:
            t_ms = None
    if accel.shape[0] > 0:
        rate = float(s.accel_hz) if t_ms is None else rate
        mag = magnitude_g(accel, s.accel_scale)
        band = bandpass_fft(mag, rate, 0.3, 3.0)
        idx = np.arange(0, mag.size, ds)
        accel_t = ([int(round(i / float(s.accel_hz) * 1000)) for i in idx] if t_ms is None
                   else [int(round(t_ms[i])) for i in idx])
        accel_mag = [round(float(v), 4) for v in mag[idx]]
        accel_band = [round(float(v), 4) for v in band[idx]]

    return RawDataOut(
        gps_t_ms=gps_t,
        gps_speed_mps=gps_speed,
        gps_lat=gps_lat,
        gps_lon=gps_lon,
        accel_hz_effective=round(fs_eff, 3),
        accel_t_ms=accel_t,
        accel_mag_g=accel_mag,
        accel_band_g=accel_band,
    )


def _bearing_sum(lat: np.ndarray, lon: np.ndarray, i0: int, i1: int) -> float:
    """Summe der (vorzeichenbehafteten) Kursänderung zwischen Koord i0..i1 in Grad (R=+/L=−)."""
    if i1 - i0 < 2:
        return 0.0
    la = np.radians(lat[i0:i1 + 1]); lo = np.radians(lon[i0:i1 + 1])
    dlon = lo[1:] - lo[:-1]
    y = np.sin(dlon) * np.cos(la[1:])
    x = np.cos(la[:-1]) * np.sin(la[1:]) - np.sin(la[:-1]) * np.cos(la[1:]) * np.cos(dlon)
    brg = np.degrees(np.arctan2(y, x))
    d = np.diff(brg)
    d = (d + 180.0) % 360.0 - 180.0   # auf [-180,180]
    return float(np.nansum(d))


def _catmull(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    """Catmull-Rom-Spline zwischen p1 und p2 (Nachbarn p0/p3), t∈[0,1]. Interpoliert
    exakt durch p1/p2 (läuft durch die GPS-Punkte), C¹-glatt — glättet die Bahn ohne
    sie von den Messpunkten wegzuziehen."""
    t2 = t * t; t3 = t2 * t
    return 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def _hav_m(lat: np.ndarray, lon: np.ndarray, i: int, j: int) -> float:
    """Haversine-Distanz zwischen Koord i und j in Metern."""
    p1 = math.radians(lat[i]); p2 = math.radians(lat[j])
    dp = p2 - p1; dl = math.radians(lon[j] - lon[i])
    aa = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000.0 * math.asin(math.sqrt(aa))


def _lateral_g(lat: np.ndarray, lon: np.ndarray, t_ms: np.ndarray) -> np.ndarray:
    """Kurvenlage je GPS-Punkt aus der GEOMETRIE (nicht Accel): Querbeschleunigung
    a = v·ω (Speed × Kurs-Drehrate) = v²/r, in g. Das Handgelenk-Accel misst die Lage
    nicht zuverlässig (~flach), die Trajektorie schon: enger/schneller Scheitel → höheres a.
    Leicht 3-Punkt-geglättet gegen 1-Hz-Zappeln. tan(Lage) = a/g."""
    n = len(t_ms)
    g = np.zeros(n)
    for k in range(1, n - 1):
        dt = (t_ms[k + 1] - t_ms[k - 1]) / 2000.0
        if dt <= 0:
            continue
        v = _hav_m(lat, lon, k - 1, k) / max((t_ms[k] - t_ms[k - 1]) / 1000.0, 1e-3)

        def _brg(i, j):
            la1 = math.radians(lat[i]); la2 = math.radians(lat[j]); dl = math.radians(lon[j] - lon[i])
            y = math.sin(dl) * math.cos(la2)
            x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dl)
            return math.degrees(math.atan2(y, x))
        dth = abs((_brg(k, k + 1) - _brg(k - 1, k) + 180.0) % 360.0 - 180.0)
        omega = math.radians(dth) / dt
        g[k] = (v * omega) / 9.81
    if n >= 3:                                   # leichte 3-Punkt-Glättung
        g = np.convolve(g, np.ones(3) / 3.0, mode="same")
    return g


def _turn_events(lat: np.ndarray, lon: np.ndarray, i0: int, i1: int,
                 step_m: float = 4.0, rate_deg: float = 18.0, max_gap: int = 1,
                 min_rot: float = 90.0, max_radius_m: float = 12.0) -> list:
    """Carves aus dem GPS-Kurs erkennen — NICHT aus Accel (Accel liefert nur die Farbe).
    Der Accel-primäre Ansatz färbte Geraden (Pump-g-Bumps) und verpasste weite Turns
    (kleiner Zentripetal-g bei großem Radius). GPS-Kurs ist der richtige Turn-Indikator.
    Vorgehen: Punkte erst auf ~step_m entrauschen (1-Hz-GPS wackelt), dann pro Schritt die
    Kursänderung; zusammenhängende, gleichsinnige Dreh-Phasen (|Rate|≥rate_deg, bis zu max_gap
    gerade Schritte überbrückt) zu einem Event bündeln. Nur ENGE Turns = Carves: Bogenradius
    (Bogenlänge/Winkel) < max_radius_m — weite Runden sind KEINE Carves (kommen später als
    eigenes „Turns"-Feature). Rückgabe: Liste (c0, c1, rot°) mit |rot|≥min_rot & Radius<max —
    c0/c1 sind Original-Koord-Indizes."""
    idx = [i0]; last = i0
    for k in range(i0 + 1, i1 + 1):
        if _hav_m(lat, lon, last, k) >= step_m:
            idx.append(k); last = k
    if idx[-1] != i1:
        idx.append(i1)
    if len(idx) < 3:
        return []

    def brg(i, j):
        la1 = math.radians(lat[i]); la2 = math.radians(lat[j]); dl = math.radians(lon[j] - lon[i])
        y = math.sin(dl) * math.cos(la2)
        x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dl)
        return math.degrees(math.atan2(y, x))

    b = [brg(idx[k], idx[k + 1]) for k in range(len(idx) - 1)]
    d = [((b[k + 1] - b[k] + 180.0) % 360.0 - 180.0) for k in range(len(b) - 1)]  # Δ am idx[k+1]

    ev: list = []
    cur = None   # [start_step, sign, acc, gap, last_step]

    def close():
        nonlocal cur
        if cur and abs(cur[2]) >= min_rot:
            c0 = idx[max(0, cur[0])]; c1 = idx[min(cur[4] + 2, len(idx) - 1)]
            arclen = sum(_hav_m(lat, lon, k, k + 1) for k in range(c0, c1))
            radius = arclen / math.radians(abs(cur[2])) if cur[2] else 1e9
            if radius < max_radius_m:                 # nur enge Turns = Carves
                ev.append((c0, c1, cur[2]))
        cur = None

    for k in range(len(d)):
        if abs(d[k]) >= rate_deg:
            sg = d[k] > 0
            if cur is None:
                cur = [k, sg, d[k], 0, k]
            elif cur[1] == sg:
                cur[2] += d[k]; cur[3] = 0; cur[4] = k
            else:
                close(); cur = [k, sg, d[k], 0, k]
        elif cur is not None:
            cur[3] += 1
            if cur[3] > max_gap:
                close()
    close()
    return ev


@router.get("/{session_id}/track-times")
def get_track_times(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """ECHTE Zeit je Punkt der Kartenspur, in SESSION-Millisekunden. Read-only.

    WOZU: die Oberflaeche braucht zu einem Track-Index die Zeit — fuer den Abspielzeiger, der
    Karte und Lage-Ansicht zusammenhaelt. Bisher hat sie das GESCHAETZT: linear zwischen den
    Lauf-Ankern (`i_start`/`t_start_ms`) und aussen mit 1 Hz fortgeschrieben. Das geht schief,
    sobald das GPS eine Luecke hat — die Interpolation verteilt sie ueber den ganzen Bereich
    dazwischen. An #9484 (57 s Luecke) waren das im Fenster vor Lauf 1 bis zu **9,7 Sekunden
    Versatz**, die bis zum Laufbeginn auf null zusammenliefen: das Nicken lief sichtbar aus dem
    Takt (Jans Befund 21.09.).

    Die Spur besteht aus den zugeschnittenen, nicht ausgeschlossenen GPS-Samples — hier wird
    genau dieselbe Auswahl noch einmal gebildet. Die Oberflaeche prueft die ANZAHL gegen die
    Punkte der Spur und faellt auf ihre Schaetzung zurueck, wenn sie nicht passt; damit kann
    eine kuenftige Abweichung in der Pipeline hier nichts verschieben.
    """
    s = _readable(db, session_id, user)
    gps = storage.load_gps(s.session_uuid)
    if not gps:
        return {"t_ms": []}
    lo = int(s.trim_start_ms) if s.trim_start_ms is not None else 0
    hi = int(s.trim_end_ms) if s.trim_end_ms is not None else None
    from ..analysis import analyse_ausschluss
    aus = analyse_ausschluss(s)
    t = [int(r[0]) for r in gps
         if r[0] >= lo and (hi is None or r[0] <= hi)
         and not any(a <= r[0] <= b for a, b in aus)]
    return {"t_ms": t}


@router.get("/{session_id}/raw-track")
def get_raw_track(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Die GANZE Spur ohne Zuschnitt, ausgeduennt auf hoechstens ~1500 Punkte: [[t_session_ms, lat, lon], …].
    Nur fuer den Besitzer — fuer die Skizze beim Zuschneiden und Teilen (Nutzerwunsch 25.10.2026: „beim
    Trimmen fehlt die Referenz, auf welchen Teil der Karte sich die Position bezieht")."""
    s = _owned(db, user, session_id)
    gps = [r for r in storage.load_gps(s.session_uuid) if r[1] is not None and r[2] is not None]
    schritt = max(1, len(gps) // 1500)
    pts = gps[::schritt]
    if gps and pts[-1] is not gps[-1]:
        pts.append(gps[-1])
    zeilen = [[round(float(r[1]), 6), round(float(r[2]), 6), int(r[0])] for r in pts]
    if _ort_verborgen(s, _sieht_echten_ort(db, s, user.id)):
        zeilen = _wie_spur_versetzen(s, zeilen)
    return {"punkte": [[z[2], z[0], z[1]] for z in zeilen]}


@router.get("/{session_id}/attempts")
def get_attempts(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Startversuche als LINIEN (lat/lon) fuer die Karte — read-only, keine Pipeline-/DB-Aenderung.

    Zwei Entscheidungen, beide mit Grund:

    1. **Ueber die GANZE Aufnahme, ohne den Zuschnitt.** `maybe_auto_trim` schneidet jede Session
       automatisch auf „erster Lauf minus 15 s" — und genau davor liegen die Fehlversuche, bis der
       erste Start sass. Wer 20-mal anschiebt und beim 21. steht, saehe sonst genau die 20 nicht
       (Jans Befund 02.09.). Ueber 40 Sessions gemessen: +7 % Versuche, im Extremfall 1 -> 5.
       AUSSORTIERTE Bereiche (`excluded_ranges`) bleiben dagegen draussen — die hat der Nutzer
       ausdruecklich als „nicht ich"/„nicht Pumpfoil" markiert (Autofahrt, geschlepptes Board).
    2. **Koordinaten statt Indizes.** Vorher schickte der Endpunkt Index-Bereiche in den
       getrimmten Track. Das war doppelt zerbrechlich: ausserhalb des Zuschnitts gibt es diese
       Indizes gar nicht, und bei aussortierten Bereichen ruecken sie auf (belegt an Session A: die (Fall 2026-09-02-j)
       Linien lagen verschoben). Mit fertigen Punkten ist die Karte von der Index-Rechnung
       unabhaengig.

    Geliefert werden nur die MISSLUNGENEN Versuche — die geglueckten sind die Laeufe und liegen
    ohnehin auf der Karte. `outside_trim` sagt, ob der Versuch ausserhalb des ausgewerteten
    Bereichs liegt (also in keiner Statistik der Session auftaucht).
    """
    s = _readable(db, session_id, user)
    verborgen = _ort_verborgen(s, _sieht_echten_ort(db, s, user.id))
    leer: dict = {"attempts": []}
    gps = storage.load_gps(s.session_uuid)
    if len(gps) < 3:
        return leer
    from ..analysis import analyse_ausschluss
    from ..analysis import startversuche as SV

    # Session-ms bleiben Session-ms: hier wird NICHT auf den Zuschnitt re-based (s. Docstring).
    punkte = [list(r) for r in gps]
    for a, b in analyse_ausschluss(s):
        punkte = [r for r in punkte if not (a <= r[0] <= b)]
    if len(punkte) < 3:
        return leer
    # Dieselben Versuche wie die Kachel (seit 25.10.2026 startversuche-1, run_analysis): die alte Zaehlung plus die
    # durch einen Anlauf in der Beschleunigung belegten neuen, ohne Doppelte (SV.DOPPELT_S). Ohne Accel nur die alte.
    try:
        versuche = SV.alte_versuche(punkte, s.gps_hz)
    except Exception:
        return leer
    try:
        anl = SV.anlaeufe_session(s, gps, storage.load_accel(s.session_uuid))
        if anl:
            for e in SV.startversuche(punkte, anl):
                if not any(abs(e["t"] - v["t"]) < SV.DOPPELT_S for v in versuche):
                    versuche.append(e)
    except Exception:
        import logging as _logging
        _logging.getLogger(__name__).exception("Startversuche (Karte) fehlgeschlagen fuer Session %s", s.id)

    # Laeufe in SESSION-ms: die gespeicherten Segmente sind auf den Trim re-based
    # (docs/DATA-PIPELINE.md) -> Trim-Offset wieder draufrechnen.
    off = int(s.trim_start_ms or 0)
    try:
        segmente = json.loads(s.result.segments_json) if s.result and s.result.segments_json else []
    except (ValueError, AttributeError):
        segmente = []
    laeufe = [(int(g.get("t_start_session_ms", int(g["t_start_ms"]) + off)),
               int(g.get("t_end_session_ms", int(g["t_end_ms"]) + off)))
              for g in segmente if g.get("t_start_ms") is not None and g.get("t_end_ms") is not None]
    lo = int(s.trim_start_ms) if s.trim_start_ms is not None else None
    hi = int(s.trim_end_ms) if s.trim_end_ms is not None else None

    aus = []
    for sg in sorted(versuche, key=lambda v: v["t"]):
        a, b = int(sg["i0"]), int(sg["i1"])
        t0, t1 = int(punkte[a][0]), int(punkte[b][0])
        if any(t0 <= r1 and t1 >= r0 for r0, r1 in laeufe) or any(
                abs(sg["t"] * 1000.0 - r0) < SV.DOPPELT_S * 1000.0 for r0, _ in laeufe):
            continue                      # geglueckt -> das ist ein Lauf, den zeichnet die Karte
        roh = [r for r in punkte[a:b + 1] if r[1] is not None and r[2] is not None]
        linie = [[float(r[1]), float(r[2])] for r in roh]
        if len(linie) < 2:
            continue
        if verborgen:
            linie = _wie_spur_versetzen(s, linie)
        aus.append({
            "points": linie,
            # GPS-Tempo je Punkt (m/s, wie `speeds_mps` im Track) — die Karte faerbt den Versuch damit wie einen Lauf
            # (Jan, 25.10.2026: „ich wuerde gerne auch startversuch-gps-speed sehen").
            "speeds": [round(float(r[3]), 2) if len(r) > 3 and r[3] is not None else None for r in roh],
            "t_start_ms": t0,
            "duration_s": float(sg.get("dauer_s") or 0.0),
            "distance_m": round(float(sg.get("strecke_m") or 0.0), 1),
            "avg_speed_mps": round(float(sg["strecke_m"]) / sg["dauer_s"], 2) if sg.get("dauer_s") else 0.0,
            "outside_trim": bool((lo is not None and t1 < lo) or (hi is not None and t0 > hi)),
        })
    return {"attempts": aus}


@router.get("/{session_id}/carves")
def get_carves(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Carve-Erkennung — rein GPS (getrenntes Modell, read-only — KEINE Pipeline-/DB-Änderung,
    NICHT in Rekorde/Stats). Erkennung: enge Turns aus dem GPS-KURS (zusammenhängende Dreh-Phase
    ≥90°, Radius <12 m, pro Lauf, entrauscht). Farbe: Kurvenlage aus der GPS-GEOMETRIE (Quer-a =
    v·ω = v²/r, in g) — das Handgelenk-Accel misst die Lage nicht zuverlässig, die Trajektorie schon
    (enger/schneller Scheitel → höheres a). Kein Accel nötig → funktioniert auf jeder GPS-Session.
    Rückgabe: g je Track-Punkt (0 außerhalb Carves) + feine Catmull-Rom-Bögen je Carve + Grad-Buckets
    (90–180 / 180–360 / >360°)."""
    s = _readable(db, session_id, user)
    empty = {"g": [], "carves": [], "arcs": [], "counts": {"s": 0, "m": 0, "l": 0}}
    gps = storage.load_gps(s.session_uuid)
    # TRIM wie die Analyse-Pipeline (__init__): nur [trim_start, trim_end]. Sonst scannt der
    # Detektor die weggeschnittenen Ränder mit (z. B. der GPS-Sprung beim Untertauchen am Ende
    # = Fantasie-Carve) UND die Indizes passen nicht zu track_geojson/Segmenten (Karte getrimmt).
    lo = s.trim_start_ms if s.trim_start_ms is not None else (gps[0][0] if gps else 0)
    hi = s.trim_end_ms if s.trim_end_ms is not None else (gps[-1][0] if gps else 0)
    gps = [r for r in gps if lo <= r[0] <= hi]
    if not gps or len(gps) < 4:
        return empty
    t_ms = np.array([int(r[0]) for r in gps], dtype=np.float64)
    lat = np.array([float(r[1]) if len(r) > 1 and r[1] is not None else np.nan for r in gps])
    lon = np.array([float(r[2]) if len(r) > 2 and r[2] is not None else np.nan for r in gps])
    latg = _lateral_g(lat, lon, t_ms)                            # Kurvenlage-g je Punkt (GPS-Geometrie)
    g_out = np.zeros(len(t_ms), dtype=np.float64)                # nur Carve-Punkte werden eingefärbt
    FLOOR = 0.1                                                  # sichtbarer Mindestwert im Carve (grün)
    nlast = len(t_ms) - 1
    SUB = 10                                                     # Sub-Punkte je GPS-Segment (Glätte)

    # Carves NUR während on-foil (Jans Vorgabe): an die Lauf-/On-Foil-Segmente binden — die liegen
    # jetzt im selben getrimmten Index-Raum. Zusätzlich per Speed gaten (echter Carve = Foiling-Tempo).
    MIN_CARVE_MPS = 2.2

    def _mean_mps(a: int, b: int) -> float:
        dt = (t_ms[b] - t_ms[a]) / 1000.0
        if dt <= 0:
            return 0.0
        return sum(_hav_m(lat, lon, x, x + 1) for x in range(a, b)) / dt

    try:
        segments = json.loads(s.result.segments_json) if s.result and s.result.segments_json else []
    except Exception:
        segments = []
    runs = [(max(0, sg["i_start"]), min(sg["i_end"], nlast)) for sg in segments]

    carves: list[dict] = []
    arcs: list[list] = []
    # SKI/SNOWBOARD (05.12.2026, Jan: „warum kein Carve-Layer angezeigt wird"): die Foil-Regel oben (Radius < 12 m, >= 90°)
    # trifft keinen Ski-Schwung (20-40 m, 40-120°). Fuer Gruppe schnee sind die Carves die Schwuenge aus analysis/schwung.py
    # — dieselben, die in den Kennzahlen zaehlen; g und Radius je Schwung von dort, damit Karte, Abspielen und Tabelle passen.
    schnee = sportprofil.profil(s.sport_class)["gruppe"] == "schnee"
    sw_info: dict[tuple[int, int], dict] = {}
    last_pt = None
    lifte_idx: list[list[int]] = []
    if schnee:
        # Fassung des Rechenwegs (Schnee 002: Last je Schwung aus GPS + Beschleunigung), wie in der Analyse
        from ..analysis import rechenwege as _rw
        with _rw.aktiv(s):
            _schwung = _rw.modul("schwung")
        _lastreihe = getattr(_schwung, "lastreihe", None)
        last = _lastreihe(s) if _lastreihe else None
        events = []
        alle_gps = storage.load_gps(s.session_uuid)
        # LAST je Punkt fuer das Abspielen (Jan 05.12.2026: „weniger als 1g gibt es nur bei spruengen"): Kraft mit
        # Schwerkraft, aus der Beschleunigung (1-s-Mittel), sonst sqrt(1 + g_quer^2) aus dem GPS; nur in Fahrten.
        last_pt = np.zeros(len(t_ms), dtype=np.float64)
        aus_acc = None
        if last is not None:
            aus_acc = np.interp(t_ms, last[0], last[1], left=np.nan, right=np.nan)
        for r0, r1 in runs:
            for k in range(r0, r1 + 1):
                v = aus_acc[k] if aus_acc is not None else np.nan
                last_pt[k] = v if np.isfinite(v) else math.sqrt(1.0 + float(latg[k]) ** 2)
        try:
            _m = json.loads(s.result.metrics_json) if s.result and s.result.metrics_json else {}
        except ValueError:
            _m = {}
        for lf in (_m.get("lifte") or []):
            i0 = int(np.searchsorted(t_ms, float(lf["t_start_ms"])))
            i1 = min(int(np.searchsorted(t_ms, float(lf["t_end_ms"]))), nlast)
            if i1 > i0:
                lifte_idx.append([i0, i1])
        for sg in segments:
            a_ms, b_ms = sg.get("t_start_session_ms"), sg.get("t_end_session_ms")
            if a_ms is None or b_ms is None:
                continue
            for sw in (_schwung.lauf(alle_gps, float(a_ms), float(b_ms), last) if _lastreihe
                       else _schwung.lauf(alle_gps, float(a_ms), float(b_ms))):
                c0 = int(np.searchsorted(t_ms, sw["t0"] * 1000.0))
                c1 = min(int(np.searchsorted(t_ms, sw["t1"] * 1000.0)), nlast)
                if c1 - c0 < 1:
                    continue
                rot = sw["winkel_grad"] * (1 if sw["seite"] == "r" else -1)
                events.append((c0, c1, rot))
                sw_info[(c0, c1)] = sw
    else:
        events = [e for r0, r1 in runs if r1 - r0 >= 2 for e in _turn_events(lat, lon, r0, r1)]
    for c0, c1, rot in events:
        if not schnee and _mean_mps(c0, c1) < MIN_CARVE_MPS:  # nur bei Foiling-Tempo = echter Carve
            continue
        sw = sw_info.get((c0, c1))
        if sw is not None:
            # Farbe je Punkt aus der GPS-Geometrie, aber nie ueber der Spitze des Schwungs (dort ist sie Rauschen)
            latg[c0:c1 + 1] = np.minimum(latg[c0:c1 + 1], sw["g_max"])
            mag = abs(rot)
            carves.append({"i0": c0, "i1": c1, "peak_g": round(sw["g_max"], 2), "rot": round(rot),
                           "dir": "R" if rot > 0 else "L", "bucket": "s" if mag < 180 else "m" if mag < 360 else "l",
                           "g_mittel": round(sw["g_mittel"], 2), "radius_m": round(sw["radius_m"], 1),
                           "v_kmh": round(sw["v_mps"] * 3.6, 1), "dauer_s": round(sw["dauer_s"], 1),
                           **({"last_g": round(sw["last_g"], 2), "last_g_max": round(sw["last_g_max"], 2)}
                              if "last_g" in sw else {}),
                           **({"acc_mittel": round(sw["acc_mittel"], 2), "acc_max": round(sw["acc_max"], 2)}
                              if sw.get("acc_max") is not None else {})})
            for k in range(c0, c1 + 1):
                g_out[k] = max(float(latg[k]), FLOOR)
            arc = []
            for k in range(c0, c1):
                la0, la1_, la2, la3 = lat[max(0, k - 1)], lat[k], lat[k + 1], lat[min(nlast, k + 2)]
                lo0, lo1, lo2, lo3 = lon[max(0, k - 1)], lon[k], lon[k + 1], lon[min(nlast, k + 2)]
                for p in range(SUB):
                    f = p / SUB
                    gval = float(latg[k]) + (float(latg[k + 1]) - float(latg[k])) * f
                    arc.append([round(_catmull(la0, la1_, la2, la3, f), 6), round(_catmull(lo0, lo1, lo2, lo3, f), 6),
                                round(max(gval, FLOOR), 2)])
            arc.append([round(float(lat[c1]), 6), round(float(lon[c1]), 6), round(max(float(latg[c1]), FLOOR), 2)])
            arcs.append(arc)
            continue
        mag = abs(rot)
        bucket = "s" if mag < 180 else "m" if mag < 360 else "l"
        peak = round(float(latg[c0:c1 + 1].max()), 2)
        carves.append({"i0": c0, "i1": c1, "peak_g": peak,
                       "rot": round(rot), "dir": "R" if rot > 0 else "L", "bucket": bucket})
        # grobe Färbung je Koord (Fallback) + feine Catmull-Rom-Polylinie fürs Rendering.
        for k in range(c0, c1 + 1):
            g_out[k] = max(float(latg[k]), FLOOR)
        arc: list = []
        for k in range(c0, c1):
            la0, la1_, la2, la3 = lat[max(0, k - 1)], lat[k], lat[k + 1], lat[min(nlast, k + 2)]
            lo0, lo1, lo2, lo3 = lon[max(0, k - 1)], lon[k], lon[k + 1], lon[min(nlast, k + 2)]
            for p in range(SUB):
                f = p / SUB
                gval = float(latg[k]) + (float(latg[k + 1]) - float(latg[k])) * f
                arc.append([round(_catmull(la0, la1_, la2, la3, f), 6),
                            round(_catmull(lo0, lo1, lo2, lo3, f), 6),
                            round(max(gval, FLOOR), 2)])
        arc.append([round(float(lat[c1]), 6), round(float(lon[c1]), 6),
                    round(max(float(latg[c1]), FLOOR), 2)])
        arcs.append(arc)

    counts = {"s": 0, "m": 0, "l": 0}
    for cv in carves:
        counts[cv["bucket"]] += 1
    if _ort_verborgen(s, _sieht_echten_ort(db, s, user.id)):
        arcs = [_wie_spur_versetzen(s, arc) for arc in arcs]
    out = {"g": [round(float(x), 2) for x in g_out], "carves": carves, "arcs": arcs, "counts": counts}
    if last_pt is not None:
        out["last"] = [round(float(x), 2) for x in last_pt]     # Schnee: Last je Punkt (g mit Schwerkraft), 0 = keine Fahrt
        out["lifte"] = lifte_idx                                # Schnee: Liftfahrten als Index-Bereiche der Spur
    return out


@router.get("/{session_id}/labels", response_model=list[LabelOut])
def list_labels(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[LabelOut]:
    _owned(db, user, session_id)
    rows = db.query(models.Label).filter_by(session_id=session_id).all()
    return [
        LabelOut(id=r.id, t_start_ms=r.t_start_ms, t_end_ms=r.t_end_ms, label=r.label)
        for r in rows
    ]


@router.post("/{session_id}/labels", response_model=LabelOut)
def add_label(
    session_id: int,
    body: LabelIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> LabelOut:
    _owned(db, user, session_id)
    if body.label not in _VALID_LABELS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"label must be one of {_VALID_LABELS}")
    if body.t_end_ms <= body.t_start_ms:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "t_end_ms must be > t_start_ms")
    lbl = models.Label(
        session_id=session_id,
        t_start_ms=body.t_start_ms,
        t_end_ms=body.t_end_ms,
        label=body.label,
    )
    db.add(lbl)
    db.commit()
    db.refresh(lbl)
    return LabelOut(id=lbl.id, t_start_ms=lbl.t_start_ms, t_end_ms=lbl.t_end_ms, label=lbl.label)


@router.delete("/{session_id}/labels/{label_id}")
def delete_label(
    session_id: int,
    label_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    _owned(db, user, session_id)
    lbl = db.get(models.Label, label_id)
    if lbl is None or lbl.session_id != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Label not found")
    db.delete(lbl)
    db.commit()
    return {"ok": True}


# --- Pump-Wahrheit (Tap-to-Label): getappte echte Pump-Zeitpunkte (Owner ODER Admin) ---
def _owned_or_admin(db, user, session_id) -> models.Session:
    s = db.get(models.Session, session_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if s.user_id != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
    return s


def _truth_takes(db, session_id: int, run_idx: int | None) -> list[dict]:
    """Getappte Pump-Zeiten als Take-Liste [{take, times_ms}] (für run_idx, oder run-übergreifend)."""
    q = db.query(models.PumpTruth).filter_by(session_id=session_id)
    if run_idx is not None:
        q = q.filter_by(run_idx=run_idx)
    rows = q.order_by(models.PumpTruth.take, models.PumpTruth.t_ms).all()
    by_take: dict[int, list[int]] = {}
    for r in rows:
        by_take.setdefault(r.take, []).append(r.t_ms)
    return [{"take": k, "times_ms": v} for k, v in sorted(by_take.items())]


@router.get("/{session_id}/pump-truth")
def get_pump_truth(
    session_id: int, run_idx: int | None = None,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    _owned_or_admin(db, user, session_id)
    takes = _truth_takes(db, session_id, run_idx)
    return {"run_idx": run_idx, "takes": takes,
            "next_take": (max((t["take"] for t in takes), default=0) + 1)}


@router.put("/{session_id}/pump-truth")
def put_pump_truth(
    session_id: int, body: PumpTruthIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Speichert einen getappten Durchlauf (Take). take=None -> als NEUER Take anhängen
    (überschreibt nichts, derselbe Lauf kann mehrfach getappt werden); take gesetzt ->
    genau diesen Take ersetzen. run_idx grenzt auf einen Lauf ein."""
    _owned_or_admin(db, user, session_id)
    base = db.query(models.PumpTruth).filter_by(session_id=session_id)
    if body.run_idx is not None:
        base = base.filter_by(run_idx=body.run_idx)
    if body.take is None:
        existing = [r.take for r in base.all()]
        take = (max(existing) + 1) if existing else 1
    else:
        take = body.take
        base.filter_by(take=take).delete()
    for t in body.times_ms:
        db.add(models.PumpTruth(session_id=session_id, t_ms=int(t),
                                run_idx=body.run_idx, take=take))
    db.commit()
    takes = _truth_takes(db, session_id, body.run_idx)
    return {"ok": True, "saved": len(body.times_ms), "take": take, "n_takes": len(takes)}


@router.get("/{session_id}/pump-truth/compare")
def compare_pump_truth(
    session_id: int, run_idx: int | None = None,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Vergleicht die getappten Durchläufe (Takes): richtet sie per Kreuzkorrelation aus,
    liefert je Take Offset+Rest-Jitter und einen mehrheitlich bestätigten Konsens."""
    _owned_or_admin(db, user, session_id)
    from ..pumptruth import assess_takes
    # Foiling-Dauer des Laufs (bzw. aller Läufe) für die Kadenz-/Abdeckungs-Plausibilität.
    ar = db.query(models.AnalysisResult).filter_by(session_id=session_id).first()
    segs = []
    if ar and ar.segments_json:
        try:
            segs = json.loads(ar.segments_json)
        except ValueError:
            segs = []
    if run_idx is not None:
        foil_s = (segs[run_idx].get("duration_s") if 0 <= run_idx < len(segs) else 0) or 0
    else:
        foil_s = sum((s.get("duration_s") or 0) for s in segs)
    return assess_takes(_truth_takes(db, session_id, run_idx), float(foil_s))


@router.delete("/{session_id}/pump-truth")
def delete_pump_truth(
    session_id: int, run_idx: int | None = None,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Löscht alle getappten Durchläufe (Takes) der Session — bzw. nur eines Laufs, wenn
    run_idx gesetzt ist."""
    _owned_or_admin(db, user, session_id)
    q = db.query(models.PumpTruth).filter_by(session_id=session_id)
    if run_idx is not None:
        q = q.filter_by(run_idx=run_idx)
    n = q.delete()
    db.commit()
    return {"ok": True, "deleted": n}


@router.post("/{session_id}/wind-hinweis-weg")
def wind_hinweis_weg(
    session_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Hinweis „sieht nach Wind aus" fuer diese Session ausblenden, ohne etwas zu aendern (nur Besitzer).
    Gemerkt in den Einstellungen (wind_hinweis_weg), also auf allen Geraeten weg."""
    s = db.get(models.Session, session_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    einst = json.loads(user.settings_json) if user.settings_json else {}
    weg = [x for x in (einst.get("wind_hinweis_weg") or []) if isinstance(x, int)]
    if session_id not in weg:
        weg.append(session_id)
    einst["wind_hinweis_weg"] = weg[-WIND_HINWEIS_WEG_MAX:]
    user.settings_json = json.dumps(einst)
    db.commit()
    return {"ok": True}


@router.get("/{session_id}/wind")
def session_wind(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Wind am Spot waehrend der Session (Open-Meteo-Modell, stuendlich; app/sessionwind.py).

    Bei „Ort verbergen" nichts: die Windwerte einer Koordinate verraten grob den Ort."""
    s = _readable(db, session_id, _user)
    if _ort_verborgen(s, _sieht_echten_ort(db, s, _user.id)) or zeitverbergen.gilt(s.user, _user.id):   # Stundenwerte verraeten die Uhrzeit
        return {"wind": None}
    from ..sessionwind import session_wind as _wind
    w = _wind(s.id, s.place_lat, s.place_lon, s.started_at, s.ended_at)
    return {"wind": w, "vergleich": _tempo_je_wind(db, s, w)}


# Tempo je Windstaerke (19.10.2026, Stand-Buch: tempo_je_wind): wie schnell derselbe Fahrer bei
# AEHNLICHEM Wind sonst auf dem Foil faehrt. Nur aus dem Wind-Cache (holt nichts), nur Sessions
# derselben Sportart-Gruppe (Wind) und nur mit nennenswerter Foil-Zeit. Erst ab VERGLEICH_MIN.
VERGLEICH_SPANNE_KMH = 3.0
VERGLEICH_MIN = 3


def _tempo_je_wind(db, s, w) -> dict | None:
    if not w or not w.get("mittel") or sportprofil.profil(s.sport_class)["gruppe"] != "wind":
        return None
    from ..sessionwind import session_wind as _wind
    wind_kmh = float(w["mittel"]["kmh_mittel"])
    wind_sports = [k for k, g in sportprofil.GRUPPE.items() if g == "wind"]
    S, A = models.Session, models.AnalysisResult
    rows = (db.query(S.id, S.place_lat, S.place_lon, S.started_at, S.ended_at,
                     A.foiling_distance_m, A.foiling_time_s)
            .join(A, A.session_id == S.id)
            .filter(S.user_id == s.user_id, S.id != s.id, S.sport_class.in_(wind_sports),
                    S.deleted.isnot(True), S.place_lat.isnot(None), A.foiling_time_s > 60,
                    or_(S.data_quality.is_(None), S.data_quality == "ok"))
            .all())
    tempi = []
    for sid, lat, lon, st, en, fm, ft in rows:
        ow = _wind(sid, lat, lon, st, en, abrufen=False)
        if ow and ow.get("mittel") and abs(float(ow["mittel"]["kmh_mittel"]) - wind_kmh) <= VERGLEICH_SPANNE_KMH:
            tempi.append(float(fm) / float(ft) * 3.6)
    res = db.query(A.foiling_distance_m, A.foiling_time_s).filter(A.session_id == s.id).first()
    eigen = (float(res[0]) / float(res[1]) * 3.6) if res and res[1] and res[1] > 60 and res[0] else None
    if len(tempi) < VERGLEICH_MIN or eigen is None:
        return None
    return {"wind_von": round(max(0.0, wind_kmh - VERGLEICH_SPANNE_KMH)), "wind_bis": round(wind_kmh + VERGLEICH_SPANNE_KMH),
            "sessions": len(tempi), "foil_kmh_mittel": round(sum(tempi) / len(tempi), 1), "foil_kmh": round(eigen, 1)}


@router.get("/{session_id}/manoever")
def session_manoever(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Wenden und Halsen (nur Wind-Sportarten, NUR ANZEIGE wie /carves; app/manoever.py).

    `items[].i` ist der Index in die getrimmte Spur (= track_geojson). Ohne Windrichtung (kein Ort,
    Ort verborgen, Open-Meteo nicht erreichbar) gibt es keine Einordnung -> leer."""
    s = _readable(db, session_id, _user)
    if (sportprofil.profil(s.sport_class)["gruppe"] != "wind" or _ort_verborgen(s, _sieht_echten_ort(db, s, _user.id))
            or zeitverbergen.gilt(s.user, _user.id)):   # Wind je Stunde -> grob die Uhrzeit
        return dict(MANOEVER_LEER)
    return manoever_gecacht(db, s)


@router.get("/{session_id}/paddel")
def session_paddel(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict | None:
    """Paddelschlaege und Paddle-up-Versuche (nur SUP/Paddeln mit Accel, NUR ANZEIGE; app/paddel.py).
    None, wenn es nichts auszuwerten gibt. Zeiten `versuche[].t_ms` in Session-ms."""
    s = _readable(db, session_id, _user)
    if (s.sport_class or "pumpfoil") not in ("sup_paddle", "sup"):
        return None
    return paddel_gecacht(db, s)


def paddel_gecacht(db, s, nur_cache: bool = False) -> dict | None:
    from .. import paddel

    # SUP ohne Foil (25.10.2026): die Fahrten SIND das Paddeln -> Schlaege ueber die ganze Session, keine Paddle-up-Versuche.
    ohne_foil = (s.sport_class or "") == "sup"

    def rechnen(tb, res, off):
        laeufe = [] if ohne_foil else [(g["t_start_ms"] / 1000.0 + off, g["t_end_ms"] / 1000.0 + off) for g in _laeufe(res)]
        return paddel.auswerten(tb.t_accel_ms / 1000.0, tb.accel, tb.accel_hz, tb.gps, laeufe, versuche=not ohne_foil)
    return _accel_auswertung_gecacht(db, s, "paddel", paddel.VERSION + ("-ohne-foil" if ohne_foil else ""), rechnen, nur_cache)


@router.get("/{session_id}/welle-pumpen")
def session_welle_pumpen(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict | None:
    """Wake thief: Zeit/Strecke auf der Welle gegen gepumpt, Pumps nur im gepumpten Teil (NUR ANZEIGE;
    app/welle_pumpen.py). None, wenn es nichts auszuwerten gibt. `abschnitte` in Session-ms."""
    s = _readable(db, session_id, _user)
    if (s.sport_class or "pumpfoil") != "wakethief":
        return None
    return welle_pumpen_gecacht(db, s)


@router.get("/{session_id}/welle-ozean")
def session_welle_ozean(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict | None:
    """Surffoil (Welle): erkannte Wellen samt Linien fuer die Karte (NUR ANZEIGE; app/welle_ozean.py). None, wenn
    keine Wellenrichtung zu bestimmen ist — dann gilt „Lauf = Welle"."""
    s = _readable(db, session_id, _user)
    if (s.sport_class or "pumpfoil") != "surf_wave":
        return None
    return welle_ozean_gecacht(db, s)


def welle_pumpen_gecacht(db, s, nur_cache: bool = False) -> dict | None:
    from .. import welle_pumpen

    def rechnen(tb, res, off):
        tg = tb.t_gps_ms / 1000.0
        laeufe = []
        for g in _laeufe(res):
            idx = [i for i in (g.get("pump_idx") or []) if 0 <= i < len(tg)]
            laeufe.append({"lo": g["t_start_ms"] / 1000.0 + off, "hi": g["t_end_ms"] / 1000.0 + off,
                           "pumps_t": [float(tg[i]) for i in idx]})
        return welle_pumpen.auswerten(tb.t_accel_ms / 1000.0, tb.accel, tb.accel_hz, tb.gps, laeufe)
    return _accel_auswertung_gecacht(db, s, "welle_pumpen", welle_pumpen.VERSION, rechnen, nur_cache)


def _laeufe(res) -> list[dict]:
    return [g for g in json.loads((res.segments_json if res else None) or "[]") if g.get("t_start_ms") is not None]


def welle_ozean_gecacht(db, s, nur_cache: bool = False, res=None) -> dict | None:
    """Surffoil (Welle): Wellen innerhalb der Laeufe, Wellenrichtung aus den Daten (NUR ANZEIGE; app/welle_ozean.py,
    28.11.2026). Auch ohne Accel (dann aus dem GPS allein); Pumps aus pump_idx, wenn es Accel gibt."""
    from .. import welle_ozean

    def rechnen(tb, res_, off):
        tg = tb.t_gps_ms / 1000.0
        laeufe = []
        for g in _laeufe(res_):
            idx = g.get("pump_idx")
            laeufe.append({"lo": g["t_start_ms"] / 1000.0 + off, "hi": g["t_end_ms"] / 1000.0 + off,
                           "pumps_t": ([float(tg[i]) for i in idx if 0 <= i < len(tg)] if (tb.has_accel and idx) else None)})
        return welle_ozean.auswerten(tb.gps, laeufe)
    return _accel_auswertung_gecacht(db, s, "welle_ozean", welle_ozean.VERSION, rechnen, nur_cache,
                                     braucht_accel=False, res=res)


def _accel_auswertung_gecacht(db, s, name: str, version: str, rechnen, nur_cache: bool = False,
                              braucht_accel: bool = True, res=None) -> dict | None:
    """Gemeinsamer Cache fuer Anzeige-Auswertungen aus dem Accel (paddel, welle_pumpen): data/<name>/<id>.json,
    gueltig solange Version/Trim/Laeufe gleich sind. `rechnen(timebase, analysis_result, trim_offset_s)`."""
    import hashlib

    from ..config import get_settings
    if res is None:
        res = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    schluessel = hashlib.md5(f"{version}|{s.trim_start_ms}|{s.trim_end_ms}|"
                             f"{(res.segments_json if res else '') or ''}".encode()).hexdigest()
    pfad = get_settings().data_dir / name / f"{s.id}.json"
    try:
        c = json.loads(pfad.read_text())
        if c.get("schluessel") == schluessel:
            return c["ergebnis"]
    except (OSError, ValueError):
        pass
    if nur_cache:
        return None
    from ..analysis.timebase import build_timebase_for_session
    try:
        tb = build_timebase_for_session(s)
    except Exception:  # noqa: BLE001 — fehlende/kaputte Rohdaten: nichts anzeigen statt 500
        return None
    if braucht_accel and not tb.has_accel:
        return None
    # segments_json-Zeiten sind auf den Trim re-basiert (docs/DATA-PIPELINE.md) -> + trim_start = Session-ms.
    erg = rechnen(tb, res, (s.trim_start_ms or 0) / 1000.0)
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(json.dumps({"schluessel": schluessel, "ergebnis": erg}))
    except OSError:
        pass
    return erg


MANOEVER_LEER = {"items": [], "zahlen": None, "hoehe": None, "fahrten": [], "je_lauf": []}
# Hochzaehlen, wenn sich die Erkennung in app/manoever.py aendert -> alle Cache-Eintraege ungueltig.
MANOEVER_VERSION = "m12-ohne-fremdkraft"   # m12: Autofahrt-Fenster (metrics.fremdkraft_laeufe, quelle "fahrt") raus, ohne Lauf keine Hoehe/VMG (Nutzermeldung 20.12.2026: 73 km/h VMG aus 50 s Autofahrt im Trim); m11: VMG-Tempo aus dem Doppler, bestes 3-s-Fenster (Session A); m10: Drehungen auf dem Foil je Lauf + max_je_lauf (ein Nutzer); m9: Einfahrt unter 10 km/h = Start, kein Manoever (Session B); m8: Drehrichtung ueber Kurs-Luecken (Session B, 26.10.2026); m4: Kennzahlen je Fahrt (`fahrten`, 20.10.2026); m5: + dauer_s/strecke_m (Rekorde); m6: GPS-Spruenge > 80 km/h raus; m7: Hoehe gedeckelt aufs Hoechsttempo der Analyse (Fall 2026-10-26-j)


def _manoever_schluessel(s, res) -> str:
    import hashlib
    roh = f"{MANOEVER_VERSION}|{s.trim_start_ms}|{s.trim_end_ms}|{(res.segments_json if res else '') or ''}"
    return hashlib.md5(roh.encode()).hexdigest()


def manoever_gecacht(db, s, nur_cache: bool = False) -> dict | None:
    """Ergebnis aus data/manoever/<id>.json, solange Laeufe/Trim/Version gleich sind; sonst neu rechnen
    und speichern (bei `nur_cache` dann None). Fuer den Verlauf (manoever-verlauf) und die Anzeige."""
    res = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
    schluessel = _manoever_schluessel(s, res)
    from ..config import get_settings
    d = get_settings().data_dir / "manoever"
    pfad = d / f"{s.id}.json"
    try:
        c = json.loads(pfad.read_text())
        if c.get("schluessel") == schluessel:
            return c["ergebnis"]
    except (OSError, ValueError):
        pass
    if nur_cache:
        return None
    erg = _manoever_berechnen(db, s, res)
    if erg is not None and erg.get("zahlen") is not None:
        try:
            d.mkdir(parents=True, exist_ok=True)
            pfad.write_text(json.dumps({"schluessel": schluessel, "ergebnis": erg}))
        except OSError:
            pass
    return erg if erg is not None else dict(MANOEVER_LEER)


def _manoever_berechnen(db, s, res) -> dict:
    leer = dict(MANOEVER_LEER)
    from ..manoever import erkennen, hoehe, wind_funktion
    from ..sessionwind import session_wind as _wind
    pkt = wind_funktion(_wind(s.id, s.place_lat, s.place_lon, s.started_at, s.ended_at))
    if not pkt or s.started_at is None:
        return leer
    gps = storage.load_gps(s.session_uuid)
    if not gps:
        return leer
    # Trim wie /carves und die Analyse, sonst passen die Indizes nicht zur Karte.
    lo = s.trim_start_ms if s.trim_start_ms is not None else gps[0][0]
    hi = s.trim_end_ms if s.trim_end_ms is not None else gps[-1][0]
    gps = [r for r in gps if lo <= r[0] <= hi]
    # Autofahrt-Fenster (metrics.fremdkraft_laeufe mit quelle "fahrt", Session-ms) raus — ausser der Nutzer hat sie
    # zurueckgeholt (fremdkraft_keep). Nur die Autofahrt: Wind IST bei diesen Sportarten die treibende Kraft, die
    # uebrigen Eintraege der Liste (Puls/Bewegung, fuer Muskelkraft-Sportarten) bleiben drin. Sonst rechnete die Autofahrt am Ende einer Aufnahme als Wenden/Halsen/VMG mit
    # (Nutzermeldung 20.12.2026: 50 s Auto im Trim -> „beste VMG 73 km/h").
    fremd = _autofahrt_fenster(s, res)
    if fremd:
        gps = [r for r in gps if not any(a <= r[0] <= b for a, b in fremd)]
    if not gps:
        return leer
    t0 = s.started_at.timestamp() * 1000.0
    def wind_von(t_ms):
        return min(pkt, key=lambda p: abs(p[0] - (t0 + t_ms)))[1]
    lat = [float(r[1]) if r[1] is not None else float("nan") for r in gps]
    lon = [float(r[2]) if r[2] is not None else float("nan") for r in gps]
    # Laeufe in Session-ms (wie die Spur): v2 traegt t_start_session_ms; sonst re-basiert auf den Trim.
    _laeufe = []
    try:
        for g_ in (json.loads(res.segments_json) if res and res.segments_json else []):
            a_ = g_.get("t_start_session_ms", (g_.get("t_start_ms") or 0) + (s.trim_start_ms or 0))
            b_ = g_.get("t_end_session_ms", (g_.get("t_end_ms") or 0) + (s.trim_start_ms or 0))
            _laeufe.append((float(a_), float(b_)))
    except (ValueError, TypeError):
        _laeufe = []
    items = erkennen([r[0] for r in gps], lat, lon, wind_von, [r[3] for r in gps], _laeufe)
    zahlen = {typ: {"durch": sum(1 for m in items if m["typ"] == typ and m["durch"]),
                    "ab": sum(1 for m in items if m["typ"] == typ and not m["durch"])}
              for typ in ("wende", "halse")}
    # Hoehe laufen (Stand-Buch: hoehe): VMG zum Wind aus derselben Spur und Windrichtung.
    # Obergrenze fuers Spur-Tempo: Hoechsttempo der Analyse (gefiltert) + 20 % + 3 km/h Spielraum.
    cap = (float(res.max_speed_mps) * 3.6 * 1.2 + 3.0) if res is not None and res.max_speed_mps else None
    # Ohne erkannten Lauf gab es keine Foil-Zeit -> keine Hoehe/VMG (dann fehlte auch die Obergrenze `cap`, und GPS-
    # Ausreisser oder Fahrten ohne eigene Kraft ergaben Fantasiewerte; Nutzermeldung 20.12.2026).
    ohne_lauf = not _laeufe
    # Drehungen am Stueck je Lauf (ein Nutzer, 26.10.2026: „turns / Run will be more interesting" als pro Fahrt):
    # auf dem Foil heisst ohnehin „im Lauf, und der geht danach weiter" -> Manoever auf dem Foil je Lauf.
    # Reihenfolge wie segments_json, damit die Lauf-Tabelle per Index zuordnet.
    je_lauf = [{"wende": sum(1 for m in items if m["durch"] and m["typ"] == "wende" and a_ <= m["t_ms"] <= b_),
                "halse": sum(1 for m in items if m["durch"] and m["typ"] == "halse" and a_ <= m["t_ms"] <= b_)}
               for a_, b_ in _laeufe]
    zahlen["max_je_lauf"] = max((x["wende"] + x["halse"] for x in je_lauf), default=0)
    erg = {"items": items, "zahlen": zahlen, "je_lauf": je_lauf,
           "hoehe": None if ohne_lauf else hoehe([r[0] for r in gps], lat, lon, wind_von, cap, [r[3] for r in gps])}
    erg["fahrten"] = _manoever_je_fahrt(s, res, gps, lat, lon, wind_von, items, wind_stunden=_wind(
        s.id, s.place_lat, s.place_lon, s.started_at, s.ended_at), t0=t0, cap=cap, ohne_hoehe=ohne_lauf)
    return erg


def _autofahrt_fenster(s, res) -> list[tuple[float, float]]:
    """Autofahrt-Fenster der Analyse (fremdkraft_laeufe, quelle "fahrt") in Session-ms, ohne die vom Nutzer
    zurueckgeholten (fremdkraft_keep)."""
    try:
        fl = (json.loads(res.metrics_json) if res is not None and res.metrics_json else {}).get("fremdkraft_laeufe") or []
    except (ValueError, TypeError, AttributeError):
        return []
    keep = _fremdkraft_keep(s)
    out = []
    for f in fl:
        try:
            if f.get("quelle") != "fahrt":
                continue
            a, b = float(f["t_start_ms"]), float(f["t_end_ms"])
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if any(ka <= b and kb >= a for ka, kb in keep):
            continue
        out.append((a, b))
    return out


def _manoever_je_fahrt(s, res, gps, lat, lon, wind_von, items, wind_stunden, t0, cap=None, ohne_hoehe=False) -> list[dict]:
    """Je Fahrt (sportzahlen, 5-Minuten-Regel): Wenden/Halsen auf dem Foil, gewonnene Hoehe, beste VMG und
    der Modellwind zur Zeit der Fahrt (Jan, 20.10.2026: „bau die stats so mit ein"). `t_start_ms` wie in
    `sport_zahlen.fahrten` (auf den Trim re-basiert) -> die Anzeige ordnet ueber diese Zeit zu."""
    from ..manoever import hoehe
    try:
        segs = json.loads(res.segments_json) if res and res.segments_json else []
        sz = _sport_zahlen(s, res, segs, None) if res is not None else None
    except (ValueError, TypeError):
        return []
    fahrten = (sz or {}).get("fahrten") or []
    off = s.trim_start_ms or 0
    stunden = (wind_stunden or {}).get("stunden") or []
    from datetime import datetime as _dt
    std = [(_dt.fromisoformat(x["t"]).timestamp() * 1000.0, x.get("kmh")) for x in stunden if x.get("kmh") is not None]
    out = []
    for f in fahrten:
        a = f["t_start_ms"] + off
        b = a + 1000.0 * (f.get("dauer_s") or 0)
        im = [m for m in items if a <= m["t_ms"] <= b]
        idx = [k for k, r in enumerate(gps) if a <= r[0] <= b]
        h = hoehe([gps[k][0] for k in idx], [lat[k] for k in idx], [lon[k] for k in idx], wind_von, cap,
                  [gps[k][3] for k in idx]) if len(idx) >= 30 and not ohne_hoehe else None
        # Modellwind: Mittel der Stunden, die in die Fahrt fallen; sonst die naechste Stunde zur Fahrtmitte.
        ea, eb = t0 + a, t0 + b
        drin = [k for t, k in std if ea - 1800e3 <= t <= eb + 1800e3]
        if not drin and std:
            drin = [min(std, key=lambda x: abs(x[0] - (ea + eb) / 2))[1]]
        out.append({
            "t_start_ms": f["t_start_ms"],
            "dauer_s": f.get("dauer_s"), "strecke_m": f.get("strecke_m"),
            "wende_durch": sum(1 for m in im if m["typ"] == "wende" and m["durch"]),
            "wende": sum(1 for m in im if m["typ"] == "wende"),
            "halse_durch": sum(1 for m in im if m["typ"] == "halse" and m["durch"]),
            "halse": sum(1 for m in im if m["typ"] == "halse"),
            "hoehe_m": h["hoehe_m"] if h else None,
            "vmg_max_kmh": h["vmg_max_kmh"] if h else None,
            "wind_kmh": round(sum(drin) / len(drin), 1) if drin else None,
        })
    return out


# --- Fotos (nur Besitzer hochladen/löschen; lesen darf jeder via Community-Social). ---
MAX_PHOTOS_PER_SESSION = 12


@router.get("/{session_id}/photos")
def list_photos(
    session_id: int,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _readable(db, session_id, _user)
    rows = (
        db.query(models.SessionPhoto)
        .filter_by(session_id=session_id, blocked=False).filter(sichtbar(models.SessionPhoto)).order_by(models.SessionPhoto.id).all()
    )
    from ..media import thumb_url
    return [{"id": p.id, "url": p.url, "thumb_url": thumb_url(p.url)} for p in rows]


@router.post("/{session_id}/photos")
async def upload_photo(
    session_id: int,
    file: UploadFile = File(...),
    user: models.User = Depends(require_social),   # UGC-Erstellung — unter 13 gesperrt
    db: Session = Depends(get_db),
) -> dict:
    _owned(db, user, session_id)
    n = db.query(models.SessionPhoto).filter_by(session_id=session_id).count()
    if n >= MAX_PHOTOS_PER_SESSION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Max. {MAX_PHOTOS_PER_SESSION} Fotos")
    from ..media import ImageError, save_image

    from ..media import MAX_UPLOAD_BYTES
    raw = await file.read(MAX_UPLOAD_BYTES + 1)  # nie mehr als die Grenze + 1 Byte in den Speicher (Security-Review 29.10.2026)
    try:
        url = save_image(raw, subdir="photos", max_dim=1600, thumb_dim=480)
    except ImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    photo = models.SessionPhoto(session_id=session_id, user_id=user.id, url=url, freigabe_offen=braucht_freigabe(user))
    db.add(photo)
    # Session „zuletzt geändert" bumpen -> App-Cache lädt das Detail (mit neuem Foto) nach.
    db.query(models.Session).filter_by(id=session_id).update({models.Session.updated_at: func.now()})
    db.commit()
    from ..media import thumb_url
    return {"id": photo.id, "url": photo.url, "thumb_url": thumb_url(photo.url)}


@router.delete("/{session_id}/photos/{photo_id}")
def delete_photo(
    session_id: int,
    photo_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    _owned(db, user, session_id)
    photo = db.get(models.SessionPhoto, photo_id)
    if photo is None or photo.session_id != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    from ..media import delete_media

    delete_media(photo.url)
    db.delete(photo)
    db.query(models.Session).filter_by(id=session_id).update({models.Session.updated_at: func.now()})
    db.commit()
    return {"ok": True}


# --- Videos (mehrere YouTube-Links pro Session, analog zu Fotos) ---
@router.get("/{session_id}/videos")
def list_videos(
    session_id: int,
    request: Request,
    _user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _readable(db, session_id, _user)
    rows = (
        db.query(models.SessionVideo)
        .filter_by(session_id=session_id, blocked=False).filter(sichtbar(models.SessionVideo)).order_by(models.SessionVideo.id).all()
    )
    # IG/TikTok nur an Clients, die sie anzeigen können (Web/App>=Min) — sonst nur YouTube.
    return filter_videos([{"id": v.id, "youtube_url": v.youtube_url} for v in rows], request)


@router.post("/{session_id}/videos")
def add_video(
    session_id: int,
    body: SessionVideoIn,
    user: models.User = Depends(require_social),   # UGC-Erstellung — unter 13 gesperrt
    db: Session = Depends(get_db),
) -> dict:
    s = _owned(db, user, session_id)
    url = _clean_youtube(body.youtube_url)
    if url is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Keine YouTube-URL")
    n = db.query(models.SessionVideo).filter_by(session_id=session_id).count()
    if n >= MAX_VIDEOS_PER_SESSION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Max. {MAX_VIDEOS_PER_SESSION} Videos")
    dup = db.query(models.SessionVideo).filter_by(session_id=session_id, youtube_url=url).first()
    if dup is not None:
        return {"id": dup.id, "youtube_url": dup.youtube_url}
    video = models.SessionVideo(session_id=session_id, user_id=user.id, youtube_url=url, freigabe_offen=braucht_freigabe(user))
    db.add(video)
    db.flush()
    _sync_video_mirror(db, s)
    # Session „zuletzt geändert" bumpen -> App-Cache lädt das Detail (mit neuem Video) nach.
    db.query(models.Session).filter_by(id=session_id).update({models.Session.updated_at: func.now()})
    db.commit()
    return {"id": video.id, "youtube_url": video.youtube_url}


@router.delete("/{session_id}/videos/{video_id}")
def delete_video(
    session_id: int,
    video_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = _owned(db, user, session_id)
    video = db.get(models.SessionVideo, video_id)
    if video is None or video.session_id != session_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Video not found")
    db.delete(video)
    db.flush()
    _sync_video_mirror(db, s)
    db.query(models.Session).filter_by(id=session_id).update({models.Session.updated_at: func.now()})
    db.commit()
    return {"ok": True}


# =============== Sportart-Klassifikation (docs/sport-classification.md) ===============
# Drei Endpunkte, drei Rollen:
#   * FREMDE melden nur „sieht nicht nach Pumpfoil aus" — ohne Kategorie. Es ist eine Bitte an den
#     Besitzer, keine Entscheidung (Jans Vorgabe: freundlich formuliert, Zuordnung beim Ersteller).
#   * BESITZER (und Admin) ordnen zu.
#   * BESITZER kann widersprechen -> Admin entscheidet.
# Wirkung erst beim ZWEITEN unabhängigen Melder: eine einzelne anonyme Meldung wäre sonst eine Waffe
# gegen den Führenden in der Rangliste.

# „wake" ist am 05.08. in DREI Kategorien aufgeteilt worden, weil es beim Pumpen verschiedene
# Dinge sind (Jans Vorgabe): `wakethief` = die Welle eines FREMDEN Boots mitnehmen (Fähre,
# Motorboot — man nutzt die Kraft der Welle, pumpt aber selbst raus und dazwischen), `towed` =
# am Seil hinter einem Boot geschleppt (keine Eigenleistung), `surf_wave` = Ozeanwelle am Strand.
# `wake` ist damit NICHT mehr auswählbar; die drei Altbestände behalten den Wert und ihr Label,
# damit nichts unbeschriftet dasteht (Umsortieren ist eine Einzelfall-Entscheidung des Besitzers).
# `parawing` kam am 13.09.2026 dazu (Jan): Lowkite, Parawing und Parakite sind DASSELBE —
# ein Tuchfluegel ohne Gestaenge, der angeschoben und oft wieder weggepackt wird. Deshalb
# EIN Wert und alle drei Namen im Label, statt drei Kategorien fuer eine Sache.
# `foil_scoot` kam am 22.09.2026 dazu (Jan: „Foil Scoot als weitere sportart mit aufnehmen").
# Bewusst OHNE erklaerenden Zusatz im Label, anders als bei `wakethief` und `parawing`: wie die
# Disziplin genau abgegrenzt ist, hat Jan nicht gesagt, und eine erfundene Klammer stuende in
# 18 Sprachen falsch da (Regel: lieber Luecke als geraten). Einsortiert hinter `foildrive`,
# damit `other` letzter bleibt.
# Seit 25.10.2026 aus der EINEN Liste (data/sportarten.json, app/sportarten.py) — hier nur noch durchgereicht, damit
# die vielen `from .sessions import SPORTS` weiter gelten.
from ..sportarten import SPORTS  # noqa: E402
from ..training import TRAINING  # noqa: E402
# Stillgelegte Werte: NICHT mehr zuordenbar (die Validierung prüft nur SPORTS), aber ihre
# Altbestände bleiben sichtbar — Kategorie-Ansichten iterieren SPORTS + SPORTS_LEGACY, sonst
# fielen bestehende Sessions bei einer Umbenennung stumm aus jeder Kategorie heraus.
from ..sportarten import SPORTS_LEGACY  # noqa: E402
DATA_QUALITY = ("ok", "false_data", "duplicate", "test")
# Federation (02.12.2026): „eigene Messung des Betreibers" — per REST nur mit Kennzahlen angelegt
# (federation/rest_messung.py), ohne unsere Auswertung, also nicht vergleichbar. Ein data_quality-Wert, weil jede
# Wertung (Community, Bestenlisten, Rekorde, Spots, Events, Stufe 1/2) schon `data_quality == "ok"` verlangt. Nicht in
# DATA_QUALITY: weder setzbar noch (unten) wieder wegnehmbar. Sichtbar beim Fahrer: eigene Liste + Foiler-Seite.
DQ_BETREIBER = "betreiber"
# Ab wie vielen Meldern eine Session unklassifiziert wird. Seit 2026-07-27 **1** (Jan): „mach mal das
# bereits eine meldung 'nicht pumpfoil' ausreicht zum melden, ausblenden und im admin-bereich mir
# anzeigen, wenn dann jemand stoert sperren wir dem die funktion." Der Griefing-Schutz ist damit nicht
# weg, sondern verlagert: jede Meldung ist im Admin-Bereich mit Melder sichtbar, und wer stört,
# verliert die Funktion (User.flag_blocked). Das ist die bessere Reihenfolge — es hilft dem
# Normalfall (eine ehrliche Meldung wirkt sofort) und bestraft nur den Ausnahmefall.
FLAGS_TO_HIDE = 1


class ClassifyIn(BaseModel):
    sport: str | None = None
    data_quality: str | None = None


class FlagIn(BaseModel):
    note: str | None = None


class AppealIn(BaseModel):
    text: str | None = None


def _session_or_404(db: Session, session_id: int) -> models.Session:
    s = db.get(models.Session, session_id)
    if s is None or s.deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session nicht gefunden")
    return s


@router.post("/{session_id}/not-pumpfoil")
def flag_not_pumpfoil(
    session_id: int, body: FlagIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """„Sieht nicht nach Pumpfoil aus" von einem ANDEREN Nutzer. Setzt keine Kategorie."""
    s = _session_or_404(db, session_id)
    if s.user_id == user.id:
        # Der Besitzer braucht das nicht: er ordnet direkt zu (PUT /classification).
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Eigene Session bitte direkt zuordnen")
    if s.pumpfoil_override is True:
        # Ein Admin hat „doch Pumpfoil" entschieden -> weitere Meldungen wirken nicht mehr, sonst
        # könnten zwei neue Melder die Entscheidung einfach überstimmen.
        return {"ok": True, "counted": False, "needs_classification": False}
    if getattr(user, "flag_blocked", False):
        # Admin hat diesem Nutzer das Melden entzogen (Missbrauch). Bewusst 403 mit klarer Meldung
        # statt stillem Ignorieren — sonst meldet er weiter und wundert sich.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Melden ist für dein Konto deaktiviert")
    # Wer sich gegenseitig blockiert hat, soll sich nicht über Meldungen erreichen können.
    blocked = db.query(models.UserBlock).filter(
        or_(and_(models.UserBlock.blocker_id == user.id, models.UserBlock.blocked_id == s.user_id),
            and_(models.UserBlock.blocker_id == s.user_id, models.UserBlock.blocked_id == user.id))).first()
    if blocked is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nicht möglich")
    existing = db.query(models.SessionFlag).filter_by(session_id=s.id, user_id=user.id).first()
    note = (body.note or "").strip()[:500] or None
    if existing is not None and note and not existing.note:
        existing.note = note                  # erst „Melden" (ohne Notiz, 24.12.2026 umgeleitet), dann mit Notiz
    if existing is None:
        db.add(models.SessionFlag(session_id=s.id, user_id=user.id, note=note))
        db.flush()
    n = db.query(func.count(models.SessionFlag.id)).filter_by(session_id=s.id).scalar() or 0
    if n >= FLAGS_TO_HIDE and not s.needs_classification:
        s.needs_classification = True
    db.commit()
    # BEWUSST KEIN Push (Jan, 2026-07-27: „eigentlich braucht es garkeinen push bei sowas finde ich,
    # der hinweis reicht"). Der Besitzer sieht den Hinweis auf der Startseite und das Badge an der
    # Karte — beides bleibt stehen, bis er zuordnet. Ein Push wäre hier zudem unangenehm: er kommt
    # unaufgefordert und klingt nach Vorwurf, während der Hinweis auf der Seite in Ruhe erklärt wird.
    return {"ok": True, "counted": True, "flags": n, "needs_classification": bool(s.needs_classification)}


@router.put("/{session_id}/classification")
def set_classification(
    session_id: int, body: ClassifyIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
) -> dict:
    """Zuordnen — durch den BESITZER oder einen ADMIN (gleichberechtigt, Jans Vorgabe)."""
    s = _session_or_404(db, session_id)
    is_admin = bool(getattr(user, "is_admin", False))
    if s.user_id != user.id and not is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nicht deine Session")
    # Ausgangszustand merken: geaendert wird nur neu gerechnet, wenn sich WIRKLICH etwas
    # aendert (sonst kostet jeder Klick auf dieselbe Kategorie eine Analyse).
    _vorher_class = s.sport_class
    _vorher_dq = s.data_quality
    sport = body.sport if body.sport in SPORTS else None
    dq = body.data_quality if body.data_quality in DATA_QUALITY else None
    if s.data_quality == DQ_BETREIBER and dq is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "eigene_messung")   # Betreiber-Messung bleibt unvergleichbar
    if sport is None and dq is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kategorie fehlt")
    # LOCH, das der erste Test aufgedeckt hat: ohne diese Sperre könnte der Besitzer nach zwei
    # Meldungen einfach „pumpfoil" wählen und die Meldungen damit aushebeln. Zurück auf Pumpfoil
    # führt deshalb NUR über den Widerspruch, den der Admin entscheidet (Jans Ablauf). In jede
    # ANDERE Kategorie darf er frei zuordnen — das ist ja der Sinn der Bitte.
    # ABER: diese Sperre gilt nur gegen MENSCHLICHE Meldungen. Hat die automatische Erkennung die
    # Frage gestellt (sport_source „auto", keine Meldung), darf der Besitzer direkt widersprechen —
    # die Maschine ist die schwaechste Quelle, und einen Admin-Umweg fuer ihren Irrtum zu verlangen
    # waere gegenueber dem Nutzer unverschaemt.
    _gemeldet = bool(db.query(models.SessionFlag)
                     .filter(models.SessionFlag.session_id == s.id).first())
    if (not is_admin and s.needs_classification and _gemeldet
            and (sport in (None, "pumpfoil")) and (dq in (None, "ok"))):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Bitte Widerspruch einlegen — das entscheidet ein Admin")
    _alt_sport = s.sport_class
    if sport is not None:
        s.sport_class = sport
        # Equipment je Sportart (19.10.2026): unberuehrte Felder auf den Standard der neuen
        # Sportart — ein Nutzer stellte Wing-Sessions um und musste jedes Mal das Foil nachtragen.
        from ..equipment_sport import umstellen
        umstellen(s, s.user, _alt_sport, sport)
        # Nachtraeglich auf eine Wind-Sportart umgestellt -> Wind am Spot holen und cachen.
        if (background_tasks is not None and sportprofil.profil(sport)["gruppe"] == "wind"
                and sportprofil.profil(_alt_sport)["gruppe"] != "wind"):
            from ..sessionwind import vorholen
            background_tasks.add_task(vorholen, s.id)
    if dq is not None:
        s.data_quality = dq
    s.sport_source = "admin" if is_admin else "owner"
    from .. import manuell
    manuell.merken(s, "sportart")
    # Zugeordnet heißt: die Frage ist beantwortet, der Widerspruch damit erledigt.
    s.needs_classification = False
    s.appeal_text = None
    s.appeal_at = None
    if is_admin and s.sport_class == "pumpfoil" and s.data_quality == "ok":
        # Admin sagt „doch Pumpfoil" -> gegen weitere Meldungen sperren (überlebt auch Reanalysen,
        # s. Kommentar an Session.pumpfoil_override).
        s.pumpfoil_override = True
    # Ist die Session keine Pumpfoil-Session mehr, gehoert ein AUTOMATISCHER Zuschnitt weg: er
    # stammt aus „erster Lauf minus 15 s" der Pumpfoil-Erkennung und schneidet bei einer anderen
    # Sportart echte Fahrzeit ab (s. analysis.maybe_auto_trim, Jan 10.09.2026). Ohne diesen Schritt
    # wirkte die Regel nur auf KUENFTIGE Sessions — umklassifiziert wird aber nachtraeglich, der
    # Zuschnitt steht dann längst (Fall Session A: 792 s abgeschnitten, 9 Minuten Fahrt). (Fall 2026-09-10-i)
    #
    # NUR der automatische (`trim_auto`). Einen vom Nutzer gesetzten Zuschnitt anzufassen waere
    # eine Anmassung — er hat ihn ausdruecklich gewaehlt. `trim_auto = None` heisst „wieder offen
    # fuer die Automatik", genau wie beim Aufheben in set_trim.
    zuschnitt_weg = ((s.sport_class or "pumpfoil") != "pumpfoil" and s.trim_auto
                     and (s.trim_start_ms is not None or s.trim_end_ms is not None))
    if zuschnitt_weg:
        s.trim_start_ms = None
        s.trim_end_ms = None
        s.trim_auto = None
    db.commit()
    # NEU ANALYSIEREN, sobald sich die Zuordnung wirklich geaendert hat — in BEIDE Richtungen.
    #
    # Die Analyse haengt an beiden Feldern, nicht nur am Zuschnitt:
    #   - weg von Pumpfoil -> der automatische Zuschnitt faellt (oben) und das
    #     Fremdkraft-Urteil entfaellt (analysis/__init__.py:466).
    #   - HIN zu Pumpfoil  -> die Schranke gegen fremde DATEI-Sportarten wird aufgehoben
    #     (`_mensch_sagt_pumpfoil`), aus `detection='none'` wird `gps_only`.
    #
    # Ohne die Neuanalyse blieb das GESPEICHERTE Ergebnis stehen, und die Aussage des Menschen
    # aenderte nichts. Belegt am 10.09.2026 an zwei Nutzer-Meldungen: Session A stand auf (Fall 2026-09-10-j)
    # owner+pumpfoil und trotzdem auf 0 Laeufe — eine Neuanalyse findet 22. Und Fahrer B haette seine
    # beiden Sessions umstellen koennen, ohne dass sich etwas bewegt (dort: 15 Laeufe).
    #
    # Nur bei echter Aenderung: derselbe Wert nochmal gewaehlt kostet keine Analyse.
    #
    # IM HINTERGRUND, nicht vor der Antwort (14.10.2026): die Zuordnung selbst steht oben schon
    # committet, nur die Zahlen ziehen nach. Synchron dauerte das bei haengendem Overpass bis
    # 95 s (#16753) — die iOS-App gab nach 20 s mit „Konnte nicht gespeichert werden" auf,
    # obwohl alles gespeichert war. Die Clients laden danach ohnehin neu; der `updated_at`-Stempel
    # der Analyse bricht ihren ETag-Cache, sobald die neuen Zahlen da sind.
    if sport is not None and dq is None and s.sport_class != _vorher_class:
        # Erst jetzt Ski/Snowboard: parallele Aufnahme mit einem zweiten Geraet nur einmal zaehlen (05.12.2026)
        from ..doppelaufnahme import markieren
        markieren(db, s)
    neu_rechnen = bool(zuschnitt_weg or s.sport_class != _vorher_class or s.data_quality != _vorher_dq)
    if neu_rechnen and background_tasks is not None:
        background_tasks.add_task(_klassifikation_nachrechnen, s.id)
    elif neu_rechnen:
        # Direkter Aufruf aus Python (admin.sportregel_anwenden): dort gibt es keinen Request-
        # Hintergrund, der Aufrufer arbeitet danach mit derselben DB-Session weiter -> synchron.
        run_analysis(db, s)
        _spot_nachziehen(db, s)
    return {"ok": True, "sport_class": s.sport_class, "data_quality": s.data_quality,
            "sport_source": s.sport_source, "reanalyzing": neu_rechnen}


# Wie lange eine `complete`-Session unveraendert stehen muss, bevor der Detail-Abruf ihre finale
# Analyse nachholt. Eine laufende Analyse braucht bei haengendem Overpass bis gut eine Minute
# (#16753: 95 s); 5 min lassen ihr Luft und halten die Wartezeit fuer den Nutzer klein. Der
# Aufraeum-Lauf (ingest.HAENGER_RUHE_MIN, 15 min) bleibt der zweite Rueckweg.
SICHERHEITSNETZ_RUHE_MIN = 5


def _complete_haengt(s: models.Session, jetzt: datetime | None = None) -> bool:
    stand = s.updated_at or s.created_at
    if stand is None:
        return True
    if stand.tzinfo is None:
        stand = stand.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    return stand <= jetzt - timedelta(minutes=SICHERHEITSNETZ_RUHE_MIN)


def _klassifikation_nachrechnen(session_id: int) -> None:
    """Neuanalyse nach einer Zuordnung, in eigener DB-Session (die des Requests ist dann zu)."""
    import logging
    db = SessionLocal()
    try:
        s = db.get(models.Session, session_id)
        if s is not None and not s.deleted:
            run_analysis(db, s)
            _spot_nachziehen(db, s)
    except Exception:  # noqa: BLE001 — Hintergrund: protokollieren, nie still schlucken
        db.rollback()
        logging.getLogger(__name__).exception("Neuanalyse nach Zuordnung, Session %s", session_id)
    finally:
        db.close()


@router.post("/{session_id}/appeal")
def appeal_classification(
    session_id: int, body: AppealIn,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """„War doch Pumpfoiling" — Widerspruch des Besitzers, landet in der Admin-Warteschlange."""
    s = _session_or_404(db, session_id)
    if s.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nicht deine Session")
    if not s.needs_classification:
        # Nichts offen -> nichts zu widersprechen. Sonst landen sinnlose Einträge in der
        # Admin-Warteschlange und verdecken die echten Fälle.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Für diese Session ist nichts offen")
    s.appeal_text = (body.text or "").strip()[:1000] or "—"
    s.appeal_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


# --- Abmessungen des Rigs fuer die Lage-Zeichnung -------------------------------------------
# GEMESSEN ist nur, was der Nutzer gepflegt hat: Spannweite und Flaeche kommen aus dem Katalog
# (`foils`/`stabs`), Mastlaenge und Boardlaenge aus der Session bzw. seinem Standard-Setup. Die
# mittlere Fluegeltiefe ergibt sich daraus als Flaeche/Spannweite — die Zeichnung muss sie nicht
# raten.
#
# NICHT gemessen und deshalb hier als ANNAHME, bis Jan nachmisst (20.09.2026): wo Mast und
# Fluegel LAENGS sitzen. Jans Beschreibung ist die Vorlage — „das Foil ist ziemlich genau zentral
# in der Mitte unter dem Board, der Stab ist kurz hinter dem Ende des Boards", der Mast am
# hinteren Ende. Daraus als Anteil der Boardlaenge, Nullpunkt ist der Frontfluegel:
X_MAST_ANTEIL = -0.38      # Mast, vom Frontfluegel nach hinten (Boardende liegt bei -0.5)
X_STAB_ANTEIL = -0.62      # Stab, also knapp hinter dem Boardende
# Rueckfall, wenn im Setup nichts steht. Bewusst ein typisches Pump-Setup, keine Nullen: eine
# Zeichnung ohne Masse waere keine Zeichnung.
RIG_STANDARD = {"board_len_cm": 110.0, "mast_len_cm": 75.0,
                "foil_span_cm": 120.0, "foil_area_cm2": 1200.0,
                "stab_span_cm": 40.0, "stab_area_cm2": 200.0}


def _rig_geometrie(db: Session, s: models.Session) -> dict:
    """Abmessungen des Foils in ZENTIMETERN, plus die Laengspositionen (x, nach vorn positiv).

    Nullpunkt ist der Frontfluegel: er traegt den Auftrieb und ist damit der Punkt, um den die
    Zeichnung in allen drei Ansichten dreht. Jeder Wert traegt in `gemessen` mit, ob er aus den
    Daten kommt oder eine Annahme ist — die Oberflaeche soll das sagen koennen.
    """
    st: dict = {}
    if s.user and s.user.settings_json:
        try:
            st = json.loads(s.user.settings_json) or {}
        except ValueError:
            st = {}

    g: dict = {}
    gemessen: dict[str, bool] = {}

    def setze(feld: str, wert, standard: float) -> None:
        g[feld] = float(wert) if wert else standard
        gemessen[feld] = bool(wert)

    foil_id = s.foil_id if s.foil_id is not None else st.get("foil_id")
    foil = db.get(models.Foil, int(foil_id)) if foil_id else None
    setze("foil_span_cm", foil.span_cm if foil else None, RIG_STANDARD["foil_span_cm"])
    setze("foil_area_cm2", foil.area_cm2 if foil else None, RIG_STANDARD["foil_area_cm2"])

    stab_id = s.stab_id
    stab = db.get(models.Stab, int(stab_id)) if stab_id else None
    setze("stab_span_cm", stab.span_cm if stab else None, RIG_STANDARD["stab_span_cm"])
    setze("stab_area_cm2", stab.area_cm2 if stab else None, RIG_STANDARD["stab_area_cm2"])

    setze("mast_len_cm", s.mast_len_cm,
          RIG_STANDARD["mast_len_cm"])

    board_id = s.board_id
    board = db.get(models.Board, int(board_id)) if board_id else None
    setze("board_len_cm", board.length_cm if board else None, RIG_STANDARD["board_len_cm"])

    # Mittlere Fluegeltiefe = Flaeche / Spannweite. Fuer Jans SIRUS 2000 sind das 12,8 cm, fuer
    # den Stab Fluid H 4,8 cm — die Zeichnung bekommt damit echte Proportionen statt Schaetzern.
    g["foil_chord_cm"] = round(g["foil_area_cm2"] / max(g["foil_span_cm"], 1.0), 1)
    g["stab_chord_cm"] = round(g["stab_area_cm2"] / max(g["stab_span_cm"], 1.0), 1)

    lb = g["board_len_cm"]
    g["x_foil_cm"] = 0.0
    g["x_mast_cm"] = round(X_MAST_ANTEIL * lb, 1)
    g["x_stab_cm"] = round(X_STAB_ANTEIL * lb, 1)
    g["fuse_len_cm"] = round(abs(g["x_stab_cm"] - g["x_foil_cm"]), 1)
    gemessen["x_mast_cm"] = gemessen["x_stab_cm"] = False     # s. Kommentar oben
    g["shim_deg"] = float(s.shim_deg if s.shim_deg is not None else 0.0)
    g["gemessen"] = gemessen
    g["name"] = {"foil": f"{foil.brand} {foil.model}" if foil else None,
                 "stab": f"{stab.brand} {stab.model}" if stab else None,
                 "board": board.name if board else None}
    return g


def _lage_antwort(
    db: Session,
    s: models.Session,
    run: int | None = None,
    yaw_window_s: float = 1.0,
    height_window_s: float | None = None,
    # Freies Fenster in SESSION-ms — fuer Startversuche, die keine Lauf-Nummer haben. Die
    # Oberflaeche holt ihre Zeiten aus `/attempts` (dort stehen sie schon in Session-ms).
    from_ms: int | None = None,
    to_ms: int | None = None,
    pad_s: float = 10.0,
    hz: float = 20.0,
    je_lauf: bool = False,
    nur_laeufe: bool = False,
) -> dict:
    """Lage des Bretts (Pitch/Roll absolut, Gierwinkel-Aenderung je Fenster) fuer einen Lauf.

    AUF ABRUF gerechnet, nichts gespeichert: eine Stunde bei 120 Hz sind 430.000 Samples je
    Achse — das gehoert nicht in die Analyse-Tabelle. Ein Lauf dauert 30-300 s, das Fenster
    dafuer ist in Millisekunden gerechnet.

    Nur sinnvoll fuer `placement = "board"`; bei allem anderen misst das Geraet den Fahrer und
    nicht das Brett. Der Endpunkt liefert trotzdem, sagt aber im Feld `placement`, woran man ist —
    die Oberflaeche entscheidet, ob sie es zeigt.
    """
    # NUR die Kennzahlen je Lauf, aus dem Speicher (analysis/lage_cache.py) — fuer die Lauf-Tabellen,
    # die von der Antwort sonst nichts brauchen. Die volle Antwort rechnet zusaetzlich die Lage-Kurven
    # der ganzen Aufnahme, und das allein dauerte 3-10 s (13.10.2026).
    if nur_laeufe:
        from ..analysis.lage_cache import laeufe_der_session
        d = laeufe_der_session(db, s)
        return {"ok": True, "session_id": s.id, "placement": s.placement, "laeufe": d.get("je_lauf") or []}

    uuid = s.session_uuid

    acc = storage.load_accel(uuid)
    gyr = storage.load_gyro(uuid)
    if len(acc) < 4:
        return {"ok": False, "grund": "keine Beschleunigungsdaten", "placement": s.placement}
    t_acc = lage.zeitachse(storage.load_accel_t0(uuid), storage.chunk_laengen(uuid, "accel"))
    t_gyr = lage.zeitachse(storage.load_gyro_t0(uuid), storage.chunk_laengen(uuid, "gyro"))
    if len(t_acc) != len(acc):
        # Ohne `.t0`-Sidecars laesst sich keine exakte Achse bauen (Altbestand, FIT-Import).
        # Lieber nichts liefern als eine geratene Zeitachse — genau davor warnt DATA-PIPELINE.
        return {"ok": False, "grund": "keine exakte Zeitachse", "placement": s.placement}
    if len(t_gyr) != len(gyr):
        gyr, t_gyr = np.empty((0, 3)), np.empty(0)
    # Kompass fuer vorn/hinten (`lage.richtung_messen`) — optional, None ohne Magnetometer.
    mag = lage.magnetfeld(storage.load_mag(uuid),
                          lage.zeitachse(storage.load_mag_t0(uuid), storage.chunk_laengen(uuid, "mag")))

    # Lauf-Fenster in SESSION-ms. Die gespeicherten Segmente sind auf den Trim re-based
    # (docs/DATA-PIPELINE.md) -> Trim-Offset wieder drauf, sonst liegt das Fenster daneben.
    von = bis = None
    laeufe = 0
    try:
        segmente = json.loads(s.result.segments_json) if s.result and s.result.segments_json else []
    except (ValueError, AttributeError):
        segmente = []
    laeufe = len(segmente)
    off = int(s.trim_start_ms or 0)
    if run is not None:
        if not 0 <= run < laeufe:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Lauf gibt es nicht")
        g = segmente[run]
        von = int(g.get("t_start_session_ms", int(g["t_start_ms"]) + off))
        bis = int(g.get("t_end_session_ms", int(g["t_end_ms"]) + off))
    elif from_ms is not None and to_ms is not None:
        if to_ms <= from_ms:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "to_ms muss groesser als from_ms sein")
        von, bis = int(from_ms), int(to_ms)

    # Rand um die Auswahl (Jan, 21.09.: „10 Sekunden vor und nach dem erkannten Lauf noch mit
    # sehen"). Der Anlauf und das Ende sind oft das Interessante — der Dropstart liegt VOR dem
    # ersten Punkt, den die Geschwindigkeit als Lauf zaehlt. Die Auswahl selbst geht ungekuerzt
    # mit zurueck, damit die Kurven zeigen koennen, wo der Lauf wirklich anfaengt.
    auswahl = (von, bis) if von is not None and bis is not None else None
    if auswahl and pad_s:
        von = max(0, int(von - pad_s * 1000))
        bis = int(bis + pad_s * 1000)

    bereiche = lage.laufbereiche(segmente, off)
    starts = [float(g.get("t_start_session_ms", float(g["t_start_ms"]) + off))
              for g in segmente if g.get("t_start_ms") is not None]

    # MONTAGE-DREHUNG FUER DIESEN AUSSCHNITT (23.09.2026, Befund an Session A). (Fall 2026-09-23-i)
    #
    # Die Drehung ist eine Eigenschaft davon, WIE DAS HANDY IN DIESEM MOMENT auf dem Brett
    # liegt. Bleibt sie ueber die Aufnahme gleich, ist ein Wert fuer alles richtig; aendert sie
    # sich, ist ein einzelner Wert fuer mindestens einen Lauf zwangslaeufig falsch. Also muss
    # der gezeigte Ausschnitt entscheiden, nicht die Aufnahme.
    #
    # Vorher tat das die Ansicht nicht, und an Session A fiel es auf: Jan hatte das Handy zwischen
    # den beiden Laeufen ABSICHTLICH gedreht (314,9° gegen 195,5°, 61° Achsenabstand).
    # `aufnahme_eigenschaften` bestimmt EINE Achse ueber alle Laeufe zusammen — die beiden
    # loeschen sich gegenseitig aus, die Klarheit faellt unter die Schwelle, und die Funktion
    # gibt auf: `quelle = "keine"`, `rot = 0`. Die ganze Ansicht rechnete danach UNGEDREHT, also
    # mit vermischtem Nicken und Rollen. Fuer Lauf 1 landete die Takterkennung dadurch bei
    # 0,66 Hz statt 1,59 Hz, das Hub-Fenster wurde zu lang und der Hub kam mit 36 cm statt
    # 16 cm heraus. Aufgefallen ist es nur an der gelben Hub-Warnung, die damit voellig recht
    # hatte — die Tabelle darunter rechnete laengst je Lauf und zeigte die richtigen Werte.
    #
    # Wenn die Montage NICHT wechselt, aendert das hier nichts: dann ist die Drehung des Laufs
    # dieselbe wie die der Aufnahme. Geprueft an allen Sessions mit Kreisel.
    rot_fest = float(s.attitude_rot_deg) if s.attitude_rot_deg is not None else None
    rot_quelle_fest = "manuell" if rot_fest is not None else None
    richtung_fest: bool | None = True if rot_fest is not None else None
    if rot_fest is None and bereiche:
        _ganze = lage.aufnahme_eigenschaften(acc, t_acc, gyr, t_gyr, bereiche, starts,
                                             gps=storage.load_gps(uuid), rot_vorgabe=None, mag=mag)
        if _ganze.get("quelle") == "keine":
            # Nur DANN eingreifen. Die Einschraenkung ist nicht Vorsicht, sondern das Ergebnis
            # des Regressions-Laufs: erst hatte ich die Ansicht IMMER auf die Lauf-Drehung
            # gestellt, und dabei aenderten sich 10 von 15 Aufnahmen mit Kreisel. Nicht nur
            # kosmetisch — #9650 sprang um 178° (die Richtungsfrage entscheidet sich je Lauf
            # anders), und bei Session A Lauf 14 fiel die eigene Drehung auf 0° zurueck, obwohl die (Fall 2026-09-23-j)
            # Aufnahme 82,3° kennt. Das waere an vielen Stellen schlechter gewesen als vorher.
            #
            # Wenn die Aufnahme als Ganzes eine klare Achse hat, war die Montage konstant, und
            # die Aufnahme-Drehung ist fuer jeden Ausschnitt richtig. Nur wenn sie KEINE findet,
            # lag entweder ein Montagewechsel vor (Session B: 314,9° gegen 195,5°, die beiden
            # loeschen sich im Mittel aus) oder das Signal ist schwach — und dann ist jede
            # gemessene Drehung besser als gar keine. Denn "keine" heisst nicht "unbekannt",
            # sondern rechnet mit 0°, also mit der Behauptung "laengs, Nase vorn".
            _m = lage.montage_je_lauf(acc, t_acc, gyr, t_gyr, bereiche, starts,
                                      gps=storage.load_gps(uuid), rot_vorgabe=None, mag=mag)
            _je = _m["je_lauf"]
            _wahl = None
            if run is not None and run < len(_je):
                # Genau die Drehung, die auch in der Lauf-Tabelle steht — sonst zeigten Ansicht
                # und Tabelle fuer denselben Lauf verschiedene Zahlen.
                _wahl = _je[run]
            elif auswahl and _je:
                # Freies Fenster (Startversuch): der Lauf mit der groessten Ueberschneidung.
                _v, _b = auswahl
                _max = 0.0
                for _i, (_a, _e) in enumerate(bereiche):
                    _u = min(_b, _e) - max(_v, _a)
                    if _u > _max and _i < len(_je):
                        _wahl, _max = _je[_i], _u
            if _wahl is not None:
                rot_fest, rot_quelle_fest = float(_wahl["rot_deg"]), _wahl["rot_quelle"]
                richtung_fest = bool(_wahl.get("richtung_bestimmt"))
            elif _m["gruppe_rot_deg"] is not None:
                # Gesamtansicht: die Drehung der groessten Montage-Gruppe, also "so lag das
                # Handy die meiste Zeit". Ein Wert muss es sein, und dieser ist der belegteste.
                rot_fest, rot_quelle_fest = float(_m["gruppe_rot_deg"]), "gruppe"
                richtung_fest = any(bool(e.get("richtung_bestimmt")) for e in _je
                                    if e["rot_deg"] == _m["gruppe_rot_deg"])

    # Nullpunkt-Bezug: ALLE Laeufe, auch wenn nur einer gezeigt wird. Die Null ist eine
    # Eigenschaft der Montage, nicht des Ausschnitts — sonst spraenge der Winkel beim
    # Umschalten zwischen den Laeufen.
    erg = lage.lage_berechnen(acc, t_acc, gyr, t_gyr,
                              ziel_hz=hz, yaw_fenster_s=yaw_window_s,
                              t_von_ms=von, t_bis_ms=bis,
                              ref_bereiche_ms=bereiche,
                              hub_fenster_s=height_window_s,
                              # None = Automatik (Achse + Anfahrt). Ein gesetzter Wert gewinnt —
                              # das ist jetzt auch die Drehung DIESES Ausschnitts, s. oben.
                              rot_deg=rot_fest,
                              # Die Spur als GEGENPROBE fuers Gieren: Kurs ueber Grund und
                              # Gieren sind dieselbe Groesse (s. `lage.gier_gegen_gps`). Roh,
                              # ungetrimmt — die Funktion sucht sich ihre Laufbereiche selbst.
                              gps=storage.load_gps(uuid),
                              # ECHTE Lauf-Anfaenge, nicht die an den Raendern gekuerzten aus
                              # `laufbereiche` — die Anfahrt lebt genau von diesen Sekunden.
                              lauf_starts_ms=starts, mag=mag)
    # Technik-Kennzahlen des gewaehlten Laufs (Mittelteil, ab 30 s), mit und ohne Fliehkraft-
    # Korrektur nebeneinander (Jan, 08.10.2026: die unkorrigierte Fassung bleibt sichtbar). Die
    # Kurven oben sind die korrigierte Fassung; die zweite Rechnung kostet nur, wenn ein Lauf gewaehlt ist.
    erg["technik"] = None
    if run is not None and auswahl:
        ohne = lage.lage_berechnen(acc, t_acc, gyr, t_gyr, ziel_hz=hz, yaw_fenster_s=yaw_window_s,
                                   t_von_ms=von, t_bis_ms=bis, ref_bereiche_ms=bereiche,
                                   hub_fenster_s=height_window_s, rot_deg=rot_fest,
                                   gps=storage.load_gps(uuid), lauf_starts_ms=starts, mag=mag,
                                   fliehkraft=False)
        erg["technik"] = {"mit": lage.technik_kennzahlen(erg, *auswahl),
                          "ohne": lage.technik_kennzahlen(ohne, *auswahl),
                          "fliehkraft": erg.get("fliehkraft"),
                          "min_s": lage.TECHNIK_MIN_S, "rand_s": lage.TECHNIK_RAND_S}
    # `lage_berechnen` meldet jede Vorgabe als „manuell" — hier weiss die Antwort es besser.
    if rot_quelle_fest:
        erg["rot_quelle"] = rot_quelle_fest
    # Ebenso, ob vorn/hinten GEMESSEN ist (s. `lage.richtung_messen`) — die Vorgabe
    # aus der Montage je Lauf gilt fuer `lage_berechnen` als „bekannt", ist es aber nur, wenn die
    # Montage es gemessen hat.
    if richtung_fest is not None:
        erg["richtung_bestimmt"] = richtung_fest
    # Die ungekuerzte Auswahl, damit die Oberflaeche den Rand vom Lauf unterscheiden kann.
    erg["auswahl_von_ms"] = auswahl[0] if auswahl else None
    erg["auswahl_bis_ms"] = auswahl[1] if auswahl else None
    erg["session_id"] = s.id
    erg["run"] = run
    erg["runs"] = laeufe
    erg["placement"] = s.placement
    erg["rig"] = _rig_geometrie(db, s)
    # Kennzahlen je Lauf nur auf Anforderung: sie kosten einen eigenen Durchgang JE LAUF (die
    # Montage wird dort neu bestimmt, s. `lage.kennzahlen_je_lauf`). Die Lauf-Tabelle holt sie
    # einmal, die Lage-Ansicht selbst braucht sie nicht.
    # Seit 13.10.2026 aus dem Speicher (analysis/lage_cache.py) — dieselbe Rechnung mit denselben
    # Eingaben, einmal je Session statt bei jedem Aufruf.
    if je_lauf:
        from ..analysis.lage_cache import laeufe_der_session
        erg["laeufe"] = laeufe_der_session(db, s).get("je_lauf") or []
    return erg


# Gemeinsame Query-Parameter der beiden Lage-Endpunkte. Einmal beschrieben, zweimal benutzt —
# sonst laufen die Grenzen (ge/le) zwischen oeffentlichem und angemeldetem Weg auseinander.
def _lage_parameter(
    run: int | None = Query(None, description="Index des Laufs; ohne Angabe die ganze Aufnahme"),
    yaw_window_s: float = Query(1.0, ge=0.1, le=10.0),
    height_window_s: float | None = Query(None, ge=1.0, le=10.0,
                                          description="Hub-Fenster in s; leer = am Pumptakt ausgerichtet"),
    from_ms: int | None = Query(None, ge=0),
    to_ms: int | None = Query(None, ge=0),
    pad_s: float = Query(10.0, ge=0.0, le=60.0,
                         description="Zusaetzliche Sekunden vor und nach der Auswahl"),
    hz: float = Query(20.0, ge=2.0, le=50.0),
    je_lauf: bool = Query(False, description="Kennzahlen je erkanntem Lauf mitliefern "
                                             "(eigene Montage-Drehung je Lauf, s. lage.py)"),
    nur_laeufe: bool = Query(False, description="NUR die Kennzahlen je Lauf, gespeichert "
                                                "(analysis/lage_cache.py), ohne Lage-Kurven"),
) -> dict:
    return dict(run=run, yaw_window_s=yaw_window_s, height_window_s=height_window_s,
                from_ms=from_ms, to_ms=to_ms, pad_s=pad_s, hz=hz, je_lauf=je_lauf, nur_laeufe=nur_laeufe)


@router.get("/{session_id}/attitude")
def board_lage(
    session_id: int,
    p: dict = Depends(_lage_parameter),
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Lage des Bretts fuer einen Lauf — fuer angemeldete Nutzer (s. `_lage_antwort`)."""
    return _lage_antwort(db, _readable(db, session_id, user), **p)


# --- „Sass das Handy am Brett?" — Verdacht aus den Daten -----------------------------------------
#
# Jan, 24.09.2026: „bau das ein ganz oben in den session-details unter den stats oben ueber der
# karte, natuerlich nur bei 'phone' und wenn noch nicht entschieden, hervorgehoben so wie z.b.
# sieht nicht nach pumpfoil aus" — und danach: „der Hinweis soll nur kommen wenn die erkennung
# das sagt, dann erstmal dauerhaft ist ok."
#
# ZWEI MERKMALE, beide aus `kennzahlen_je_lauf`, also aus derselben Rechnung wie die Lauf-Tabelle:
#
#   1. NICKEN GEGEN ROLLEN. Ein festmontiertes Handy nickt im Pumptakt deutlich staerker als es
#      rollt — die Schwingung liegt auf EINER Achse. Sitzt es am Koerper (oder ist die Montage
#      nicht bestimmbar), verteilt sie sich gleichmaessig, das Verhaeltnis geht gegen 1.
#   2. ANTEIL DER LAEUFE MIT SICHEREM HUB. `hub_sicher` verlangt einen klar erkannten Pumptakt.
#      Am Brett ist er fast immer da, am Koerper selten — das Signal ist gedaempft und verschmiert.
#
# GEEICHT AM 24.09.2026 an allem, was es gab (11 Aufnahmen mit Kreisel):
#
#     bestaetigt am Brett   #9650 2,52/1,00 · #9535 1,88/1,00 · #9528 1,28/1,00   -> Treffer
#                           #9484 3,18/0,00                                       -> kein Treffer
#                           Session A 0,95/1,00  (Handy zwischen den Laeufen GEDREHT) -> kein Treffer (Fall 2026-09-24-d)
#     vermutlich am Koerper Session B 0,98/0,11 · Session C 0,93/0,21 · Session D 1,01/0,24   -> kein Treffer
#
# Der Abstand ist gross: das kleinste Verhaeltnis eines Treffers ist 1,28, das groesste der
# Koerper-Gruppe 1,01. Die Schwelle liegt dazwischen.
#
# DIE EICHUNG IST DUENN, und das ist wichtiger als die Trennschaerfe: vier positive Beispiele von
# EINEM Fahrer, mit EINEM Geraet, an EINEM Spot. Null bestaetigte Gegenbeispiele — die drei
# „Koerper"-Aufnahmen sind eine ANNAHME aus denselben Zahlen. Deshalb ist das hier ein HINWEIS,
# der fragt, und keine automatische Zuordnung: er schreibt nichts, er erzeugt Labels. Sobald
# Bestaetigungen von mehreren Fahrern da sind, laesst sich die Regel pruefen statt glauben.
#
# LIEBER EINEN TREFFER ZU WENIG: #9484 ist wirklich am Brett und faellt durch (kein Lauf mit
# sicherem Hub). Ein falscher Hinweis kostet Vertrauen, ein fehlender kostet nichts.
#
# DAS HIER IST EINE UEBERGANGSLOESUNG, und zwar erklaertermassen (Jan, 24.09.2026): „ich gehe
# stark davon aus das wir darauf bald verzichten koennen und das selber mit 99,9% sicherheit
# voreinstellen koennen, dann gibt es nur noch unten den haken um den manuell rauszunehmen fuer
# die 0,01% bei denen das falsch war." Der Hinweis ist also das Mittel, um dorthin zu kommen:
# jede Antwort darauf ist ein bestaetigtes Label. Wer ihn spaeter durch eine Voreinstellung
# ersetzt, sollte vorher nachsehen, wie oft er bestaetigt und wie oft er ignoriert wurde.
#
# NACHGEZOGEN AM 26.09.2026 (Jans OK): das Verhaeltnis ist jetzt der MEDIAN DER VERHAELTNISSE JE
# LAUF, nicht mehr Median(Nicken) / Median(Rollen). Anlass #10195, bestaetigt am Brett und NICHT
# gefragt: vier Laeufe, alle mit sicherem Hub, aber 26/18 · 24/27 · 12/20 · 19/8 — zwei Laeufe mit
# mehr Rollen zogen den Quotienten der Mediane auf 1,13. Je Lauf gerechnet 1,20. Nachgerechnet an
# allen 25 Aufnahmen mit Kreisel: die drei Treffer oben bleiben (2,44 · 1,85 · 1,28), die drei
# „Koerper"-Aufnahmen bleiben draussen (0,93 · 0,96 · 0,85), #9484 und Session A unveraendert nicht;
# unter den unbestaetigten Handy-Aufnahmen anderer kommt KEINE dazu (Session E zeigt gerundet 1,15,
# liegt aber knapp darunter).
#
# NEU GEEICHT AM 27.09.2026 — Nicken/Rollen fliegt raus, die LAGE IM RAUM kommt rein. Anlass: Session F,
# Handy die ganze Zeit fest an einem ZWEITEN Fahrer-Brett, und nicht gefragt — dort rollt das Brett
# staerker als es nickt (0,70), die Annahme „Brett nickt mehr" stammte aus EINEM Fahrer. Jans Hinweis:
# „die bei denen es irgendwie schraeg im raum haengt [sind] mit sehr hoher wahrscheinlichkeit wirklich
# nicht am board befestigt" — und am Mast montiert waere es hochkant, also nicht „flach" pruefen,
# sondern: liegt es an IRGENDEINER Geraeteachse ausgerichtet?
#
# Merkmal: je Lauf die mittlere Schwerkraftrichtung (2-s-Mittel, normiert, gemittelt), davon der
# Winkel zur naechsten Geraeteachse; Median ueber die Laeufe. Nur IN den Laeufen — das Tragen zum
# Wasser zaehlt nicht. Gemessen an allen Handy-Aufnahmen mit Kreisel:
#
# (Werte mit genau dieser Funktion, Laufraender gekuerzt wie in `lage.laufbereiche`)
#     bestaetigt am Brett   #9528 7,7° · #9535 6,0° · #9650 6,4° · #10195 6,6° · Session F 2,5°
#     vermutlich Koerper    Session D 22,8° · Session C 19,9° · Session B 33,8° · Session G 34,6° · Session H 27,6°
#     bisher gefragt, frei  Session I 29,2 · Session J 40,0 · Session K 38,0 · Session L 48,0 · Session M 35,8 ·
#                           Session N 30,7 · Session O 35,9 · Session P 24,4 · Session Q 40,3   (alle SCHRAEG)
#
# Kein fest montiertes Handy ueber 8°, keine andere Aufnahme mit Takt unter 19° (einzige
# darunter: Session R mit 5,4° und 50 % Takt — wird jetzt gefragt, ob es stimmt, zeigt die Antwort). Die bisher Gefragten hatten sauberen Takt, hingen aber schraeg — Armband oder enge
# Tasche; genau die hat die alte Regel faelschlich gefragt. Session A (bestaetigt, Handy zwischen den
# Laeufen gedreht) liegt bei 25° und faellt heraus — dort sass es nicht durchgehend fest.
# Getestet in tests/test_brett_hinweis.py. Mit Jans Auftrag („versuch es mal richtig zu machen").
BRETT_ACHSE_MAX_DEG = 15.0    # Winkel der Schwerkraft zur naechsten Geraeteachse, in den Laeufen
BRETT_HUB_ANTEIL_MIN = 0.5    # Anteil der Laeufe mit `hub_sicher`

_brett_lock = threading.Lock()
_brett_cache: dict[int, tuple[float, dict]] = {}
_BRETT_TTL = 900.0
_BRETT_MAX = 128


def lage_achse_deg(acc: "np.ndarray", t_acc_ms: "np.ndarray", bereiche: list) -> float | None:
    """Wie schraeg haengt das Handy in den Laeufen? Winkel der mittleren Schwerkraft zur naechsten
    Geraeteachse, Median ueber die Laeufe (>= 10 s). Flach am Brett und hochkant am Mast ergeben
    beide wenige Grad; am Koerper 25° und mehr. None = kein auswertbarer Lauf."""
    import math
    import statistics
    import numpy as np
    winkel = []
    t = np.asarray(t_acc_ms, dtype=float)
    x = np.asarray(acc, dtype=float)
    for a, b in bereiche:
        if b - a < 10000:
            continue
        m = (t >= a) & (t <= b)
        X, T = x[m], t[m]
        if len(X) < 50 or T[-1] <= T[0]:
            continue
        fs = len(X) / ((T[-1] - T[0]) / 1000.0)
        w = max(1, int(2 * fs))
        n = len(X) // w
        if n < 2:
            continue
        G = X[:n * w].reshape(n, w, 3).mean(axis=1)
        G /= np.maximum(np.linalg.norm(G, axis=1, keepdims=True), 1e-9)
        mu = G.mean(axis=0)
        norm = float(np.linalg.norm(mu))
        if norm <= 0:
            continue
        winkel.append(math.degrees(math.acos(min(1.0, float(np.max(np.abs(mu / norm)))))))
    return statistics.median(winkel) if winkel else None


# BRETT-AUTOMATIK (15.10.2026, Jans Auftrag): nach der abschliessenden Analyse wird eine Handy-
# Aufnahme selbst auf „am Brett" gestellt, wenn ZWEI unabhaengige Merkmale es sagen — strenger als
# der Hinweis oben, der nur fragt:
#   1. flach oder hochkant: Schwerkraft hoechstens 9° neben einer Geraeteachse (Hinweis: 15°);
#   2. starr: die mittlere Lage weicht von Lauf zu Lauf im Median hoechstens 1,5° ab (>= 3 Laeufe);
#   dazu wie beim Hinweis sicherer Hub in mindestens der Haelfte der Laeufe.
# Gemessen an allen 122 Handy-Aufnahmen mit Laeufen: vom Besitzer markierte Bretter 1,1-7,7° und
# 0,4-1,1° (12 von 14); Hosentasche eines Mitfahrers, Session A (unter dem Anzug, schwierigster Fall) 20,6° und (Fall 2026-10-15-d)
# 2,9°. Die Richtung gegen den GPS-Kurs trennte NICHT (Brett 4-18°, Tasche 8,3°) und ist deshalb
# nicht dabei. Bekannte Grenzen: quer UND geneigt montiert (15-17°) wird nicht erkannt und
# bleibt beim Hinweis; ein Handy fest am Schienbein saehe aus wie am Brett — Pumps stimmen dann,
# Nicken/Rollen messen das Bein (Jan: „das ist ok"). Eine Entscheidung des Besitzers
# (`placement_quelle = "nutzer"`) gewinnt immer.
BRETT_AUTO_ACHSE_MAX_DEG = 9.0
BRETT_AUTO_STREU_MAX_DEG = 1.5
BRETT_AUTO_MIN_LAEUFE = 3


def lage_streuung_deg(acc: "np.ndarray", t_acc_ms: "np.ndarray", bereiche: list) -> tuple[float | None, int]:
    """Wie starr sitzt das Handy? Je Lauf (>= 10 s) die mittlere Schwerkraftrichtung im Geraet,
    dann der Median der Winkel zur gemeinsamen Mitte. Fest am Brett liegt es in jedem Lauf gleich
    (unter ~1°), in der Tasche verrutscht es zwischen den Laeufen. Liefert (Grad, Zahl der Laeufe);
    (None, n) bei weniger als zwei auswertbaren Laeufen."""
    import math
    import statistics
    import numpy as np
    t = np.asarray(t_acc_ms, dtype=float)
    x = np.asarray(acc, dtype=float)
    mitten = []
    for a, b in bereiche:
        if b - a < 10000:
            continue
        m = (t >= a) & (t <= b)
        X, T = x[m], t[m]
        if len(X) < 50 or T[-1] <= T[0]:
            continue
        fs = len(X) / ((T[-1] - T[0]) / 1000.0)
        w = max(1, int(2 * fs))
        n = len(X) // w
        if n < 2:
            continue
        G = X[:n * w].reshape(n, w, 3).mean(axis=1)
        G /= np.maximum(np.linalg.norm(G, axis=1, keepdims=True), 1e-9)
        mu = G.mean(axis=0)
        norm = float(np.linalg.norm(mu))
        if norm > 0:
            mitten.append(mu / norm)
    if len(mitten) < 2:
        return None, len(mitten)
    M = np.array(mitten)
    c = M.mean(axis=0)
    c /= max(float(np.linalg.norm(c)), 1e-9)
    winkel = [math.degrees(math.acos(min(1.0, max(-1.0, float(v))))) for v in M @ c]
    return statistics.median(winkel), len(mitten)


def brett_auto_urteil(m: dict) -> bool:
    """Darf die Analyse diese Aufnahme selbst auf „am Brett" stellen? Rein, getestet."""
    achse, streu, n, hub = m.get("achse_deg"), m.get("streu_deg"), m.get("streu_laeufe") or 0, m.get("hub_anteil")
    return (achse is not None and achse <= BRETT_AUTO_ACHSE_MAX_DEG
            and streu is not None and streu <= BRETT_AUTO_STREU_MAX_DEG
            and n >= BRETT_AUTO_MIN_LAEUFE
            and hub is not None and hub >= BRETT_HUB_ANTEIL_MIN)


def brett_urteil(kennzahlen: list[dict], achse_deg: float | None) -> dict | None:
    """Das Urteil aus Lage-Kennzahlen je Lauf und der Lage im Raum — rein, ohne Daten zu laden
    (getestet in tests/test_brett_hinweis.py). None = es gibt keinen auswertbaren Lauf."""
    import statistics
    ok = [x for x in kennzahlen if x.get("ok")]
    if not ok:
        return None
    anteil = sum(1 for x in ok if x.get("hub_sicher")) / len(ok)
    paare = [(x["pitch_amplitude_deg"], x["roll_amplitude_deg"]) for x in ok
             if x.get("pitch_amplitude_deg") and x.get("roll_amplitude_deg")]
    # Nicken/Rollen nur noch zur Auskunft — es haengt am Fahrstil, nicht an der Montage.
    v = statistics.median(n / r for n, r in paare) if paare else None
    verdacht = (achse_deg is not None and achse_deg <= BRETT_ACHSE_MAX_DEG
                and anteil >= BRETT_HUB_ANTEIL_MIN)
    return {"verdacht": bool(verdacht), "laeufe": len(ok),
            "nick_roll": round(v, 2) if v is not None else None,
            "hub_anteil": round(anteil, 2),
            "achse_deg": round(achse_deg, 1) if achse_deg is not None else None}


def brett_merkmale(s: models.Session) -> dict:
    """Die Brett-Merkmale einer Aufnahme, frisch gerechnet (ohne Cache). Rein lesend.

    Liefert das Urteil von `brett_urteil` plus `streu_deg`/`streu_laeufe` aus
    `lage_streuung_deg` — die braucht die Brett-Automatik (`brett_auto_urteil`)."""
    aus = {"verdacht": False, "laeufe": 0, "nick_roll": None, "hub_anteil": None}
    try:
        uuid = s.session_uuid
        acc = storage.load_accel(uuid)
        if len(acc) >= 4:
            t_acc = lage.zeitachse(storage.load_accel_t0(uuid), storage.chunk_laengen(uuid, "accel"))
            gyr = storage.load_gyro(uuid)
            t_gyr = lage.zeitachse(storage.load_gyro_t0(uuid), storage.chunk_laengen(uuid, "gyro"))
            if len(t_acc) == len(acc) and len(t_gyr) == len(gyr) and len(gyr) >= 4:
                try:
                    segmente = json.loads(s.result.segments_json) if s.result and s.result.segments_json else []
                except (ValueError, AttributeError):
                    segmente = []
                off = int(s.trim_start_ms or 0)
                bereiche = lage.laufbereiche(segmente, off)
                if bereiche:
                    starts = [float(g.get("t_start_session_ms", float(g["t_start_ms"]) + off))
                              for g in segmente if g.get("t_start_ms") is not None]
                    k = lage.kennzahlen_je_lauf(acc, t_acc, gyr, t_gyr, bereiche, starts,
                                                gps=storage.load_gps(uuid), rot_vorgabe=None)
                    aus = brett_urteil(k, lage_achse_deg(acc, t_acc, bereiche)) or aus
                    streu, n = lage_streuung_deg(acc, t_acc, bereiche)
                    aus = {**aus, "streu_deg": round(streu, 1) if streu is not None else None,
                           "streu_laeufe": n}
    except Exception:   # noqa: BLE001 - ein Hinweis darf nie eine Seite kaputtmachen
        aus = {"verdacht": False, "laeufe": 0, "nick_roll": None, "hub_anteil": None}
    return aus


def _brett_verdacht(s: models.Session) -> dict:
    """Sieht diese Aufnahme nach „Handy am Brett" aus? Rein lesend, nichts gespeichert."""
    import time as _time

    jetzt = _time.monotonic()
    with _brett_lock:
        treffer = _brett_cache.get(s.id)
        if treffer and jetzt - treffer[0] < _BRETT_TTL:
            return treffer[1]

    aus = brett_merkmale(s)

    with _brett_lock:
        if len(_brett_cache) >= _BRETT_MAX:
            _brett_cache.clear()
        _brett_cache[s.id] = (jetzt, aus)
    return aus


@router.get("/{session_id}/board-hint")
def board_hint(session_id: int,
               user: models.User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    """Sieht die Aufnahme nach „Handy am Brett" aus? Nur fuer den BESITZER — nur er kann es
    beantworten, und nur bei ihm steht der Schalter.

    Liefert `verdacht: false`, sobald die Aufnahme schon als Brett markiert ist: dann ist nichts
    mehr zu fragen.
    """
    s = _readable(db, session_id, user)
    if s.user_id != user.id or s.placement == "board":
        return {"verdacht": False}
    return _brett_verdacht(s)


@public_router.get("/session/{token}/attitude")
def public_board_lage(
    token: str,
    p: dict = Depends(_lage_parameter),
    db: Session = Depends(get_db),
) -> dict:
    """Dieselbe Lage-Antwort ueber den TEILEN-TOKEN, ohne Login.

    WARUM (Jan, 22.09.2026: „die lage-daten sind wohl nicht beim teilen enthalten, das haette
    ich gerne noch"): die oeffentliche Ansicht bekommt `placement` mitgeliefert und zeigt die
    Lage-Ansicht deshalb an — aber ihr Datenabruf lief gegen den angemeldeten Endpunkt und kam
    mit 401 zurueck. Die Ansicht blieb leer, ohne dass es jemandem gesagt wurde.

    Der Token ist derselbe Schluessel wie fuer die Session selbst: wer ihn hat, sieht die
    Aufnahme ohnehin vollstaendig. Etwas Zusaetzliches gibt dieser Endpunkt nicht preis — und
    er nennt die Session-ID nur in dem Feld, das die Antwort ohnehin fuehrt.
    """
    s = (db.query(models.Session)
         .filter(models.Session.share_token == token, models.Session.deleted.isnot(True))
         .first())
    if s is None or teilen.aufraeumen(db, s) or s.flagged or (s.user is not None and s.user.blocked):   # R2-G6
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein geteilter Link (oder widerrufen)")
    return _lage_antwort(db, s, **p)

