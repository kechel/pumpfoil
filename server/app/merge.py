"""Sessions zusammenfuehren (Weg A): Rohdaten (GPS+Accel) chronologisch aneinander-
haengen und neu analysieren -> EINE Session mit aggregierten Stats/Laeufen. Zwischen
den Teilen eine kuenstliche Luecke (> GAP_SPLIT_S) -> Laeufe bleiben getrennt. Quellen
werden archiviert (deleted=True, merged_into=Ziel-id), also nicht hart geloescht.
"""
from __future__ import annotations

import math
import uuid as _uuid

import numpy as np
from sqlalchemy.orm import Session as DbSession

from . import models, perf_frist, storage
from .analysis import run_analysis
from .setup_snapshot import uebernehmen


def sync_video_mirror(db: DbSession, s: models.Session) -> None:
    """Legacy-Spiegel pflegen: Session.youtube_url = erstes (ältestes, nicht geblocktes)
    YOUTUBE-SessionVideo. Nur YouTube, weil dieses Feld von ALLEN (auch alten) Clients
    gelesen wird (SessionOut/Community-Briefs/Listen-Vorschau) — Instagram/TikTok gehören
    nur in die session_videos-Tabelle (dort gated). Kein YT-Video -> null."""
    from .videos import is_youtube
    first_yt = next(
        (v for v in db.query(models.SessionVideo)
         .filter_by(session_id=s.id, blocked=False)
         .order_by(models.SessionVideo.id).all() if is_youtube(v.youtube_url)),
        None,
    )
    s.youtube_url = first_yt.youtube_url if first_yt else None
    s.youtube_added_at = first_yt.created_at if first_yt else None

# FRUEHER: GAP_MS = 20_000 — eine kuenstliche Luecke zwischen den Teilen, damit die Analyse dort
# einen Dropout sieht und Laeufe trennt. Ersatzlos gestrichen (31.08.2026): die Teile stehen jetzt
# an ihrer echten Stelle auf der Wanduhr, also ist die Luecke die WIRKLICHE Pause zwischen den
# Aufnahmen — meist deutlich groesser als 20 s. Ist sie ausnahmsweise kuerzer, waren die Aufnahmen
# tatsaechlich fast nahtlos, und dann ist ein durchgehender Lauf die richtige Antwort und keine
# erzwungene Trennung. Details am `off_ms` weiter unten.
AUTO_MAX_GAP_S = 3600    # Auto-Merge: max. Abstand Ende->Start zweier Teile (1 h)
MAX_GROUP_DIST_KM = 25.0  # Teile muessen am selben Ort sein (sonst kein sinnvoller Merge)


def _latlon(s):
    """Startort einer Session (Spot-Koordinaten des Geocoders). None = unbekannt."""
    if s.place_lat is not None and s.place_lon is not None:
        return (s.place_lat, s.place_lon)
    return None


def _dist_km(a, b) -> float:
    """Haversine (km). Unbekannte Koordinaten -> 0 (nicht blockieren)."""
    if not a or not b:
        return 0.0
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def _same_spot(a, b) -> bool:
    """Gleicher Spot? Verschiedene benannte Spots -> nie. Sonst per Koordinaten-
    Naehe (Haversine <= MAX_GROUP_DIST_KM; unbekannte Koordinaten -> erlaubt)."""
    na, nb = (a.place_name or "").strip().lower(), (b.place_name or "").strip().lower()
    if na and nb and na != nb:
        return False
    return _dist_km(_latlon(a), _latlon(b)) <= MAX_GROUP_DIST_KM


def _eligible(s) -> bool:
    """Mergebar ist eine Session nur, wenn sie nicht geloescht/bereits zusammengefuehrt,
    eine On-Foil-Erkennung hat (num_runs>0). Seit 17.11.2026 jede Sportart (s. can_merge)."""
    if s.deleted or s.merged_into is not None:
        return False
    r = s.result
    return bool(r and (r.num_runs or 0) > 0)


def can_merge(sessions: list[models.Session]) -> tuple[bool, str]:
    # Gruende ENGLISCH (17.11.2026): sie gehen roh an die Oberflaeche (Web-Banner, Apps), die meisten Nutzer lesen
    # Englisch — vorher bekam ein englischer Nutzer „aussortierte Session (kein Pumpfoilen)".
    if len(sessions) < 2:
        return False, "Select at least 2 sessions"
    if len({s.user_id for s in sessions}) > 1:
        return False, "Sessions of different users"
    for s in sessions:
        if s.deleted or s.merged_into is not None:
            return False, "A session is deleted or already merged"
        if getattr(s, "data_quality", None) == "betreiber":   # eigene Messung des Betreibers (REST): keine Rohdaten
            return False, "Operator measurement without raw data"
        r = s.result
        if not (r and (r.num_runs or 0) > 0):
            return False, "A session has no detected runs"
    # Jede Sportart (Jan, 17.11.2026: „kann ruhig bei allen sportarten erlaubt sein"). Die Sperre `is_pumpfoil` stammte
    # vom 05.07.2026, als es noch keine Sportarten gab und „nicht Pumpfoil" aussortiert hiess — seitdem traf sie jede
    # Wingfoil-/Wave-Session. Verlangt wird nur DIESELBE Sportart (die zusammengefuehrte bekommt sie, s. _sportart).
    if len({(s.sport_class or "pumpfoil") for s in sessions}) > 1:
        return False, "Sessions of different sports"
    # Nur Sessions DERSELBEN Uhr zusammenführen (gleiche device_id). Verhindert das Verschmelzen
    # paralleler Aufnahmen verschiedener Uhren (z. B. Dual-Watch-Experiment) — auch wenn die Raten
    # zufällig gleich wären. None (z. B. importierte Sessions) gilt als eigene Gruppe.
    if len({s.device_id for s in sessions}) > 1:
        return False, "Sessions from different watches/devices"
    if len({s.accel_hz for s in sessions}) > 1 or len({s.accel_scale for s in sessions}) > 1 \
            or len({s.gps_hz for s in sessions}) > 1:
        return False, "Different device sample rates"
    # Nur Sessions mit DEMSELBEN Foil zusammenführen (foil_id). None==None gilt als gleich;
    # verschiedene (oder gesetzt vs. unbekannt) -> kein Merge, da andere Ausrüstung.
    if len({s.foil_id for s in sessions}) > 1:
        return False, "Different foils"
    if any(not _same_spot(a, b) for a in sessions for b in sessions):
        return False, "Sessions at different spots"
    # Nur Sessions DESSELBEN Tages zusammenführen (wie Web/mergeableIds) — verhindert das
    # versehentliche Verschmelzen unabhängiger Sessions verschiedener Tage.
    days = {s.started_at.astimezone().date() for s in sessions if s.started_at is not None}
    if len(days) > 1:
        return False, "Sessions on different days"
    # Keine ZEITLICH ÜBERLAPPENDEN Sessions — die können keine aufeinanderfolgenden Teile
    # sein, sondern sind parallele Aufnahmen (mehrere Geräte gleichzeitig, Dual-Watch-Experiment).
    # Backstop zusätzlich zum device_id-Check (greift auch bei unbekanntem Gerät, None==None).
    ordered = sorted((s for s in sessions if s.started_at is not None), key=lambda s: s.started_at)
    for a, b in zip(ordered, ordered[1:]):
        if b.started_at < _end(a):
            return False, "Sessions overlap in time (parallel recordings)"
    return True, ""


def _trimmed(session) -> tuple[list, np.ndarray]:
    """GPS+Accel einer Session auf ihren Trim zugeschnitten, GPS auf 0 rebased.

    Der Accel wird über die ECHTE Zeitachse zugeschnitten (timebase.py: t0_ms je Chunk >
    gemessene Rate > getaggte), nicht über `index = t · accel_hz` mit der getaggten Rate.
    Warum: liefert die Uhr das Doppelte der angekündigten Rate (Wear/Apple, s.
    docs/DATA-PIPELINE.md §3), schnitt der alte Weg an der falschen Stelle — und beim
    Zusammenführen kam der Fehler ein zweites Mal dazu (§9.5).

    Zurückgegeben wird zusätzlich die Achse, damit der Aufrufer die Samples zeitrichtig
    einsortieren kann.
    """
    gps, accel, _t = _trimmed_mit_achse(session)
    return gps, accel


def _trimmed_mit_achse(session) -> tuple[list, np.ndarray, np.ndarray]:
    """Wie `_trimmed`, liefert zusätzlich die Session-ms je Accel-Sample (auf den Trim rebased)."""
    from .analysis.timebase import _accel_chunk_counts, build_timebase

    # roh: die Punkte werden fuer die zusammengefuehrte Session wieder geschrieben — dort gehoert
    # das Tempo hin, wie die Uhr es gemeldet hat, nicht das aufgefuellte.
    gps = storage.load_gps(session.session_uuid, roh=True)
    accel = storage.load_accel(session.session_uuid)
    lo = session.trim_start_ms if session.trim_start_ms is not None else 0
    hi = session.trim_end_ms if session.trim_end_ms is not None else (gps[-1][0] if gps else 0)
    gps_out = [[p[0] - lo] + list(p[1:]) for p in gps if lo <= p[0] <= hi]
    if accel is None or not accel.shape[0]:
        return gps_out, (accel if accel is not None else np.zeros((0, 3), dtype="<i2")), np.empty(0)
    tb = build_timebase(
        gps, accel, session.accel_scale, session.accel_hz,
        chunk_counts=_accel_chunk_counts(session.session_uuid),
        t0_by_index=storage.load_accel_t0(session.session_uuid),
        trim_start_ms=lo, trim_end_ms=hi, excluded_ranges=None,
        accel_luecken=storage.accel_luecken(session.session_uuid),
        t1_by_index=storage.load_accel_t1(session.session_uuid),
    )
    return gps_out, tb.accel, (tb.t_accel_ms - float(lo) if tb.t_accel_ms.size else np.empty(0))


CHUNK_SAMPLES = 500      # Chunk-Groesse beim Schreiben der zusammengefuehrten Accel-Spur


def _hat_pausen(t_ms: np.ndarray) -> bool:
    """Hat die Accel-Achse eines Teils Luecken (gleiche Schwelle wie `_save_accel_mit_ankern`)? Eine Achse ohne
    Pausen/Luecken ist lueckenlos (jeder Chunk reicht bis zum naechsten), Spruenge gibt es nur bei Luecken."""
    if t_ms is None or t_ms.size < 3:
        return False
    dt = np.diff(t_ms)
    return bool((dt > max(5 * float(np.median(dt)), 1000.0)).any())


def _save_accel_mit_ankern(new_uuid: str, teile: list[tuple[np.ndarray, np.ndarray]],
                           luecken: bool = False) -> int:
    """Schreibt die Accel-Teile als Chunks MIT `t0_ms`-Sidecar in die neue Session.

    Bis 2026-08-10 wurde daraus EIN Block, dessen Teile an `off_ms/1000 · getaggte_Rate` gelegt
    wurden. Liefert die Uhr das Doppelte der angekündigten Rate, sind diese Offsets um Faktor 2
    falsch — die Teile überschrieben sich gegenseitig. Und ohne `t0`-Sidecar konnte die Analyse für
    eine zusammengeführte Session nie mehr eine exakte Zeitachse bauen (docs/DATA-PIPELINE.md §9.5).

    Jetzt behält jeder Chunk seine WAHRE Startzeit in der neuen Zeitachse. Damit rekonstruiert
    `timebase.py` die Achse einer zusammengeführten Session genauso exakt wie die einer direkt
    aufgezeichneten — die Rate muss nirgends geraten werden.

    `luecken=True` (eine Quelle hat mit Speicher-Sparen aufgenommen): an jeder Luecke im Teil beginnt
    ein neuer Chunk, sonst wuerde die Zeitachse einen Chunk ueber die Luecke dehnen
    (timebase.LUECKE_MS, dazu t1 je Chunk); die neue Session traegt dann ebenfalls `accel_luecken`.
    """
    index = 0
    for arr, t_ms in teile:
        n = int(arr.shape[0])
        grenzen = [0, n]
        if luecken and n > 1:
            dt = np.diff(t_ms)
            schritt = float(np.median(dt)) if dt.size else 0.0
            grenzen = [0] + [int(i) + 1 for i in np.where(dt > max(5 * schritt, 1000.0))[0]] + [n]
        starts = []
        for a, b in zip(grenzen[:-1], grenzen[1:]):
            starts += [(s, min(s + CHUNK_SAMPLES, b)) for s in range(a, b, CHUNK_SAMPLES)]
        for start, stop in starts:
            storage.save_accel_raw(
                new_uuid, index,
                np.ascontiguousarray(arr[start:stop], dtype="<i2").tobytes(),
                t0_ms=int(round(float(t_ms[start]))),
                # Ende des Chunks = Zeit seines letzten Samples, damit die Luecke danach erkannt wird
                t1_ms=int(round(float(t_ms[stop - 1]))) if luecken else None,
            )
            index += 1
    return index


def _schon_zusammengefuehrt(db: DbSession, sessions: list[models.Session]) -> models.Session | None:
    """Sperrt die Quellzeilen und prueft DANACH, ob sie inzwischen schon zusammengefuehrt sind.

    Ein Merge dauert so lange wie die Reanalyse (bei einer 3-h-Session ~100 s). Kommt in dieser
    Zeit dieselbe Anfrage noch einmal (zweiter Tab, Neuladen, Ungeduld), sah der zweite Aufruf die
    Quellen bisher als "nicht zusammengefuehrt" — die erste Transaktion war ja noch offen — und
    baute eine ZWEITE vollstaendige Kopie. Belegt am 11.08. bei einem Nutzer: drei Anfragen
    innerhalb von 81 s (20:08:18 / 20:08:44 / 20:09:39, erste Transaktion committete 20:09:57)
    -> drei identische 20-MB-Sessions, zwei davon ohne Quellen und damit doppelt in Statistik
    und Rekorden.

    Mit `FOR UPDATE` wartet der zweite Aufruf auf den ersten und liefert dessen Ergebnis. Kein
    Zeitfenster mehr, in dem beide "noch nicht gemergt" sehen. Schlaegt der erste Merge fehl
    (Rollback), sind die Quellen unberuehrt und der zweite laeuft normal durch.
    """
    ids = [s.id for s in sessions]
    (db.query(models.Session).filter(models.Session.id.in_(ids))
       .with_for_update().populate_existing().all())
    ziele = {s.merged_into for s in sessions if s.deleted and s.merged_into}
    if not ziele:
        return None
    if len(ziele) == 1:
        ziel = db.get(models.Session, ziele.pop())
        if ziel is not None and not ziel.deleted:
            return ziel
    raise ValueError("Diese Sessions wurden gerade schon zusammengefuehrt")


def merge_sessions(db: DbSession, sessions: list[models.Session]) -> models.Session:
    ok, why = can_merge(sessions)
    if not ok:
        raise ValueError(why)
    schon = _schon_zusammengefuehrt(db, sessions)
    if schon is not None:
        return schon
    from datetime import timedelta
    sessions = sorted(sessions, key=lambda s: s.started_at)
    first, last = sessions[0], sessions[-1]
    hz = first.accel_hz

    # Frühestes Anfangs- + spätestes Enddatum über ALLE Quellen (Wall-Clock, nicht die
    # kombinierte lückenbehaftete GPS-Spur). Ende je Quelle mit GPS-Fallback.
    def _src_end(src):
        if src.ended_at is not None:
            return src.ended_at
        if src.started_at is not None:
            lm = storage.gps_last_ms(src.session_uuid)
            if lm:
                return src.started_at + timedelta(milliseconds=lm)
        return None
    starts = [x.started_at for x in sessions if x.started_at is not None]
    ends = [e for e in (_src_end(x) for x in sessions) if e is not None]
    first_start = min(starts) if starts else first.started_at
    last_end = max(ends) if ends else None

    combined_gps: list = []
    # Accel-Teile MIT ihrer echten Zeitachse einsammeln (Session-ms in der neuen Achse).
    accel_parts: list[tuple[np.ndarray, np.ndarray]] = []
    for s in sessions:
        g, a, t = _trimmed_mit_achse(s)
        if not g:
            continue
        # Jeder Teil kommt an seine ECHTE Stelle auf der Wanduhr, gerechnet ab `first_start`
        # (= `started_at` der neuen Session). `_trimmed_mit_achse` hat den Teil vorher auf 0
        # rebased, also muss sein Trim-Kopf wieder drauf.
        #
        # VORHER wurde stattdessen aufaddiert: `off_ms += Länge(voriger Teil) + GAP_MS`. Damit
        # fielen zwei Dinge aus der Achse — der weggetrimmte Kopf JEDES Teils und die echte Pause
        # zwischen den Aufnahmen (ersetzt durch feste 20 s). Die neue Session bekommt aber
        # `started_at` des ersten Teils, also war `started_at + Session-ms` NICHT die Uhrzeit,
        # und der Fehler war je Teil verschieden (wuchs also im Lauf der Session).
        # Gemessen am Bestand (31.08.2026, `scripts/merge-timeaxis-check.py`): 46 von 48
        # zusammengefuehrten Sessions daneben, Median 21,9 min, groesster Fall 8,8 Stunden.
        # Aufgefallen ist es beim synchronen Abspielen: zwei Fahrer, die nachweislich zusammen
        # gefahren sind, lagen 16 min auseinander — mit dieser Rechnung eine Sekunde.
        #
        # Sicher aufsteigend, weil `_mergebar` ueberlappende Teile ablehnt
        # (`if b.started_at < _end(a)`), die Luecken zwischen den Teilen also echt und positiv sind.
        off_ms = int((s.started_at - first_start).total_seconds() * 1000) + int(s.trim_start_ms or 0)
        for row in g:
            combined_gps.append([row[0] + off_ms] + list(row[1:]))
        if a is not None and a.shape[0] and t.size == a.shape[0]:
            accel_parts.append((a, t + float(off_ms)))

    new_uuid = "merge-" + _uuid.uuid4().hex
    storage.ensure_session_dir(new_uuid)
    storage.save_gps_chunk(new_uuid, 0, combined_gps)
    # Auch Sensor-Pausen ohne Ankuendigung (analysis/timebase.py PAUSE_*, 06.12.2026) sind Luecken in der Achse eines
    # Teils: dann ebenfalls an der Luecke neue Chunks beginnen und t1 schreiben — sonst dehnte die neue Session einen
    # 500er-Chunk wieder ueber die Pause.
    luecken = (any(storage.accel_luecken(s.session_uuid) for s in sessions)
               or any(_hat_pausen(t) for _, t in accel_parts))
    _save_accel_mit_ankern(new_uuid, accel_parts, luecken)
    if luecken:
        storage.markiere_accel_luecken(new_uuid)

    ns = models.Session(
        session_uuid=new_uuid, user_id=first.user_id, device_id=first.device_id,
        sport=first.sport, started_at=first_start, ended_at=last_end,
        gps_hz=first.gps_hz, accel_hz=hz, accel_scale=first.accel_scale, status="analyzed",
        place_name=first.place_name, place_water=first.place_water,
        place_lat=first.place_lat, place_lon=first.place_lon,
        foil_id=first.foil_id, is_pumpfoil=first.is_pumpfoil,
        **_einstufung(sessions),
        # Setup der Teile uebernehmen (je Feld der erste Teil, der es hat), nicht den heutigen
        # Profil-Standard.
        **uebernehmen(sessions),
        mod_ok=any(x.mod_ok for x in sessions),
        # Strengste Einstellung der Teile gilt (Security-Review 22.12.2026): vorher stand die neue Session auf „wie im Profil" und
        # zeigte einen einzeln verborgenen Ort allen; eine gemeldete Session wurde durch Zusammenfuehren wieder sichtbar.
        ort_sichtbarkeit=("hide" if any(x.ort_sichtbarkeit == "hide" for x in sessions)
                          else "show" if all(x.ort_sichtbarkeit == "show" for x in sessions) else None),
        flagged=any(x.flagged for x in sessions),
        # youtube_url (Legacy-Spiegel) setzt sync_video_mirror nach dem Übernehmen der Video-Rows.
    )
    perf_frist.nach_zusammenfuehren(ns, sessions)
    db.add(ns)
    db.flush()
    # Fotos + Videos uebernehmen (mit Herkunft fuers Auflösen); Quellen archivieren.
    for s in sessions:
        db.query(models.SessionPhoto).filter_by(session_id=s.id).update(
            {models.SessionPhoto.session_id: ns.id,
             models.SessionPhoto.merged_from_session_id: s.id})
        db.query(models.SessionVideo).filter_by(session_id=s.id).update(
            {models.SessionVideo.session_id: ns.id,
             models.SessionVideo.merged_from_session_id: s.id})
        s.deleted = True
        s.merged_into = ns.id
        s.share_token = None   # s. delete_session in api/sessions.py
    db.flush()
    sync_video_mirror(db, ns)
    run_analysis(db, ns)
    # Die zusammengefuehrte Session ist neu — ohne Zuordnung haengt sie ohne Spot in der Karte
    # (s. reanalysis.py).
    from .api.sessions import _spot_nachziehen
    _spot_nachziehen(db, ns)
    db.commit()
    return ns


def _end(session) -> "datetime":
    """Effektives Ende = Start + letzter GPS-Zeitstempel (ended_at ist bei Importen leer).
    Kaputtes ended_at (vor Start oder weit hinter dem GPS-Ende) wird ignoriert."""
    from datetime import timedelta
    gps = storage.load_gps(session.session_uuid)
    gps_end = session.started_at + timedelta(milliseconds=(gps[-1][0] if gps else 0))
    if session.ended_at:
        if session.ended_at < session.started_at:
            return gps_end
        if gps and session.ended_at > gps_end + timedelta(hours=1):
            return gps_end
        return session.ended_at
    return gps_end


def ist_zusammengefuehrt(s) -> bool:
    """Eine von `merge_sessions` gebaute Kopie? NUR die darf das Aufloesen loeschen. `merged_into` zeigt auch auf ganz normale
    Aufnahmen: die zweite Aufnahme derselben Fahrt (z. B. aus Garmin Connect) haengt an der eigenen (22.12.2026: 316 solche —
    „Aufloesen" haette dort die echte Aufnahme samt Rohdaten geloescht)."""
    return (getattr(s, "session_uuid", None) or "").startswith("merge-")


def unmerge_session(db: DbSession, merged: models.Session) -> list[models.Session]:
    """Zusammenfuehrung aufloesen: Quell-Sessions wiederherstellen (deleted=False,
    merged_into=None), Fotos an ihre Ursprungs-Session zurueck, gemergte Session +
    Analyse + Rohdaten entfernen. -> wiederhergestellte Quellen."""
    import shutil
    if not ist_zusammengefuehrt(merged):
        raise ValueError("keine Zusammenfuehrung")
    sources = (db.query(models.Session)
               .filter(models.Session.merged_into == merged.id).all())
    if not sources:
        raise ValueError("keine Zusammenfuehrung")
    if any(s.user_id != merged.user_id for s in sources):      # nach „Session uebertragen": die Teile gehoeren noch dem Absender
        raise ValueError("Teile gehoeren einem anderen Konto")
    if merged.ort_sichtbarkeit == "hide" or merged.flagged:    # an der vereinten Session nachtraeglich gesetzt -> gilt weiter
        for s in sources:
            s.ort_sichtbarkeit = "hide" if merged.ort_sichtbarkeit == "hide" else s.ort_sichtbarkeit
            s.flagged = bool(s.flagged or merged.flagged)
    for s in sources:
        s.deleted = False
        s.merged_into = None
    for p in db.query(models.SessionPhoto).filter_by(session_id=merged.id).all():
        p.session_id = p.merged_from_session_id or sources[0].id
        p.merged_from_session_id = None
    for v in db.query(models.SessionVideo).filter_by(session_id=merged.id).all():
        v.session_id = v.merged_from_session_id or sources[0].id
        v.merged_from_session_id = None
    db.flush()
    for s in sources:
        sync_video_mirror(db, s)
    # Kommentare unter der zusammengefuehrten Session ziehen zum ersten Teil um, statt mit ihr zu verschwinden.
    from . import kommentare
    erste = min(sources, key=lambda s: (s.started_at, s.id))
    db.query(models.ChatMessage).filter_by(scope=kommentare.scope(merged.id)).update(
        {models.ChatMessage.scope: kommentare.scope(erste.id)}, synchronize_session=False)
    db.query(models.AnalysisResult).filter_by(session_id=merged.id).delete()
    db.query(models.Label).filter_by(session_id=merged.id).delete()
    db.query(models.SessionLike).filter_by(session_id=merged.id).delete()
    db.query(models.SessionVote).filter_by(session_id=merged.id).delete()
    # Erst die Datenbank, dann die Dateien (wie loeschung.py): scheitert der Commit, darf der Ordner nicht schon weg sein.
    # Befund 18.11.2026: vor dem 19.09. verloren so 4 Konten ALLE Rohdaten (gescheiterte Kontoloeschung, Rollback).
    try:
        d = storage.session_dir(merged.session_uuid)
    except ValueError:
        d = None
    # Alle uebrigen Verweise (22.12.2026): Rekorde, Bloecke, Kunstbilder, Team-Logbuch … Bis dahin scheiterte das Aufloesen an
    # jeder zusammengefuehrten Session, die einmal ein Rekord war oder an der Bloecke hingen (IntegrityError).
    from .loeschung import session_verweise_weg
    session_verweise_weg(db, merged.id)
    db.expire(merged)
    db.delete(merged)
    db.commit()
    if d is not None and d.exists():
        shutil.rmtree(d, ignore_errors=True)
    return sources


# Import-Quellen, die EIN verknuepftes Konto liefert (Jan, 09.10.2026). Importierte Sessions haben keine
# `device_id`, deshalb bekamen sie nie einen Vorschlag — auch wenn die Uhr eine Session in Teile
# zerlegt hat (Fall Chasingbirds: Suunto lieferte eine Pumpfoil-Session als 7 Aufnahmen). Bei diesen
# Quellen stammt alles aus dem Konto EINER Person; zwei Uhren gleichzeitig faengt die Luecken-Regel
# (keine Ueberlappung) ab. Hochgeladene Dateien (`fit-`, `imp-`) bleiben draussen: dort kann jede
# Datei von einer anderen Uhr kommen.
IMPORT_QUELLEN = ("suunto", "polar", "coros")


def _import_quelle(session) -> str | None:
    p = (getattr(session, "session_uuid", None) or "").split("-", 1)[0]
    return p if p in IMPORT_QUELLEN else None


def _gleiche_quelle(a, b) -> bool:
    """Dasselbe Messgeraet (device_id gesetzt und gleich) ODER beide aus demselben Import-Konto."""
    if a.device_id is not None:
        return a.device_id == b.device_id
    if b.device_id is not None:
        return False
    q = _import_quelle(a)
    return q is not None and q == _import_quelle(b)


# Wer die Sportart festgelegt hat, von schwach nach stark (s. Session.sport_source).
_QUELLE_RANG = {"default": 0, "auto": 1, "owner": 2, "admin": 3}


def _einstufung(sessions: list[models.Session]) -> dict:
    """Sportart-Einstufung fuer die zusammengefuehrte Session.

    BIS 09.10.2026 GING SIE VERLOREN: die neue Session bekam die Vorgaben (`pumpfoil`/`default`) und
    die Datei-Sportart des ersten Teils. Bei einer im Rad- oder Lauf-Modus aufgezeichneten Session,
    die ein Mensch auf Pumpfoil gestellt hatte, fiel damit `_mensch_sagt_pumpfoil` weg — die Neuanalyse
    lief ohne GPS-Erkennung und fand 0 Laeufe. Uebernommen wird die Einstufung der Quelle mit dem
    staerksten Urteil (Admin vor Besitzer vor Automatik); die Admin-Sperre gegen Meldungen gilt,
    sobald sie an EINEM Teil hing.
    """
    staerkste = max(sessions, key=lambda x: _QUELLE_RANG.get(getattr(x, "sport_source", None) or "default", 0))
    out = {
        "sport_class": staerkste.sport_class or "pumpfoil",
        "sport_source": getattr(staerkste, "sport_source", None) or "default",
        "data_quality": staerkste.data_quality or "ok",
    }
    # Duplikat + Nicht-Duplikat zusammengefuehrt = die echte Fahrt, kombiniert (Jan 16.11. „das bessere/kombinierte
    # zaehlt"; 22.11.: „das duplicate muss halt aufpassen beim mergen von duplicates mit nicht duplicates"). Duplikat
    # bleibt nur, wenn ALLE Teile Duplikate waren — sonst fiele die Fahrt ganz aus der Statistik.
    echte = [x for x in sessions if (x.data_quality or "ok") != "duplicate"]
    if out["data_quality"] == "duplicate" and echte:
        st = max(echte, key=lambda x: _QUELLE_RANG.get(getattr(x, "sport_source", None) or "default", 0))
        out["data_quality"] = st.data_quality or "ok"
    if any(getattr(x, "pumpfoil_override", None) for x in sessions):
        out["pumpfoil_override"] = True
    return out


def merge_suggestions(db: DbSession, user_id: int) -> list[list[models.Session]]:
    """Gruppen eigener Sessions, die zusammengehoeren koennten: aufeinanderfolgend,
    Luecke Ende<->Start <= 1 h, gleiche Accel-Rate. Nur Vorschlaege (kein Auto-Merge).
    Neueste Gruppe zuerst."""
    from sqlalchemy.orm import joinedload
    ss = (db.query(models.Session)
          .options(joinedload(models.Session.result))
          .filter(models.Session.user_id == user_id,
                  models.Session.deleted.is_(False),
                  models.Session.merged_into.is_(None))
          .order_by(models.Session.started_at).all())
    ss = [s for s in ss if _eligible(s)]   # nur On-Foil-erkannte, nicht aussortiert/geloescht
    groups: list[list[models.Session]] = []
    chain: list[models.Session] = []
    for s in ss:
        if not chain:
            chain = [s]; continue
        prev = chain[-1]
        gap = (s.started_at - _end(prev)).total_seconds()
        # Zusammenführen NUR wenn:
        #  - selbes MESSGERÄT (device_id gesetzt UND gleich) — nie Daten verschiedener Uhren/Handys
        #    mischen; None==None gilt NICHT als "gleich" (unbekanntes Gerät -> kein Vorschlag),
        #    AUSSER beide kommen aus demselben verknuepften Konto (`_gleiche_quelle`, 09.10.2026).
        #  - zeitlich AUFEINANDERFOLGEND, keine Überlappung: 0 <= Lücke <= AUTO_MAX_GAP_S.
        #    Überlappung (gap < 0) = parallele Aufzeichnung (z. B. mehrere Geräte gleichzeitig)
        #    -> klar keine Fortsetzung.
        same_device = _gleiche_quelle(s, prev)
        if same_device and 0 <= gap <= AUTO_MAX_GAP_S \
                and s.accel_hz == prev.accel_hz and s.foil_id == prev.foil_id \
                and (s.sport_class or "pumpfoil") == (prev.sport_class or "pumpfoil") \
                and _same_spot(s, prev):
            chain.append(s)
        else:
            if len(chain) >= 2:
                groups.append(chain)
            chain = [s]
    if len(chain) >= 2:
        groups.append(chain)
    groups.reverse()
    return groups
