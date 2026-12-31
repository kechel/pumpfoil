"""Roh-Upload von der Uhr: Session anmelden, Chunks hochladen, abschließen.

Idempotent & resumebar: gleiche (session, kind, index) überschreibt; received_chunks
erlaubt der Uhr, nach Abbruch nur Fehlendes nachzuschicken.
"""
from __future__ import annotations

import time

import json as _json_mod
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .. import models, storage
from ..analysis import abschliessend_auswerten, maybe_auto_trim, run_analysis
from ..clockmap import gesamt_pause_ms
from ..db import get_db
from ..naming import ist_gattung, modell_aus_session
from ..schemas import (
    ChunkIn,
    ChunkOut,
    ChunksIn,
    ChunksOut,
    SessionCompleteIn,
    SessionStartIn,
    SessionStartOut,
)
from ..setup_snapshot import standard_setup
from ..equipment_sport import beim_anlegen as _equipment
from .deps import current_device

router = APIRouter(prefix="/api/ingest", tags=["ingest"])

log = logging.getLogger(__name__)


def _get_owned_session(db, device, session_uuid) -> models.Session:
    s = db.query(models.Session).filter_by(session_uuid=session_uuid).first()
    if s is None or s.user_id != device.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return s


def _altlasten_abschliessen(db: Session, device: models.DeviceToken,
                            aktuelle: models.Session, background: BackgroundTasks) -> None:
    """Aeltere, nie abgeschlossene Sessions DESSELBEN Geraets endgueltig auswerten.

    Warum dieses Signal (Jan, 06.09.): eine Aufnahme, die der Nutzer nie stoppen konnte (Akku
    leer), bleibt fuer immer `live` — es gibt keinen Zeitpunkt, an dem sie fertig wird. Meldet
    dasselbe Geraet aber eine NEUERE Aufnahme an, ohne die alte vervollstaendigt zu haben, ist
    das das einzige belastbare Zeichen, dass die alten Daten dort nicht mehr warten.

    Sicherheitsnetz drumherum, weil das Zeichen nicht unfehlbar ist: die Apple-App macht nach
    einem Upload-Fehler mit der naechsten Session weiter (`drain()` bricht nur bei 401 ab), eine
    neuere Session kann also hochgeladen werden, waehrend die aeltere noch Daten auf der Uhr hat.
    Deshalb (a) nur Sessions anfassen, bei denen seit `RUHE_ABSCHLUSS_S` kein Chunk mehr kam, und
    (b) `/status` meldet „complete" ohnehin erst, wenn alle Chunks da sind — eine Uhr wirft also
    auch dann nichts weg, wenn hier zu frueh abgeschlossen wird.
    """
    from datetime import datetime, timezone

    from sqlalchemy import func as _f

    if device.id is None or aktuelle.started_at is None:
        return
    alt = (db.query(models.Session)
           .filter(models.Session.device_id == device.id,
                   models.Session.id != aktuelle.id,
                   models.Session.deleted.is_(False),
                   # „complete" ist seit 15.09. mit dabei: eine Session, deren finale Analyse
                   # gestorben ist, haengt sonst fuer immer als „wird verarbeitet" fest.
                   models.Session.status.in_(("recording", "live", "complete")),
                   models.Session.started_at < aktuelle.started_at)
           .all())
    jetzt = datetime.now(timezone.utc)
    for a in alt:
        letzter = (db.query(_f.max(models.IngestChunk.received_at))
                   .filter_by(session_id=a.id).scalar())
        if letzter is None:
            continue                      # nie etwas hochgeladen -> nichts abzuschliessen
        if letzter.tzinfo is None:
            letzter = letzter.replace(tzinfo=timezone.utc)
        if (jetzt - letzter).total_seconds() < RUHE_ABSCHLUSS_S:
            continue                      # laedt vielleicht gerade noch -> in Ruhe lassen
        # Endzeit nachtragen wie in `/complete`, wenn die Uhr sie nie geschickt hat.
        if a.ended_at is None and a.started_at is not None:
            from datetime import timedelta
            lm = storage.gps_last_ms(a.session_uuid)
            if lm:
                # Wanduhr-Ende, s. /complete: Pausen kommen dazu (hier praktisch immer 0 —
                # ohne /complete hat die Uhr nie Pausen gemeldet).
                a.ended_at = a.started_at + timedelta(milliseconds=lm + gesamt_pause_ms(a))
                db.commit()
        log.info("ingest: schliesse Session %s ab — Geraet %s meldet eine neuere an",
                 a.session_uuid, device.id)
        background.add_task(_analyze_in_background, a.id, True)


@router.post("/session", response_model=SessionStartOut)
def start_session(
    body: SessionStartIn,
    background: BackgroundTasks,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> SessionStartOut:
    s = db.query(models.Session).filter_by(session_uuid=body.session_uuid).first()
    # „Dance" als Sportart in der Pumpfoil-App (27.12.2026, app/uhrsensoren.py) = Aufnahme der Tanz-App: ab hier derselbe Weg.
    if body.sport_class == "dance":
        body.sport = "dance"
    if s is None:
        # Standard-Foil des Nutzers beim Anlegen fest zuordnen (änderbar).
        import json as _json
        _foil = None
        # Auf der Uhr für diese Session gewähltes Foil hat Vorrang (Override), sofern es
        # im Katalog existiert. Sonst Standard-Foil des Nutzers aus den Settings.
        if body.foil_id is not None and db.get(models.Foil, body.foil_id) is not None:
            _foil = body.foil_id
        else:
            _u = db.get(models.User, device.user_id)
            if _u and _u.settings_json:
                try:
                    _foil = (_json.loads(_u.settings_json) or {}).get("foil_id")
                except ValueError:
                    _foil = None
        # Standard-Sportart des Nutzers (docs/sport-classification.md): wer überwiegend Wingfoil
        # aufzeichnet, landet direkt in der richtigen Kategorie statt jede Session nachzuordnen.
        # `sport_source` bleibt „default" — es ist eine Voreinstellung, kein Einzelurteil.
        _sport_class = "pumpfoil"
        _uu = db.get(models.User, device.user_id)
        if _uu and _uu.settings_json:
            try:
                _sport_class = ((_json.loads(_uu.settings_json) or {}).get("default_sport_class")
                                or "pumpfoil")
            except ValueError:
                _sport_class = "pumpfoil"
        _sport_source = None
        # Auf der Uhr gewaehlte Sportart (19.10.2026): eine Einzelwahl des Nutzers -> „owner",
        # genau wie eine Zuordnung von Hand. Unbekannte Werte werden ignoriert.
        from .sessions import SPORTS as _SPORTS
        if body.sport_class and body.sport_class in _SPORTS:
            _sport_class, _sport_source = body.sport_class, "owner"
        elif body.suunto_aktivitaet:
            # Suunto (19.10.2026): Sportmodus der Uhr -> Cloud-Nummer -> Zuordnung des Nutzers. Den
            # Modus auch in die Modusliste der Kontoeinstellungen aufnehmen, damit er ihn dort
            # zuordnen kann, selbst wenn er nie ueber die Cloud importiert hat.
            from .suunto import AKTIVITAETEN, UHR_ZU_CLOUD, sport_fuer_modus
            from .. import importsports
            _cloud = UHR_ZU_CLOUD.get(int(body.suunto_aktivitaet))
            if _uu is not None and _cloud is not None:
                importsports.merken(db, _uu.id, "suunto", str(_cloud), label=AKTIVITAETEN.get(_cloud), hat_gps=True)
                _zu = sport_fuer_modus(_uu, _cloud)
                if _zu:
                    _sport_class, _sport_source = _zu, "owner"
        # Tanz-Variante der Garmin-App (watch-dance/, Jan 16.10.2026): eine andere Sportart, die der
        # Nutzer mit der Wahl der App selbst getroffen hat -> „other" wie von Hand zugeordnet. Damit
        # steht die Session in der normalen Liste statt bei den Aussortierten und erzeugt keinen Spot.
        if (body.sport or "") == "dance":
            _sport_class, _sport_source = "other", "owner"
        s = models.Session(
            session_uuid=body.session_uuid,
            user_id=device.user_id,
            device_id=device.id,
            sport=body.sport,
            started_at=body.started_at,
            gps_hz=body.gps_hz,
            accel_hz=body.accel_hz,
            accel_scale=body.accel_scale,
            status="recording",
            # Foil + restliches Setup (Stab/Board/Mast/Shim) als Schnappschuss aus dem Profil — sonst
            # erbt die Session es beim LESEN und der Stern im Profil wirkt rueckwirkend auf die
            # ganze Historie (s. app/setup_snapshot.py). Angepasst an die Sportart (Equipment je
            # Sportart, 19.10.2026): wo der Wert dem allgemeinen Standard entspricht, gilt der der
            # Sportart; ein auf der Uhr bewusst anders gewaehltes Foil bleibt.
            **_equipment(_uu, _sport_class, {"foil_id": _foil, **standard_setup(db, _uu)}),
            sport_class=_sport_class,
            **({"sport_source": _sport_source} if _sport_source else {}),
            placement=(body.placement or None),
            device_model=(body.device_model or None),
            # Angabe des Clients, sonst die letzte vom Gerät gemeldete Version (Uhren schicken sie
            # bei jedem /devices/config mit) -> Garmin & Co. brauchen dafür kein Update.
            app_version=(body.app_version or device.app_version or None),
            expected_chunks=body.expected_chunks,
        )
        db.add(s)
        # Uhr-Bezeichnung aus der Aufnahme nachziehen. Beim PAIRING kennt der Server das Modell
        # nicht — Apple und Wear melden dort nichts, und das Label kommt vom pairenden Client
        # (die Apps schickten dort bis 11.09.2026 fest "Garmin"). In der Aufnahme steht es aber:
        # `device_model` = "Watch7,12 · watchOS 26.6". Nur eine GATTUNG wird ersetzt, ein bereits
        # aufgeloester Modellname (Garmin-Partmap, Wear `Build.MODEL`) bleibt unangetastet.
        _modell = modell_aus_session(body.device_model)
        if _modell and ist_gattung(device.label):
            device.label = _modell[:120]
        db.commit()
        db.refresh(s)
    elif s.user_id != device.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Session belongs to another user")
    elif body.expected_chunks is not None and s.expected_chunks != body.expected_chunks:
        s.expected_chunks = body.expected_chunks   # Resume: erwartete Zahl aktualisieren
        db.commit()

    storage.write_meta(
        body.session_uuid,
        {
            "session_uuid": body.session_uuid,
            "started_at": body.started_at,
            "sport": body.sport,
            "gps_hz": body.gps_hz,
            "accel_hz": body.accel_hz,
            "accel_scale": body.accel_scale,
            # Nur wenn gesetzt — die meta.json aller anderen Uhren bleibt Byte fuer Byte wie bisher.
            **({"accel_luecken": True} if body.accel_luecken else {}),
            **({"duenn": True} if body.duenn else {}),
            **({"zeit_v": body.zeit_v} if body.zeit_v else {}),
        },
    )
    _altlasten_abschliessen(db, device, s, background)
    # ACHTUNG, wer das benutzt: die Liste traegt NUR die Indizes, die Art (gps/accel) faellt weg.
    # Das geht gut, solange ein Client EINEN durchlaufenden Zaehler ueber beide Arten fuehrt — so
    # machen es Wear (Recorder.kt: ein `chunkIndex` fuer gps und accel) und die Apple Watch
    # (Recorder.swift, ebenso). Fuer die beiden ist die Liste eindeutig.
    #
    # Ein Client mit GETRENNTER Nummerierung je Art (beide ab 0) darf sie NICHT verwenden: er
    # wuerde Accel-Bloecke ueberspringen, weil ein GPS-Block mit derselben Nummer angekommen ist,
    # und dabei stumm Daten verlieren. Genau so nummeriert die Zepp-Uhr; sie setzt deshalb — wie
    # die Garmin-Uhr — auf einen EIGENEN Wasserstand je Art auf dem Geraet (13.09.2026).
    # Wer die Liste je nach Art braucht, ergaenzt sie hier um das Feld, statt sie umzudeuten.
    received = [c.index for c in s.chunks]
    return SessionStartOut(session_id=s.id, received_chunks=sorted(set(received)))


# Wie lange nach dem letzten Chunk gewartet wird, bevor neu gerechnet wird. Nicht nach JEDEM
# Chunk rechnen (Jan, 06.09.) — bei 1372 Chunks waeren das 1372 volle Analysen, und waehrend ein
# Upload laeuft ist jeder Zwischenstand ohnehin gleich wieder veraltet. Erst wenn die Uebertragung
# zur Ruhe gekommen ist, lohnt sich die Rechnung. Ist sie dagegen VOLLSTAENDIG, wird sofort
# gerechnet — dann kommt nichts mehr, worauf man warten muesste.
RUHE_S = 180

# Wie lange eine aeltere Session ohne neuen Chunk sein muss, bevor sie beim Anmelden einer
# neueren Session desselben Geraets abgeschlossen wird. Grosszuegig: ein Upload, der gerade
# stockt, soll nicht abgeschnitten werden.
RUHE_ABSCHLUSS_S = 1800


def _nachrechnen_faellig(db: Session, s: "models.Session") -> bool:
    """Liegt die Analyse hinter den Daten — und ist der Upload so weit zur Ruhe gekommen,
    dass sich das Rechnen lohnt?

    Drei Bedingungen, alle noetig:
    1. Die Session laeuft noch (`recording`/`live`) — ODER sie ist schon `analyzed`, und danach
       kamen noch Chunks (s. unten). `complete` rechnet `/complete` bzw. der Haenger-Lauf.
    2. Seit der letzten Analyse sind Chunks angekommen. `updated_at` ist der Zeitpunkt der
       letzten Analyse — `run_analysis` schreibt in die Session-Zeile, ein Chunk-Upload nicht.
       Das braucht keine neue Spalte und gilt ueber alle vier uvicorn-Arbeitsprozesse hinweg,
       weil der Zustand in der DB steht und nicht im Prozess.
    3. Entweder ist die Uebertragung vollstaendig (dann sofort), oder der letzte Chunk liegt
       mindestens `RUHE_S` zurueck.
    """
    from datetime import datetime, timezone

    from sqlalchemy import func as _f

    # `analyzed` MIT: eine Aufnahme, die der Haenger-Lauf abgeschlossen hat, bekommt ihre
    # restlichen Chunks oft erst Stunden oder Tage spaeter. Bis 29.09.2026 wurden die nur
    # gespeichert — die Analyse blieb auf dem alten Stand, bis irgendwann `/complete` kam. Belegt
    # an Session A (Apple Watch, 2 h 48 min): 1009 Chunks am 29.09. nachgeliefert, darunter fast die (Fall 2026-09-29-y)
    # ganze Beschleunigung, die Analyse aber von 04:03 und „nur GPS"; die letzten 74 Chunks kamen
    # nie (App beim Update von der Uhr geflogen), also auch kein `/complete`. Der Aufrufer rechnet
    # eine `analyzed`-Session FINAL (samt Zuschnitt), damit der Status bleibt, wie er ist.
    if s.status not in ("recording", "live", "analyzed", None):
        return False
    letzter, anzahl = (db.query(_f.max(models.IngestChunk.received_at),
                                _f.count(models.IngestChunk.id))
                       .filter_by(session_id=s.id).first() or (None, 0))
    if letzter is None:
        return False
    if letzter.tzinfo is None:
        letzter = letzter.replace(tzinfo=timezone.utc)
    stand = s.updated_at or s.created_at
    if stand is not None:
        if stand.tzinfo is None:
            stand = stand.replace(tzinfo=timezone.utc)
        if letzter <= stand:
            return False                      # seit der letzten Analyse kam nichts Neues
    if s.expected_chunks and (anzahl or 0) >= s.expected_chunks:
        return True                           # vollstaendig -> nicht warten
    return (datetime.now(timezone.utc) - letzter).total_seconds() >= RUHE_S


def _chunk_speichern(db: Session, s: "models.Session", session_uuid: str, body: ChunkIn) -> None:
    """EINEN Chunk ablegen und in `ingest_chunks` vermerken (ohne Commit). Gemeinsam fuer den
    Einzel- und den Sammel-Upload — es gibt nur eine Stelle, die entscheidet, was gueltig ist."""
    if body.kind == "gps":
        if not isinstance(body.data, list):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "gps data must be a list")
        n = storage.save_gps_chunk(session_uuid, body.index, body.data)
    elif body.kind == "accel":
        if not isinstance(body.data, str):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "accel data must be base64 string")
        n = storage.save_accel_chunk(session_uuid, body.index, body.data, t0_ms=body.t0_ms, t1_ms=body.t1_ms)
    elif body.kind == "gyro":
        # Drehrate, nur von den Handy-Recordern und nur wenn das Geraet einen Kreisel hat.
        # Die Auswertung liest den Kanal heute nicht — er wird gesammelt, damit spaeter Daten
        # da sind (s. storage.save_gyro_chunk und docs/data-format.md).
        if not isinstance(body.data, str):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "gyro data must be base64 string")
        n = storage.save_gyro_chunk(session_uuid, body.index, body.data, t0_ms=body.t0_ms)
    elif body.kind == "hr":
        # Puls ohne Position (Tanz-Variante der Garmin-App, s. storage.save_hr_chunk).
        # Ab Tanz-App 0.6 (21.10.2026) [t_ms, puls, kurs, kadenz, schritte], jeder Wert ausser t_ms
        # darf null sein (TanzSensoren.mc); bis 0.5 nur [t_ms, puls].
        if not isinstance(body.data, list) or not all(
                isinstance(r, list) and len(r) >= 2 and isinstance(r[0], (int, float))
                and all(x is None or isinstance(x, (int, float)) for x in r[1:])
                for r in body.data):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "hr data must be a list of [t_ms, bpm, ...]")
        n = storage.save_hr_chunk(session_uuid, body.index, body.data)
    elif body.kind == "mag":
        # Magnetfeld (Kompass), nur von den Handy-Recordern. Fuer vorn/hinten am Brett (s.
        # storage.save_mag_chunk); die Auswertung liest ihn, sobald das Verfahren steht.
        if not isinstance(body.data, str):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "mag data must be base64 string")
        n = storage.save_mag_chunk(session_uuid, body.index, body.data, t0_ms=body.t0_ms)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"unknown kind {body.kind!r}")

    # Upsert statt „erst nachsehen, dann anlegen": schickt die Uhr denselben Chunk zweimal gleichzeitig (Wiederholung,
    # waehrend die erste Anfrage noch laeuft), legten beide an und die zweite endete mit 500 an `uq_chunk`
    # (25.11.2026, 4x bei einer Session, die trotzdem vollstaendig ankam). Die Datei selbst ist idempotent.
    t = models.IngestChunk.__table__
    stmt = pg_insert(t).values(session_id=s.id, kind=body.kind, index=body.index, sample_count=n)
    db.execute(stmt.on_conflict_do_update(constraint="uq_chunk", set_={"sample_count": stmt.excluded.sample_count}))


@router.post("/session/{session_uuid}/chunk", response_model=ChunkOut)
def upload_chunk(
    session_uuid: str,
    body: ChunkIn,
    background: BackgroundTasks,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> ChunkOut:
    s = _get_owned_session(db, device, session_uuid)
    _chunk_speichern(db, s, session_uuid, body)
    db.commit()
    # Weiterrechnen, solange Daten nachkommen (Jan, 06.09.): auswerten und anzeigen, was DA ist —
    # bis zu dem Punkt, bis zu dem die Daten reichen. Kommt nichts mehr, hoert es von selbst auf;
    # es braucht also keinen Abschluss-Zeitpunkt und keine Aufraeum-Schleife. Der Anlass dafuer
    # war eine Apple Watch, deren Akku mitten in der Fahrt leer war: die Vorabanalyse lief genau
    # EINMAL beim Oeffnen der Session (`s.result is None`), stand danach fuer immer auf dem Stand
    # der ersten hochgeladenen Minuten — 4 statt 13 Laeufe — und niemand konnte es sehen.
    # `final=False`: der Status bleibt „live", die Uhr darf ihre Daten NICHT wegwerfen.
    if _nachrechnen_faellig(db, s):
        background.add_task(_analyze_in_background, s.id, s.status == "analyzed")
    return ChunkOut(ok=True, index=body.index)


# Hoechstzahl Chunks je Sammel-Upload. Die Uhren legen alle 10 s zwei Chunks ab (Accel + GPS);
# 30 sind damit gut zweieinhalb Minuten Aufnahme, bei 25 Hz rund 60 KB Base64 — klein genug fuer
# jeden Proxy, gross genug, dass eine lange Session nicht mehr tausende Anfragen braucht.
# Messweg der Amazfit-App ab 1.0.19 (23.12.2026): takt_* = Stillstand des 1-Hz-Zeitgebers (Anzahl, Sekunden, laengster),
# takt_ersatz = Abtastungen aus den Sensor-Rueckrufen, app_still_s = gar keine Abtastung, gps_alt_n = im Dunkeln
# stehengebliebene Position verworfen, display_aus_s, abgelegt_s (Uhr „nicht getragen"), aod 0/1, uhr_modus = Bits
# (1 Systemsperre, 2 Energiesparen, 4 Ultra, 8 Theater, 16 Schlaf, 32 DND), halten_* = Rueckgabe der Display-Funktionen
# beim Armsenken/Abdecken (0 = ok). -1 = nicht lesbar.
ZEPP_TAKT = ("takt_still_n", "takt_still_s", "takt_still_max_s", "takt_ersatz", "app_still_s", "gps_alt_n",
             "display_aus_s", "abgelegt_s", "aod", "uhr_modus", "halten_arm", "halten_hand")
MAX_SAMMEL_CHUNKS = 30


@router.post("/session/{session_uuid}/chunks", response_model=ChunksOut)
def upload_chunks(
    session_uuid: str,
    body: ChunksIn,
    background: BackgroundTasks,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> ChunksOut:
    """Mehrere Chunks in EINER Anfrage (seit 29.09.2026).

    WARUM: die Chunkgroesse stammt aus dem Garmin-BLE-Limit (`makeWebRequest`, s.
    docs/data-format.md) — Apple Watch und Wear OS laden aber per HTTPS und haben das Limit nicht.
    Mit einem Chunk je Anfrage brauchte Session A (Apple Watch, 2 h 48 min) 1848 Anfragen fuer (Fall 2026-09-29-z)
    2,2 MB, der Upload zog sich ueber drei Tage. Die Chunks bleiben dieselben (gleiche Indizes,
    gleiche Vollstaendigkeitspruefung, Resume unveraendert) — nur die Anfragen werden weniger.

    Jeder Chunk wird EINZELN quittiert: `received` nennt die gespeicherten Indizes, `failed` die
    abgelehnten mit Grund. Die Uhr darf nur verwerfen, was in `received` steht — ein kaputter
    Chunk haelt die anderen nicht auf."""
    if not body.chunks:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no chunks")
    if len(body.chunks) > MAX_SAMMEL_CHUNKS:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE,
                            f"max {MAX_SAMMEL_CHUNKS} chunks per request")
    s = _get_owned_session(db, device, session_uuid)
    received, failed = [], []
    for c in body.chunks:
        try:
            _chunk_speichern(db, s, session_uuid, c)
            received.append(c.index)
        except HTTPException as e:
            failed.append({"index": c.index, "kind": c.kind, "error": str(e.detail)})
    db.commit()
    if received and _nachrechnen_faellig(db, s):
        background.add_task(_analyze_in_background, s.id, s.status == "analyzed")
    return ChunksOut(ok=not failed, received=received, failed=failed)


# Wie lange eine auf `complete` haengende Session in Ruhe sein muss, bevor der Aufraeum-Lauf
# sie anfasst. Eine gerade laufende finale Analyse braucht Minuten; ohne diese Frist fielen wir
# ihr in den Ruecken und stellten eine zweite daneben.
HAENGER_RUHE_MIN = 15

# Dasselbe fuer eine Aufnahme, die nie ein `/complete` bekommen hat und deshalb fuer immer auf
# `live`/`recording` steht. Viel grosszuegiger, weil hier das zweite Signal fehlt: bei `complete`
# hat die Uhr gesagt „ich bin fertig", hier sagt niemand etwas. Eine lange Fahrt plus Heimweg
# ohne Netz muss durchpassen, ohne dass wir sie fuer tot erklaeren.
HAENGER_LIVE_RUHE_H = 12


def haenger_faellig(s: "models.Session", jetzt=None, letzter_chunk=None) -> bool:
    """Ist diese Session auf `complete` haengengeblieben und reif fuer die finale Analyse?

    `complete` heisst: die Uhr hat `/complete` geschickt und eine Quittung bekommen, sie darf
    ihre Kopie also loeschen. Fertig ist die Session damit NICHT — die finale Analyse laeuft
    hinterher. Stirbt sie, bleibt die Aufnahme fuer immer in diesem Zwischenzustand: in der
    Liste als „wird verarbeitet", ohne Benachrichtigung, ohne Auto-Zuschnitt, aus der Community
    ausgeblendet (`community.py` filtert nur `recording`/`live` — `complete` faellt durch alle
    Raster). Passiert am 15.09.2026 an #8517 und Session A, als zwei Analysen gleichzeitig die (Fall 2026-09-15-d)
    Ergebniszeile anlegen wollten.

    SEIT 22.09.2026 AUCH `live`/`recording` — die frueher hier stehende Regel „bewusst nur
    `complete`" ist von Jan ausdruecklich revidiert: „ist ja ungefaehrlich weil weitere daten
    problemlos nachtraeglich trotzdem dazu koennen". Genau daran haengt es, und es stimmt: der
    Abschluss sagt der UHR nichts. `/status` meldet ihr weiterhin erst dann „complete" (= du
    darfst loeschen), wenn ALLE Chunks da sind; fehlt etwas, antwortet es „live" und der Uploader
    schickt ueber `received_chunks` nur das Fehlende nach (Jans Vorgabe vom 06.09.: „mach es so,
    dass moeglichst nie Daten verloren gehen"). Kommt spaeter doch noch etwas, wird die Session
    also ergaenzt und neu gerechnet, statt abgeschnitten zu bleiben.

    WARUM ES NOETIG WURDE: der bisherige Rueckweg `_altlasten_abschliessen` greift nur, wenn
    DASSELBE Geraet eine neuere Aufnahme anmeldet. Am 21.09. lagen 28 Aufnahmen fest, und
    25 dieser 28 Nutzer haben danach nie wieder aufgezeichnet — fuer sie waere dieser Rueckweg
    nie gekommen.

    Fuer `live`/`recording` zaehlt der LETZTE CHUNK, nicht `updated_at`: an einer laufenden
    Aufnahme rechnet die Zwischenanalyse mit und fasst die Zeile dauernd an. Ohne einen einzigen
    Chunk gibt es nichts auszuwerten — dann bleibt die Session unangetastet.

    Eine Funktion und kein Filter im Aufraeum-Skript, aus demselben Grund wie bei
    `_nachrechnen_faellig`: es soll nur EINE Definition davon geben, und sie soll pruefbar sein.
    """
    from datetime import datetime, timedelta, timezone

    if s.deleted:
        return False
    jetzt = jetzt or datetime.now(timezone.utc)
    if s.status in ("live", "recording"):
        if letzter_chunk is None:
            return False
        if letzter_chunk.tzinfo is None:
            letzter_chunk = letzter_chunk.replace(tzinfo=timezone.utc)
        return letzter_chunk <= jetzt - timedelta(hours=HAENGER_LIVE_RUHE_H)
    if s.status != "complete":
        return False
    stand = s.updated_at or s.created_at
    if stand is None:
        return True
    if stand.tzinfo is None:
        stand = stand.replace(tzinfo=timezone.utc)
    return stand <= jetzt - timedelta(minutes=HAENGER_RUHE_MIN)


def _auswerten(db: Session, s: "models.Session", final: bool) -> None:
    """Ein Durchgang der Hintergrund-Auswertung (aufgerufen unter der Sperre in app/analyse_lauf.py)."""
    if not final:
        run_analysis(db, s, final=False)
        return
    # Samt Zuschnitt, und ein automatischer wird dabei NEU bestimmt (s. Funktion).
    abschliessend_auswerten(db, s)
    # Ski/Snowboard mit Uhr + Handy gleichzeitig: die schwaechere Aufnahme zaehlt nicht doppelt (05.12.2026)
    from ..doppelaufnahme import markieren
    markieren(db, s)
    from ..notify import notify_session_analyzed
    notify_session_analyzed(db, s)


def _analyze_in_background(session_id: int, final: bool = True) -> None:
    """Analyse in eigener DB-Session (die Request-Session ist nach Antwort geschlossen). Je Aufnahme laeuft hoechstens
    eine; wer dazukommt, geht wieder, und die laufende rechnet nach, falls noetig (app/analyse_lauf.py)."""
    from ..analyse_lauf import einzeln
    if not einzeln(session_id, final, _auswerten):
        return
    # Ort + Spot direkt nach der Analyse bestimmen — NICHT erst, wenn jemand die
    # Detailansicht oeffnet. Bis 26.08. hing das ausschliesslich am Aufruf von
    # GET /api/sessions/{id}: wer nur die Liste ansah, bekam nie `place_lat`/`place_name` und
    # damit keinen Spot, keinen Marker, kein Spot-Wetter, keinen Spot-Chat. Gemessen waren so
    # 661 von 1940 Sessions (34 %) ohne Ort, bei einzelnen Nutzern 75-93 % ihrer eigenen.
    # Gleiche Gesamtlast wie vorher (jede Session genau einmal), nur frueher und unabhaengig
    # davon, ob jemand hinschaut. Eigene DB-Session, laeuft ohnehin im Hintergrund.
    try:
        from .sessions import _geocode_place
        _geocode_place(session_id)
    except Exception:      # Geocoding darf die Analyse nie nachtraeglich scheitern lassen
        pass
    # Wind-Sportart: Wind am Spot gleich holen und je Spot+Tag cachen (sessionwind.vorholen).
    from ..sessionwind import vorholen
    vorholen(session_id)


@router.post("/session/{session_uuid}/analyze")
def analyze_partial(
    session_uuid: str,
    background: BackgroundTasks,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    """Zwischenanalyse während die Aufnahme noch läuft (Live-Sync). Rechnet die
    bisher hochgeladenen Rohdaten neu durch, ohne die Session abzuschließen ->
    der aktuelle Lauf ist schon auswertbar, ohne die Aktivität zu beenden."""
    s = _get_owned_session(db, device, session_uuid)
    # Bereits abgeschlossene Session NICHT durch einen späten /analyze wieder auf "live"
    # zurückstufen (sonst hängt eine verwaiste Uhr-Session in der Analyze-Schleife).
    if s.status == "complete":
        return {"session_id": s.id, "status": "complete", "analysis": "skipped"}
    # Der Handy-Recorder ruft /analyze waehrend der Aufnahme regelmaessig (Live-Upload, 14.10.2026).
    # Mehr als eine Zwischenanalyse je Minute und Session bringt nichts und stapelt nur Rechenlast.
    # Je Worker gemerkt — bei 4 Workern im schlimmsten Fall 4 je Minute, das ist in Ordnung.
    jetzt = time.monotonic()
    if s.status == "live" and jetzt - _LETZTE_ZWISCHENANALYSE.get(s.id, -1e9) < 60:
        return {"session_id": s.id, "status": "live", "analysis": "throttled"}
    _LETZTE_ZWISCHENANALYSE[s.id] = jetzt
    background.add_task(_analyze_in_background, s.id, False)
    return {"session_id": s.id, "status": "live", "analysis": "queued"}


_LETZTE_ZWISCHENANALYSE: dict[int, float] = {}


@router.get("/session/{session_uuid}/status")
def session_status(
    session_uuid: str,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    """Abgleich für die Uhr: ist diese Session schon hochgeladen/abgeschlossen?
    Damit kann die Uhr eine lokal hängende Session (verlorene /complete-Bestätigung)
    erkennen und aufräumen, statt sie endlos erneut hochzuladen.
    Antwortet immer 200: {exists, status} (status: none|recording|complete)."""
    s = db.query(models.Session).filter_by(session_uuid=session_uuid).first()
    if s is None or s.user_id != device.user_id:
        # Unbekannt, aber dieselbe Fahrt kam schon ueber Garmin Connect oder als FIT-Upload (17.11.2026)? Dann darf
        # die Uhr ihre Rohdaten loeschen statt sie komplett hochzuladen. Regeln in garmin.uhr_aufnahme_schon_da.
        # Alte Uhren lesen nur `status`; `exists`/`session_id` sind Zusatz.
        if s is None:
            from .garmin import uhr_aufnahme_schon_da
            g = uhr_aufnahme_schon_da(db, device, session_uuid)
            if g is not None:
                log.info("ingest: %s nicht hochgeladen, aber als #%s schon da (%s) — Uhr darf loeschen",
                         session_uuid, g.id, g.session_uuid.split("-", 1)[0])
                return {"exists": True, "status": "complete", "session_id": g.id, "via": "garmin"}
        return {"exists": False, "status": "none"}
    # Für die Uhr zählt nur: ist die Session serverseitig fertig? Jeder finalisierte
    # Zustand (complete/analyzed/…) -> "complete", damit die Uhr aufräumt; nur die noch
    # laufende Aufnahme (recording/live) hält sie offen.
    done = s.status not in ("recording", "live", None)
    # ABER: „complete" heisst fuer die Uhr „du darfst deine Kopie loeschen" (Uploader.mc ruft
    # daraufhin `_cleanup()`). Das duerfen wir nur sagen, wenn wir die Chunks auch wirklich alle
    # haben. Sonst genuegt EIN vorzeitiger Abschluss auf unserer Seite, um Daten endgueltig zu
    # vernichten, die nur noch auf der Uhr liegen — und der Abschluss kann kuenftig auch ohne
    # Zutun der Uhr passieren (s. `_altlasten_abschliessen`). Fehlt etwas, antworten wir „live":
    # der Uploader laedt dann weiter statt zu loeschen (Uploader.onStatus -> `_startSession()`),
    # und ueber `received_chunks` schickt er nur das Fehlende. Jan, 06.09.: „mach es so, dass
    # moeglichst nie Daten verloren gehen."
    # Nur fuer echte Uhr-Uploads: importierte Sessions (FIT/TCX aus einem verknuepften Konto)
    # setzen `total_chunks = 1`, legen aber nie `ingest_chunks` an — die saehen sonst alle
    # unvollstaendig aus. Sie haben kein `device_id`, weil sie nicht von einem gepaarten Geraet
    # stammen, und fragen diesen Endpunkt auch nie.
    if done and s.device_id is not None:
        soll = s.expected_chunks or s.total_chunks
        if soll:
            from sqlalchemy import func as _f
            haben = int(db.query(_f.count(models.IngestChunk.id))
                        .filter_by(session_id=s.id).scalar() or 0)
            if haben < soll:
                log.info("ingest: %s serverseitig fertig, aber %d von %d Chunks — Uhr behaelt",
                         session_uuid, haben, soll)
                done = False
    return {"exists": True, "status": "complete" if done else (s.status or "recording")}


# Wie weit `ended_at` hinter dem Datenende liegen darf, bevor es als falsch gilt (wie merge._end).
ENDE_TOLERANZ_S = 3600


def _ende_auf_daten_kappen(s: models.Session) -> bool:
    """`ended_at` weit HINTER den Daten -> aufs Datenende setzen. -> geaendert?

    Anlass (09.10.2026, Session A, iPhone-Handy-Recorder 1.1.41): Akku leer nach 13,7 h Aufnahme, die (Fall 2026-10-09-d)
    App schloss die Session sechs Tage spaeter beim naechsten Start ab und schickte „jetzt" als Ende.
    Die Session stand damit ueberall mit gut 150 Stunden Dauer. Dieselbe Regel gilt beim
    Zusammenfuehren schon lange (`merge._end`); hier wirkt sie fuer jede Plattform und jede alte
    App-Fassung, ohne Store-Runde.

    Datenende = Start + letzter GPS-Zeitstempel + gemeldete Pausen (Garmin, Apple Watch, Wear OS und
    Amazfit melden sie; der Handy-Recorder kennt keine Pause, seine Zeitstempel sind Wanduhr). Eine
    echte Pause wird dadurch nicht abgeschnitten. Ohne GPS bleibt alles, wie es ist.
    """
    if s.ended_at is None or s.started_at is None:
        return False
    from datetime import timedelta
    lm = storage.gps_last_ms(s.session_uuid)
    if not lm:
        return False
    daten_ende = s.started_at + timedelta(milliseconds=lm + gesamt_pause_ms(s))
    if s.ended_at > daten_ende + timedelta(seconds=ENDE_TOLERANZ_S):
        log.info("ingest: Endzeit von %s auf Datenende gekappt (%s -> %s)",
                 s.session_uuid, s.ended_at.isoformat(), daten_ende.isoformat())
        s.ended_at = daten_ende
        return True
    return False


@router.post("/session/{session_uuid}/complete")
def complete_session(
    session_uuid: str,
    body: SessionCompleteIn,
    background: BackgroundTasks,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    s = _get_owned_session(db, device, session_uuid)
    # Pausen der Aufnahme (nur Garmin kann pausieren). Erst speichern, dann `ended_at` rechnen —
    # die Endzeit haengt daran.
    if body.pauses is not None:
        fenster = []
        for item in body.pauses:
            try:
                t, d = int(item[0]), int(item[1])
            except (ValueError, TypeError, IndexError):
                continue
            if t >= 0 and d > 0:
                fenster.append([t, d])
        s.pause_windows = _json_mod.dumps(sorted(fenster)) if fenster else None
    # Apple Watch bis 1.1.61: Pausen der vorigen Aufnahme geerbt, alle Zeitstempel um ihre Summe zu frueh (06.11.2026,
    # app/zeitversatz.py). Hier richtigstellen, bevor Endzeit und Auswertung darauf rechnen — so stimmen auch Aufnahmen
    # der alten App-Fassungen. Die Liste der Uhr wird fuer die naechste Aufnahme gemerkt.
    if (device.platform or "") == "apple" and body.pauses is not None:
        from .. import zeitversatz
        try:
            if not zeitversatz.korrigieren(db, s, body.pauses):
                zeitversatz.pausen_merken(s, body.pauses)
        except Exception as exc:  # noqa: BLE001 — eine misslungene Korrektur darf den Abschluss nicht kippen
            log.warning("zeitversatz: #%s nicht korrigiert: %s", s.id, exc)
    if body.ended_at is not None:
        s.ended_at = body.ended_at
    # Fehlt die Endzeit (Uhr schickt sie nicht / Aufnahme abgebrochen), aus dem letzten
    # GPS-Zeitstempel ableiten und PERSISTIEREN — so haben alle Uploads eine Endzeit.
    # WICHTIG: der GPS-Zeitstempel ist AKTIVE Zeit, die Pausen fehlen darin. `ended_at` ist eine
    # WANDUHR-Zeit („wann war ich draussen"), also kommt die Pausendauer dazu — sonst endet eine
    # Session mit 44 min Pause 44 min zu frueh (gemeldet 10.09.2026).
    if s.ended_at is None and s.started_at is not None:
        from datetime import timedelta
        # Ohne GPS (Tanz-App) traegt der Puls-Kanal die Zeit — sonst bliebe die Endzeit leer.
        lm = storage.gps_last_ms(s.session_uuid) or storage.hr_last_ms(s.session_uuid)
        if lm:
            s.ended_at = s.started_at + timedelta(milliseconds=lm + gesamt_pause_ms(s))
    _ende_auf_daten_kappen(s)
    s.total_chunks = body.total_chunks
    # Puls-Diagnose nur uebernehmen, wenn sie mitkommt — sonst wuerde ein erneutes /complete
    # einer alten App-Version (Retry/Watchdog) eine schon gemeldete Angabe wieder loeschen.
    if body.hr_samples is not None:
        s.hr_samples = body.hr_samples
    if body.hr_source:
        s.hr_source = body.hr_source[:16]
    if body.messweg:
        # Nur bekannte, kleine Felder — die Uhr schickt hier Diagnose, keinen Freitext.
        # gps_aus_s / gps_aus_max_s / gps_spar: Handy-Recorder ab 1.1.47 (GPS-Luecken in Sekunden, Ortungsmodus
        # des Energiesparens; -1 fehlt = Energiesparen aus) — Befund 04.11.2026, android GpsSparen.kt.
        # gps_neustart / gps_modus: Amazfit ab 1.0.17 (Neustarts des GPS-Sensors nach Funkstille, eingestellter
        # Ortungsmodus der Uhr 0..5, -1 = nicht lesbar) — Befund 15.11.2026, watch-zepp GEO_NEUSTART_NACH_MS.
        # accel_neu / accel_still_s: Wear ab 1.2.54 (Accel-Sensor nach Stille neu angemeldet; Summe der Stille in
        # Sekunden) — Befund 08.12.2026, Uhr mit Zweit-Prozessor setzt den normalen Sensor trotz WakeLock aus.
        mw = {k: body.messweg[k] for k in ("gps", "gps_neu", "gps_wechsel", "accel", "puls_neu", "puls_ende", "wach",
                                           "gps_aus_s", "gps_aus_max_s", "gps_spar", "gps_neustart", "gps_modus",
                                           "accel_neu", "accel_still_s", "display_an", "sensor",
                                           "accel_fifo", "ambient_n", "ambient_s", "geweckt", *ZEPP_TAKT)
              if k in body.messweg}
        # display_an: Wear ab 1.2.54 — Display waehrend der Aufnahme angelassen, weil der Sensor bei Display aus pausierte.
        if "display_an" in mw and not isinstance(mw["display_an"], bool):
            del mw["display_an"]
        # accel_fifo / ambient_n / ambient_s / geweckt: Wear ab 1.2.55 — Puffergroesse des normalen Accel, Ambient-Phasen
        # waehrend der Aufnahme (Anzahl, Sekunden), Bildschirm aus dem Ambient geweckt (Server displayAn = "wecken").
        for k in ("gps_aus_s", "gps_aus_max_s", "gps_spar", "gps_neustart", "gps_modus", "accel_neu", "accel_still_s",
                  "accel_fifo", "ambient_n", "ambient_s", "geweckt", *ZEPP_TAKT):
            if k in mw and not (isinstance(mw[k], int) and not isinstance(mw[k], bool) and -1 <= mw[k] <= 86400):
                del mw[k]
        if isinstance(mw.get("gps_wechsel"), str):
            mw["gps_wechsel"] = mw["gps_wechsel"][:60]
        # sensor: Garmin, Sportarten mit eigenen Sensoren (Sensoren.mc bericht()): Stufe, Pakete, leere, mit Kreisel, erster Fehler.
        if "sensor" in mw:
            mw["sensor"] = str(mw["sensor"])[:80]
        if isinstance(mw.get("puls_ende"), str):
            mw["puls_ende"] = mw["puls_ende"][:40]
        s.messweg_json = _json_mod.dumps(mw)
    if body.tanz is not None and (s.sport or "") == "dance":
        from .. import tanz as _tanz   # Tanz-App (21.10.2026), nur sport == "dance"
        fu = _tanz.fenster_entpacken(body.tanz_fenster)
        _tanz.speichern(db, s.id, _tanz.aus_uhr(body.tanz), "uhr", (fu or {}).get("fenster"),
                        _tanz.orte_entpacken(body.tanz_orte))
    s.status = "complete"
    db.commit()
    # Garmin Connect (05.11.2026): kam dieselbe Fahrt schon ueber Garmin herein, mit dieser Aufnahme verknuepfen —
    # Garmin-Datei an diese Session, die Garmin-Session ausblenden (app/api/garmin.py). Wirft nie.
    from .garmin import nach_eigener_aufnahme
    nach_eigener_aufnahme(db, s)

    # Analyse asynchron, damit der Upload-Abschluss der Uhr schnell quittiert wird.
    background.add_task(_analyze_in_background, s.id)
    return {"session_id": s.id, "status": s.status, "analysis": "queued"}
