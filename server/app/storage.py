"""Unveränderliche Roh-Datenspeicherung je Session auf Disk.

Layout:
  data_dir/<session_uuid>/
    meta.json                 Session-Parameter (hz, scale, started_at)
    gps/<index>.json          eingegangene GPS-Chunks (roh, wie empfangen)
    accel/<index>.bin         eingegangene Accel-Chunks (roher int16-Bytestream)
    roh.zip                   dieselben Chunks gepackt, sobald die Aufnahme fertig ist (docs/ROHDATEN-PAKETE.md)

Beim Lesen für die Analyse werden die Chunks der Reihenfolge nach zu zwei numpy-Arrays
zusammengesetzt. Rohdaten werden NIE verändert — jedes künftige Modell kann hier neu rechnen.
"""
from __future__ import annotations

import base64
import json
import math
import re
from pathlib import Path

import numpy as np

from .config import get_settings
from .rohpfad import RohPfad

settings = get_settings()

# session_uuid fließt in den Dateipfad ein -> nur unbedenkliche Zeichen zulassen
# (kein "/" oder ".." -> kein Path-Traversal aus data_dir heraus).
_SAFE_UUID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
# Neben den Session-Ordnern liegen in data_dir Systemordner. Ohne diese Sperre konnte eine Uhr eine Session „cache“
# anlegen, und die Kontoloeschung haette den Systemordner mit rmtree geloescht (R2-G1, Security-Review 22.11.2026).
# Feste Liste statt Muster, damit keine Kennung einer alten App-Fassung abgewiesen wird; dazu alles mit „_“/„.“ vorn.
# NEUER SYSTEMORDNER IN data_dir -> HIER EINTRAGEN (tests/test_systemordner_uuid.py prueft die echte Ablage).
SYSTEM_ORDNER = frozenset({
    "analyse-notizen", "analysis-snapshots", "cache", "feedback", "garmin-eingang", "garmin-warteschlange", "geo",
    "gesperrte-medien", "ground-truth", "heatmap", "manoever", "ml", "models", "paddel", "sicherung", "tiles", "wahrheit",
    "welle_pumpen", "welle_ozean", "wind", "quarantaene", "export", "tmp", "backup", "media", "kunst", "schutzgebiete", "tage",
})


def uuid_erlaubt(session_uuid: str | None) -> bool:
    s = session_uuid or ""
    return bool(_SAFE_UUID.match(s)) and s.lower() not in SYSTEM_ORDNER and not s.startswith(("_", "."))


def session_dir(session_uuid: str) -> Path:
    if not uuid_erlaubt(session_uuid):
        raise ValueError("invalid session_uuid")
    return RohPfad.fuer(settings.data_dir / session_uuid)      # sieht auch ins Paket roh.zip (rohpfad.py)


def ensure_session_dir(session_uuid: str) -> Path:
    d = session_dir(session_uuid)
    (d / "gps").mkdir(parents=True, exist_ok=True)
    (d / "accel").mkdir(parents=True, exist_ok=True)
    (d / "gyro").mkdir(parents=True, exist_ok=True)
    (d / "mag").mkdir(parents=True, exist_ok=True)
    return d


def write_meta(session_uuid: str, meta: dict) -> None:
    d = ensure_session_dir(session_uuid)
    (d / "meta.json").write_text(json.dumps(meta, default=str, indent=2))


def duenn(session_uuid: str) -> bool:
    """Hat die Uhr eigene Bloecke absichtlich weggelassen (Datenwege, `duenn` in meta.json)? Dann ist die FIT von
    Garmin Connect die bessere Quelle fuer diese Fahrt (api/garmin.py)."""
    try:
        meta = json.loads((session_dir(session_uuid) / "meta.json").read_text())
    except (OSError, ValueError):
        return False
    return bool(isinstance(meta, dict) and meta.get("duenn"))


def accel_luecken(session_uuid: str) -> bool:
    """Hat die Uhr ABSICHTLICH Luecken zwischen den Accel-Chunks gelassen (Speicher-Sparen)? Steht
    in meta.json, gesetzt von `/ingest/session` (`accel_luecken`) bzw. beim Zusammenfuehren. Die
    Zeitachse dehnt einen Chunk dann nicht ueber die Luecke (analysis/timebase.py)."""
    try:
        meta = json.loads((session_dir(session_uuid) / "meta.json").read_text())
    except (OSError, ValueError):
        return False
    return bool(isinstance(meta, dict) and meta.get("accel_luecken"))


def markiere_accel_luecken(session_uuid: str) -> None:
    """Setzt `accel_luecken` in meta.json und laesst den Rest stehen (zusammengefuehrte Sessions
    haben oft gar keine meta.json — dann entsteht eine mit nur diesem Schluessel)."""
    d = ensure_session_dir(session_uuid)
    try:
        meta = json.loads((d / "meta.json").read_text())
        if not isinstance(meta, dict):
            meta = {}
    except (OSError, ValueError):
        meta = {}
    meta["accel_luecken"] = True
    (d / "meta.json").write_text(json.dumps(meta, default=str, indent=2))


def save_gps_chunk(session_uuid: str, index: int, data: list) -> int:
    d = ensure_session_dir(session_uuid)
    (d / "gps" / f"{index}.json").write_text(json.dumps(data))
    return len(data)


def save_accel_chunk(session_uuid: str, index: int, b64: str, t0_ms: int | None = None,
                     t1_ms: int | None = None) -> int:
    d = ensure_session_dir(session_uuid)
    raw = base64.b64decode(b64)
    (d / "accel" / f"{index}.bin").write_bytes(raw)
    # Startzeit des Chunks mitschreiben, wenn die Uhr sie liefert. Wear und Apple Watch schicken
    # t0_ms seit immer mit, der Server hat es bis 2026-08-01 weggeworfen — und die Analyse musste
    # die Zeitachse aus samples/Dauer RATEN. Das geht schief, sobald die echte Sensorrate von der
    # angekuendigten abweicht: bei Session A (getaggt 25, aus den Daten 23,57 Hz) waeren das 6 Minuten (Fall 2026-08-01-x)
    # Versatz bei Minute 100 — und es ist nicht entscheidbar, welche der beiden Raten stimmt.
    # Mit den echten Chunk-Startzeiten ist die Zuordnung exakt statt geschaetzt.
    # Sidecar statt Dateiname, damit alte Sessions unveraendert lesbar bleiben.
    if t0_ms is not None:
        (d / "accel" / f"{index}.t0").write_text(str(int(t0_ms)))
    # Ende des Chunks (Garmin ab 1.0.92, s. ChunkIn.t1_ms) — eigenes Sidecar, fehlt bei allen anderen.
    if t1_ms is not None:
        (d / "accel" / f"{index}.t1").write_text(str(int(t1_ms)))
    # int16, 3 Achsen pro Sample
    return len(raw) // 2 // 3


def save_hr_chunk(session_uuid: str, index: int, data: list) -> int:
    """Puls-Chunk OHNE Position (Jan, 16.10.2026: Tanz-Variante der Garmin-App, ohne GPS).

    Sonst steckt der Puls in den GPS-Zeilen (Feld 5). Zeilen ohne Position darf es dort nicht geben —
    die Auswertung sucht zu jeder Position das Gewaesser und bricht an `None` ab (geprueft 16.10.).
    Deshalb ein eigener Kanal: `[[t_ms, bpm], ...]`, t_ms wie ueberall seit Session-Start. Die
    Auswertung liest ihn heute NICHT, die Daten werden gesammelt."""
    d = ensure_session_dir(session_uuid)
    (d / "hr").mkdir(parents=True, exist_ok=True)
    (d / "hr" / f"{index}.json").write_text(json.dumps(data))
    return len(data)


def save_gyro_chunk(session_uuid: str, index: int, b64: str, t0_ms: int | None = None) -> int:
    """Drehraten-Chunk ablegen — gleiche Form wie Accel, eigenes Verzeichnis.

    EIGENER KANAL, bewusst nicht an den Accel drangehaengt: jeder vorhandene Recorder (Garmin,
    Wear, Apple Watch, Zepp) schreibt drei Achsen je Sample, und die Auswertung liest genau das.
    Sechs Achsen in denselben Chunk zu packen haette jede Alt-Aufnahme unlesbar gemacht.

    Format: int16 little-endian, drei Achsen (x, y, z) je Sample, `GYRO_SCALE` Schritte je rad/s
    (s. docs/data-format.md). Die Analyse liest das heute NICHT — die Daten werden gesammelt,
    damit spaeter ueberhaupt etwas zum Auswerten da ist (Pump-/Turn-Erkennung, s. docs/TODO.md).
    """
    d = ensure_session_dir(session_uuid)
    raw = base64.b64decode(b64)
    (d / "gyro" / f"{index}.bin").write_bytes(raw)
    if t0_ms is not None:
        (d / "gyro" / f"{index}.t0").write_text(str(int(t0_ms)))
    return len(raw) // 2 // 3


# Magnetometer: 10 Schritte je µT (±3276 µT). Das Erdfeld hat 25–65 µT; Handyhalterungen mit
# Magneten erzeugen am Sensor einige hundert µT — die sollen nicht abgeschnitten werden.
MAG_SCALE = 10.0


def save_mag_chunk(session_uuid: str, index: int, b64: str, t0_ms: int | None = None) -> int:
    """Magnetfeld-Chunk ablegen — gleiche Form wie Accel/Gyro, eigenes Verzeichnis.

    WOZU (Jan, 27.09.2026): vorn/hinten eines Handys am Brett laesst sich aus Schwerkraft,
    Beschleunigung und GPS nicht eindeutig bestimmen (docs/GROUND-TRUTH.md 12d). Der Kompass kann
    es: auf geraden Strecken zeigt die Vorwaertsachse in die Fahrtrichtung laut GPS.
    Format: int16 little-endian, drei Achsen (x, y, z) je Sample, `MAG_SCALE` Schritte je µT,
    kalibriert (Android TYPE_MAGNETIC_FIELD, iOS deviceMotion.magneticField).
    """
    d = ensure_session_dir(session_uuid)
    raw = base64.b64decode(b64)
    (d / "mag" / f"{index}.bin").write_bytes(raw)
    if t0_ms is not None:
        (d / "mag" / f"{index}.t0").write_text(str(int(t0_ms)))
    return len(raw) // 2 // 3


def load_mag(session_uuid: str) -> np.ndarray:
    """Alle Magnetfeld-Chunks zu einem (N, 3) int16-Array. Leer = kein Magnetometer."""
    d = session_dir(session_uuid) / "mag"
    if not d.exists():
        return np.empty((0, 3), dtype=np.int16)
    parts = [np.frombuffer(f.read_bytes(), dtype="<i2")
             for f in sorted(d.glob("*.bin"), key=lambda p: int(p.stem))]
    if not parts:
        return np.empty((0, 3), dtype=np.int16)
    flat = np.concatenate(parts)
    n = (flat.size // 3) * 3
    return flat[:n].reshape(-1, 3)


def load_mag_t0(session_uuid: str) -> dict[int, int]:
    """Chunk-Index -> Startzeit in ms fuer den Magnetfeld-Kanal (wie `load_gyro_t0`)."""
    d = session_dir(session_uuid) / "mag"
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.t0"):
        try:
            out[int(f.stem)] = int(f.read_text().strip())
        except (ValueError, OSError):
            continue
    return out


# Ablage fuer Dateien, die der Import NICHT lesen konnte. Liegt unter data/ und wandert damit
# ueber dieselbe Hardlink-Kette in die Backups wie alles andere.
QUARANTAENE = "_nicht-lesbar"


def quarantaene_ablegen(roh: bytes, *, quelle: str, user_id: int | None,
                        grund: str, filename: str | None = None) -> str | None:
    """Eine nicht lesbare Import-Datei aufheben, statt sie zu verlieren.

    Warum (06.09.2026): das erste COROS-Training kam vollstaendig bei uns an und war dann weg
    — `parse_fit_bytes` warf, und der Aufrufer hatte nur eine Log-Zeile uebrig. Die Datei selbst
    hat niemand behalten: `save_original_upload` laeuft erst NACH dem erfolgreichen Parsen. Damit
    haengt jede Rettung daran, dass der Nutzer nochmal synchronisiert und der Anbieter erreichbar
    ist — beides war hier nicht gegeben (COROS antwortete stundenlang mit 504).

    Mit der Ablage hier gilt das Gegenteil: eine spaetere Verbesserung am Parser kann die Datei
    einfach erneut einlesen, ohne dass der Nutzer irgendetwas tut. Nebenbei ist es das einzige
    Mittel, an ein echtes Fehlerbeispiel zu kommen — beim COROS-Fehler musste eine Datei mit dem
    Defekt nachgebaut werden, weil das Original nicht mehr existierte.

    Gleiche Datei zweimal (etwa weil ein Sync mehrfach laeuft) landet nur einmal hier: der Name
    ist der Inhalts-Hash.
    """
    import hashlib
    import json as _json
    from datetime import datetime, timezone

    d = settings.data_dir / QUARANTAENE
    try:
        d.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256(roh).hexdigest()[:16]
        ziel = d / f"{h}.bin"
        if not ziel.exists():
            ziel.write_bytes(roh)
        # Beipackzettel: ohne ihn ist eine Sammlung namenloser Bytehaufen wertlos — wir muessen
        # wissen, WEM sie gehoert (sonst kann man sie nicht nachtraeglich importieren) und WORAN
        # es lag (sonst weiss niemand, welche Dateien ein Fix betrifft).
        (d / f"{h}.json").write_text(_json.dumps({
            "sha256_kurz": h, "quelle": quelle, "user_id": user_id, "grund": grund,
            "filename": filename, "bytes": len(roh),
            "gesehen": datetime.now(timezone.utc).isoformat(),
        }, indent=2))
        return ziel.name
    except OSError:      # Platte voll o. ae. darf einen Import nie zusaetzlich scheitern lassen
        return None


def save_original_upload(session_uuid: str, raw: bytes, filename: str | None) -> str | None:
    """Die HOCHGELADENE Originaldatei (FIT/ZIP/GPX/TCX) unveraendert neben der Session ablegen.

    Warum (Jan, 07.08.): bis hierher haben wir bei Importen nur das GEPARSTE Ergebnis behalten und
    die Originaldatei nach dem Hash verworfen. Muss man je ein Backup zurueckspielen, sind alle
    Sessions weg, die seither hochgeladen wurden — und ohne Originaldatei kann sie niemand erneut
    einlesen. Uhr-Uploads sind davon nicht betroffen (dort SIND die Chunks das Original).

    Der Ordner `data/<uuid>/` liegt in der Backup-Kette (Hardlink-Spiegel, s. deploy/backup-latest.sh),
    die Datei wandert also automatisch mit. Endung aus dem Dateinamen, sonst `.bin`; alles andere am
    Namen wird verworfen (keine Nutzereingabe im Pfad).
    """
    d = ensure_session_dir(session_uuid)
    endung = ""
    if filename and "." in filename:
        roh = filename.rsplit(".", 1)[-1].lower()
        if roh.isalnum() and len(roh) <= 5:
            endung = "." + roh
    ziel = d / f"original{endung or '.bin'}"
    try:
        ziel.write_bytes(raw)
    except OSError:      # Platte voll o. ae. darf einen Import nie scheitern lassen
        return None
    return ziel.name


def save_accel_raw(session_uuid: str, index: int, raw: bytes, t0_ms: int | None = None,
                   t1_ms: int | None = None) -> int:
    """Wie save_accel_chunk, aber für bereits dekodierte int16-LE-Bytes (z. B. FIT-Import).

    `t0_ms` mitgeben, wenn die Startzeit des Chunks BEKANNT ist — dann kann die Analyse eine
    exakte Zeitachse bauen statt sie aus samples/Dauer zu raten (s. save_accel_chunk). Beim
    Zusammenführen (merge.py) ist sie bekannt: die Startzeit des Teils in der neuen Zeitachse.
    """
    d = ensure_session_dir(session_uuid)
    (d / "accel" / f"{index}.bin").write_bytes(raw)
    if t0_ms is not None:
        (d / "accel" / f"{index}.t0").write_text(str(int(t0_ms)))
    if t1_ms is not None:
        (d / "accel" / f"{index}.t1").write_text(str(int(t1_ms)))
    return len(raw) // 2 // 3


def load_accel_t1(session_uuid: str) -> dict[int, int]:
    """Chunk-Index -> Ende in ms (Ankunft des letzten Pakets), nur wo die Uhr es schickt (Garmin ab
    1.0.92) bzw. beim Zusammenfuehren von Sessions mit Luecken. Sonst leer."""
    d = session_dir(session_uuid) / "accel"
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.t1"):
        try:
            out[int(f.stem)] = int(f.read_text().strip())
        except (ValueError, OSError):
            continue
    return out


def load_accel_t0(session_uuid: str) -> dict[int, int]:
    """Chunk-Index -> Startzeit in ms, soweit die Uhr sie mitgeschickt hat. Grundlage fuer eine
    EXAKTE Accel-Zeitachse statt der geschaetzten Rate — siehe Kommentar in save_accel_chunk.

    Leer bei: Altbestand, FIT-Import (save_accel_raw legt kein Sidecar an) und Zepp (kein Accel).
    NICHT mehr leer bei Garmin — das sendet t0_ms seit 1.0.71/72 (der frühere Hinweis hier war
    veraltet; Stand 2026-08-10 haben 222 Sessions Sidecars, davon 115 garmin)."""
    d = session_dir(session_uuid) / "accel"
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.t0"):
        try:
            out[int(f.stem)] = int(f.read_text().strip())
        except (ValueError, OSError):
            continue
    return out


def load_gyro(session_uuid: str) -> np.ndarray:
    """Alle Gyro-Chunks zu einem (N, 3) int16-Array (raw, ungeskaliert). Leer = kein Kreisel."""
    d = session_dir(session_uuid) / "gyro"
    if not d.exists():
        return np.empty((0, 3), dtype=np.int16)
    parts = [np.frombuffer(f.read_bytes(), dtype="<i2")
             for f in sorted(d.glob("*.bin"), key=lambda p: int(p.stem))]
    if not parts:
        return np.empty((0, 3), dtype=np.int16)
    flat = np.concatenate(parts)
    n = (flat.size // 3) * 3
    return flat[:n].reshape(-1, 3)


def load_gyro_t0(session_uuid: str) -> dict[int, int]:
    """Chunk-Index -> Startzeit in ms fuer den Gyro-Kanal (wie `load_accel_t0`)."""
    d = session_dir(session_uuid) / "gyro"
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.t0"):
        try:
            out[int(f.stem)] = int(f.read_text().strip())
        except (ValueError, OSError):
            continue
    return out


def chunk_laengen(session_uuid: str, kind: str) -> dict[int, int]:
    """Chunk-Index -> Zahl der Samples. Zusammen mit den `.t0`-Sidecars ergibt das eine EXAKTE
    Zeitachse je Kanal — noetig, weil Accel und Gyro auf Android verschieden schnell laufen
    (Pixel 7a: 120,5 gegen 60,3 Hz, beide bei angeforderten 50)."""
    d = session_dir(session_uuid) / kind
    if not d.exists():
        return {}
    out: dict[int, int] = {}
    for f in d.glob("*.bin"):
        try:
            out[int(f.stem)] = f.stat().st_size // 2 // 3
        except (ValueError, OSError):
            continue
    return out


def save_foil_status(session_uuid: str, foil_status: list) -> None:
    """Optionale Ground-Truth (foil_status je gps-Sample) für späteres Training."""
    d = ensure_session_dir(session_uuid)
    (d / "foil_status.json").write_text(json.dumps(foil_status))


def save_uhr_takt(session_uuid: str, takt: list) -> None:
    """Takt laut Uhr ([ms ab Start, 1/min], fitimport `uhr_takt`) — nur Anzeige, nicht Analyse (16.11.2026)."""
    d = ensure_session_dir(session_uuid)
    (d / "uhr_takt.json").write_text(json.dumps(takt))


def load_uhr_takt(session_uuid: str) -> list | None:
    f = session_dir(session_uuid) / "uhr_takt.json"
    try:
        return json.loads(f.read_text()) if f.exists() else None
    except ValueError:
        return None


def save_hoehe(session_uuid: str, hoehe: list) -> None:
    """Hoehe [ms ab Start, Meter] aus der Datei (fitimport `hoehe`, 05.12.2026) — die GPS-Reihe hat keine Hoehe."""
    d = ensure_session_dir(session_uuid)
    (d / "hoehe.json").write_text(json.dumps(hoehe))


def load_hoehe(session_uuid: str) -> list | None:
    f = session_dir(session_uuid) / "hoehe.json"
    try:
        return json.loads(f.read_text()) if f.exists() else None
    except ValueError:
        return None


def load_foil_status(session_uuid: str) -> list | None:
    f = session_dir(session_uuid) / "foil_status.json"
    return json.loads(f.read_text()) if f.exists() else None


def load_gps(session_uuid: str, roh: bool = False) -> list:
    """Alle GPS-Chunks in Index-Reihenfolge zu einer flachen Sample-Liste.

    Standard: fehlendes Tempo aufgefuellt (s. `tempo_auffuellen`). `roh=True` liefert die Datei
    unveraendert — fuer alles, was die Punkte wieder WEGSCHREIBT (Zusammenfuehren)."""
    gps_dir = session_dir(session_uuid) / "gps"
    if not gps_dir.exists():
        return []
    out: list = []
    for f in sorted(gps_dir.glob("*.json"), key=lambda p: int(p.stem)):
        out.extend(json.loads(f.read_text()))
    if roh:
        return out
    # Kurz eingefrorenes GPS reparieren (17.11.2026, gebaut 13.11., analysis.gps.eingefroren_reparieren): HIER, damit alle
    # Rechnungen dieselbe Zeitachse sehen — Erkennung v2, v3-Merkmale, Pumps, Spots, Anzeige. Vorher war sie nur probeweise
    # in v2 eingehaengt, v3 vermass dann aus der unreparierten Spur (Min-Tempo 0,0). VOR dem Auffuellen: das ersetzt die
    # Doppler-Nullen, an denen die Reparatur den eingefrorenen Abschnitt erkennt. Zur Laufzeit ueber das Modul aufgerufen,
    # damit Regressionen sie abschalten koennen (scripts/v3/regression-eingefroren.py).
    from .analysis import gps as _G
    # GPS-Buendel mit Zustellzeit entzerren (18.11.2026, analysis.gps.buendel_verteilen) — vor allem anderen, weil
    # alles Weitere die Zeitachse braucht.
    out, _ = _G.buendel_verteilen(out)
    out, _ = _G.eingefroren_reparieren(out)
    return tempo_auffuellen(out)


# Auffuellen nur aus einer GERADEN, plausiblen Bewegung ueber ±2 Punkte (4 s). Ein Schritt von
# Punkt zu Punkt reicht nicht: beim Einrasten des Empfaengers springen die Positionen hin und her
# (Session A: 21 / 7,5 / 13 / 15 m/s im Stand) — das Tempo 0 der Uhr ist dort richtig. (Fall 2026-10-16-c)
# Beide Grenzen entscheiden nur „Luecke oder Stillstand", NICHT „Lauf oder nicht": das tun danach
# wie immer Profil-Empfindlichkeit (Einstieg ab 2,2 m/s) und Grenzen je Sportart. Oben deshalb
# keine Pumpfoil-Grenze (Wing/Kite fahren bis 70 km/h), sondern dieselbe Glitch-Grenze wie
# `analysis.gps.GLITCH_SPEED_MPS` (Jan, 16.10.2026).
TEMPO_LUECKE_MPS = 1.0       # darunter: Stand/Treiben, die 0 bleibt
TEMPO_FUELL_MAX_MPS = 90.0 / 3.6
TEMPO_GERADE_MIN = 0.8      # Luftlinie / gefahrener Weg ueber das Fenster
TEMPO_FENSTER = 2


def _meter(p, q) -> float:
    dy = (float(q[1]) - float(p[1])) * 111320.0
    dx = (float(q[2]) - float(p[2])) * 111320.0 * math.cos(math.radians(float(q[1])))
    return math.hypot(dx, dy)


def _tempo_aus_spur(samples: list, i: int) -> float | None:
    """Tempo um Punkt i aus der Spur ±TEMPO_FENSTER — nur, wenn sie gerade und plausibel ist."""
    lo, hi = max(0, i - TEMPO_FENSTER), min(len(samples) - 1, i + TEMPO_FENSTER)
    pts = samples[lo:hi + 1]
    if len(pts) < 3:
        return None
    try:
        if any(len(q) < 3 or q[1] is None or q[2] is None for q in pts):
            return None
        weg = sum(_meter(pts[k - 1], pts[k]) for k in range(1, len(pts)))
        luft = _meter(pts[0], pts[-1])
        dt = (float(pts[-1][0]) - float(pts[0][0])) / 1000.0
    except (TypeError, ValueError):
        return None
    if dt <= 0 or weg <= 0 or luft / weg < TEMPO_GERADE_MIN:
        return None
    v = luft / dt
    return v if TEMPO_LUECKE_MPS <= v <= TEMPO_FUELL_MAX_MPS else None


def tempo_auffuellen(samples: list) -> list:
    """Fehlendes Uhr-Tempo (Feld 4) aus der Spur ersetzen. Die Datei bleibt unberuehrt.

    Das Tempo der Uhr ist Doppler-Tempo vom GPS-Chip und genauer als Positionen — es bleibt die
    Quelle, auf der auch die Modelle trainiert sind. Ersetzt wird nur, was KEINE Messung ist:
    0 oder negativ (Wear ab 1.2.42: -1 = „kein Tempo"; aeltere Fassungen schrieben dafuer 0),
    und auch das nur bei gerader, plausibler Bewegung (s. `_tempo_aus_spur`). Sonst wird
    negativ zu 0 — genau das, was die Erkennung von aelteren Fassungen kennt.
    Befund 16.10.2026 (Session A, Xiaomi Watch 2 Pro, Wear 1.2.41): in 37 % der Fahrsekunden Tempo 0 (Fall 2026-10-16-d)
    bei sauberer Spur. Die Erkennung teilte zwei Laeufe mittendrin, Startpunkte lagen im Wasser,
    die Tempo-Faerbung zeigte Nullen. Mit Auffuellen: 7 statt 8 Laeufe, wie die Startzaehlung."""
    out = samples
    for i, r in enumerate(samples):
        if len(r) < 4 or r[3] is None or isinstance(r[3], bool):
            continue
        try:
            v_uhr = float(r[3])
        except (TypeError, ValueError):
            continue
        if v_uhr > 0:
            continue
        v = _tempo_aus_spur(samples, i)
        if v is not None:
            neu = round(v, 3)
        elif v_uhr < 0:
            neu = 0.0
        else:
            continue
        if out is samples:
            out = list(samples)
        out[i] = list(r[:3]) + [neu] + list(r[4:])
    return out


def gps_last_ms(session_uuid: str) -> int | None:
    """Letzter GPS-Zeitstempel (ms ab Start) — billig: liest NUR den letzten Chunk.
    Für die Endzeit-Anzeige in Listen (ohne die ganze GPS-Spur zu laden)."""
    return _letzter_ms(session_uuid, "gps")


def hr_last_ms(session_uuid: str) -> int | None:
    """Letzter Zeitstempel des Puls-Kanals `hr` (Sessions OHNE GPS, s. save_hr_chunk)."""
    return _letzter_ms(session_uuid, "hr")


def _letzter_ms(session_uuid: str, art: str) -> int | None:
    gps_dir = session_dir(session_uuid) / art
    if not gps_dir.exists():
        return None
    files = sorted(gps_dir.glob("*.json"), key=lambda p: int(p.stem))
    if not files:
        return None
    try:
        data = json.loads(files[-1].read_text())
    except (ValueError, OSError):
        return None
    if not data or not isinstance(data[-1], (list, tuple)) or not data[-1]:
        return None
    try:
        return int(data[-1][0])
    except (TypeError, ValueError):
        return None


def load_accel(session_uuid: str) -> np.ndarray:
    """Alle Accel-Chunks zu einem (N, 3) int16-Array (raw, ungeskaliert)."""
    accel_dir = session_dir(session_uuid) / "accel"
    if not accel_dir.exists():
        return np.empty((0, 3), dtype=np.int16)
    parts = []
    for f in sorted(accel_dir.glob("*.bin"), key=lambda p: int(p.stem)):
        parts.append(np.frombuffer(f.read_bytes(), dtype="<i2"))
    if not parts:
        return np.empty((0, 3), dtype=np.int16)
    flat = np.concatenate(parts)
    n = (flat.size // 3) * 3
    return flat[:n].reshape(-1, 3)
