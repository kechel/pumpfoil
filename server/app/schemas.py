"""Pydantic-Schemas für Request/Response."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, computed_field, field_validator


# --- Auth ---
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str | None = None
    language: str | None = None


class ProfileIn(BaseModel):
    display_name: str | None = None
    language: str | None = None
    foil_sensitivity: str | None = None   # normal|light|attempts (persönliche Erkennungs-Empfindlichkeit)
    pump_unit: str | None = None          # hz|ppm — Anzeige-Einheit der Pump-Kadenz (nur Darstellung)
    show_online: bool | None = None       # gruener Online-Punkt am Profilbild sichtbar (Standard an)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class AgeRangeIn(BaseModel):
    # Von der iOS-App aus der Declared Age Range API gemeldet: social_allowed = Nutzer ist
    # alt genug (>=13); age_bracket zur Doku (under13|13-15|16-17|18+|undisclosed).
    social_allowed: bool
    age_bracket: str | None = None


class ProfileOut(BaseModel):
    # Eigene Nutzer-ID. Gebraucht fuer den Link auf die eigene Foiler-Seite (/foiler/<id>) —
    # ein Endpunkt „/foiler/me" waere daran gescheitert, dass der Pfadparameter ein int ist.
    id: int = 0
    email: EmailStr
    display_name: str | None = None
    avatar_url: str | None = None
    is_admin: bool = False
    language: str = "en"

    @computed_field   # type: ignore[prop-decorator]
    @property
    def chat_photos(self) -> bool:
        """Darf dieses Konto Bilder an Chat-Nachrichten haengen? Admins immer, sonst nur mit dem
        globalen Schalter `CHAT_PHOTOS_ALL` (app/schalter.py). Die Clients fragen DIESES Feld ab,
        nicht `is_admin` — so legt Jan den Schalter um, ohne dass eine App neu raus muss."""
        from .schalter import chat_fotos_fuer_alle
        return bool(self.is_admin) or chat_fotos_fuer_alle()
    beta: bool = False   # Beta-Features (z. B. Polar-BLE-Recorder) nur für Allowlist-User
    foil_sensitivity: str = "normal"   # persönliche Erkennungs-Empfindlichkeit (normal|light|attempts)
    pump_unit: str = "hz"              # Anzeige-Einheit der Pump-Kadenz: hz|ppm (nur Darstellung)
    show_online: bool = True           # gruener Online-Punkt fuer andere sichtbar (Profil-Schalter)
    social_allowed: bool = True   # UGC/Feed/Chat freigegeben (false = unter 13, Apple-Vorgabe)
    # Soll dieses Konto zum Einrichtungs-Assistenten (/onboarding) geleitet werden? Die Regel
    # steht NUR im Server (api/settings.onboarding_faellig) — der Client soll sie nicht
    # nachbauen, sonst laufen zwei Fassungen auseinander und eine davon erwischt irgendwann
    # Konten, die seit Wochen fahren. Heute immer false: die Weiche ist aus (kein Stichtag).
    onboarding_due: bool = False
    # Wie viele eigene Sessions warten auf Zuordnung (docs/sport-classification.md)? Die Startseite
    # zeigt darauf einen Hinweis — ein Push allein genügt nicht: wer Push aus hat, würde nie erfahren,
    # dass seine Session aus den Auswertungen gefallen ist.
    needs_classification: int = 0
    # Neueste betroffene Session — damit der Hinweis auf der Startseite DIREKT dorthin verlinkt
    # statt in eine Liste, in der man dann sucht.
    needs_classification_id: int | None = None
    # Eigene Aufnahmen, die NICHT als Pumpfoilen gezaehlt wurden und noch niemandem zugeordnet
    # sind. Ohne Hinweis verschwinden sie stillschweigend in den „Aussortiert"-Tab — ein Nutzer
    # suchte am 05.08. selbst danach und fand sie nur, weil er gefragt hat. Die Zuordnung ist der
    # Ausweg: einmal die Sportart setzen, dann erscheint die Aufnahme in ihrer Kategorie.
    sorted_out: int = 0
    # Davon aus den letzten 7 Tagen. NUR diese heben den „Aussortiert"-Tab hervor: alte Aussortierte
    # sind kein Anlass mehr anzustupsen, und so verfaellt die Hervorhebung ohne Wegklicken.
    sorted_out_new: int = 0


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Pairing / Devices ---
class PairingCodeOut(BaseModel):
    code: str
    expires_at: datetime


class PairIn(BaseModel):
    code: str
    label: str | None = None


class DeviceTokenOut(BaseModel):
    device_token: str
    user_id: int


# --- Reverse-Pairing (Uhr zeigt Code, Web löst ihn ein) ---
class PairInitIn(BaseModel):
    # Optional: die Uhr meldet ihre Plattform/Label -> beim Claim übernommen (sonst „Garmin").
    label: str | None = None
    platform: str | None = None


class PairInitOut(BaseModel):
    code: str            # auf der Uhr anzeigen
    claim_token: str     # Uhr pollt damit
    expires_at: datetime


class PairClaimIn(BaseModel):
    code: str
    label: str | None = None


class PairPollOut(BaseModel):
    device_token: str | None = None   # null bis der Web-Nutzer den Code eingelöst hat


# --- Ingest ---
class SessionStartIn(BaseModel):
    # nur unbedenkliche Zeichen — fließt in den Ablage-Pfad ein (kein Path-Traversal)
    session_uuid: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    started_at: datetime
    sport: str = "pumpfoil"

    @field_validator("session_uuid")
    @classmethod
    def _kein_systemordner(cls, v: str) -> str:
        from .storage import uuid_erlaubt   # Systemordner in data_dir (R2-G1)
        if not uuid_erlaubt(v):
            raise ValueError("invalid session_uuid")
        return v
    gps_hz: int = 1
    accel_hz: int = 25
    accel_scale: int = 2048
    foil_id: int | None = None   # auf der Uhr für diese Session gewähltes Foil (Override)
    # Auf der Uhr gewaehlte Sportart (19.10.2026, Stand-Buch: sport_auf_uhr). None = nicht gewaehlt
    # -> Standard-Sportart des Profils wie bisher.
    sport_class: str | None = None
    # Suunto: Sportmodus der Uhr (Activity ID der UHR, nicht der Cloud), von der Handy-Bruecke aus
    # Paket 0x07 in meta.json geschrieben (19.10.2026). Server ordnet ihn per Nutzer-Einstellung zu.
    suunto_aktivitaet: int | None = None
    placement: str | None = None  # "phone" = Handy-Recorder (Tasche/Hüfte); sonst Uhr am Handgelenk
    device_model: str | None = None  # Modell + OS (z. B. "Pixel 7 · Android 14") — nur zur Fehlersuche
    expected_chunks: int | None = None  # erwartete Gesamt-Chunk-Zahl (gps+accel) für Upload-Fortschritt
    # Eigene App-Version (z. B. "1.1.19"). Optional: Uhren melden sie schon beim Config-Abruf, der
    # Server fällt darauf zurück. Zeichen bewusst eng begrenzt (fließt in Anzeigen/Filter).
    app_version: str | None = Field(default=None, pattern=r"^[0-9A-Za-z.+-]{1,20}$")
    # Die Uhr speichert nur um bewegte Abschnitte herum (Speicher-Sparen, Garmin ab 1.0.92) und
    # laesst dazwischen ABSICHTLICH Luecken -> Zeitachse ohne Dehnen ueber die Luecke
    # (analysis/timebase.py). Fehlt = False = Verhalten wie bisher.
    accel_luecken: bool = False
    # Die Uhr hat eigene Bloecke absichtlich weggelassen bzw. ausgeduennt (Datenwege, devices._datenwege): die volle
    # Aufnahme kommt als FIT ueber Garmin Connect, und die wird dann zur Datenquelle dieser Fahrt (api/garmin.py).
    duenn: bool = False
    # Fassung der Zeitachse (Garmin ab 1.0.106): 2 = ms ueber System.getTimer(), Accel-t0 = erste Probe des Pakets.
    # Fehlt = Garmin bis 1.0.105: GPS/Accel in ganzen Sekunden, Accel-t0 = Rueckrufzeit, also ~1,5 s zu spaet gegen
    # das GPS (Messung 28.11.2026, docs/DATA-PIPELINE.md). Eine spaetere Bestandskorrektur darf nur ohne `zeit_v` greifen.
    zeit_v: int | None = Field(default=None, ge=1, le=99)


class SessionStartOut(BaseModel):
    session_id: int
    received_chunks: list[int]


CHUNK_MAX_ZEICHEN = 8_000_000   # base64 von ~6 MB Rohdaten
CHUNK_MAX_PUNKTE = 200_000      # GPS-Punkte je Block (1 Hz: > 2 Tage)


class ChunkIn(BaseModel):
    index: int
    kind: str  # "gps" | "accel" | "gyro" | "mag" | "hr"
    encoding: str  # "json" | "int16-b64"
    # Startzeit des Chunks in ms seit Session-Start. None = Client sendet es nicht (Garmin bis
    # 1.0.70) -> es wird KEIN .t0-Sidecar geschrieben. Der fruehere Default 0 hat Sidecars mit
    # Wert 0 fuer alle Nicht-Sender erzeugt und damit die exakte Zeitachse (timebase.py,
    # exact_chunks) fuer den gesamten Bestand unbrauchbar gemacht.
    t0_ms: int | None = None
    # Ankunft des LETZTEN Pakets im Chunk (ms seit Session-Start), nur Accel, Garmin ab 1.0.92.
    # Mit Speicher-Sparen folgt auf einen Chunk oft eine Luecke — t1 sagt, wo er wirklich endet
    # (analysis/timebase.py), statt es aus dem Abstand zum naechsten Chunk zu raten.
    t1_ms: int | None = None
    count: int = 0
    data: object  # list (gps) oder str (accel-base64)

    @field_validator("data")
    @classmethod
    def _groesse(cls, v):
        # S-026: echte Bloecke sind hoechstens ~1,5 MB; das hier ist das Fuenffache.
        if isinstance(v, str) and len(v) > CHUNK_MAX_ZEICHEN:
            raise ValueError("Chunk zu gross")
        if isinstance(v, list) and len(v) > CHUNK_MAX_PUNKTE:
            raise ValueError("Chunk zu gross")
        return v


class ChunkOut(BaseModel):
    ok: bool
    index: int


class ChunksIn(BaseModel):
    """Sammel-Upload (seit 29.09.2026): dieselben Chunks wie einzeln, nur in einer Anfrage."""
    chunks: list[ChunkIn]


class ChunksOut(BaseModel):
    ok: bool                       # False, sobald ein Chunk abgelehnt wurde
    received: list[int]            # gespeichert -> darf die Uhr verwerfen
    failed: list[dict] = []        # {index, kind, error}


class SessionCompleteIn(BaseModel):
    ended_at: datetime | None = None
    total_chunks: int | None = None
    # Pausen der Aufnahme: [[t_session_ms, dauer_ms], …]. Die Sample-Zeitachse laeuft in AKTIVER
    # Zeit weiter (die Uhr zieht Pausen ab), damit sie lueckenlos bleibt — erst damit laesst sich
    # daraus wieder eine Uhrzeit machen. Nur der Garmin-Recorder kann pausieren.
    pauses: list[list[int]] | None = None
    # Puls-Diagnose (optional, seit 15.09.2026): wie viele Pulswerte der Recorder waehrend der
    # Aufnahme wirklich bekommen hat, und wie. "active" = Messung aktiv angefordert und
    # geliefert · "passive" = nur mitgelesen · "none" = gar nichts. Ohne diese Angaben ist ein
    # Puls-Ausfall von aussen nicht von „Nutzer traegt die Uhr locker" zu unterscheiden.
    hr_samples: int | None = None
    hr_source: str | None = None
    # Messweg (Wear ab 1.2.40, 07.10.2026): {"gps": "hs"|"lm", "gps_neu": n, "gps_wechsel": grund,
    # "accel": "batch"|"normal"} — woher das GPS kam, wie oft es neu angefordert werden musste und
    # wie die Beschleunigung lief. Ohne das ist ein GPS-Abbruch wie bei Fahrer A nur zu erraten. (Fall 2026-10-07-h)
    messweg: dict | None = None
    # Tanz-Abschnitte der Tanz-App (watch-dance/Tanz.mc, 21.10.2026), nur bei sport == "dance":
    # [[start_ms, ende_ms, vorschlag, gewaehlt, quelle, tempo, dreh], …] — s. app/tanz.py.
    tanz: list | None = None
    # Rhythmus/Merkmale je 10-s-Fenster, gepackt (Tanz.mc _packen): {"t0": ms, "w": [zahl, ...]}
    tanz_fenster: dict | None = None
    # GPS-Fixe der Tanz-App (alle 30 min, [[t_ms, lat, lon, genauigkeit], …]) — nur Tabelle tanz_orte.
    tanz_orte: list | None = None


# --- Sessions / Analysis ---
class AnalysisOut(BaseModel):
    algo_version: str
    total_distance_m: float | None = None
    foiling_distance_m: float | None = None
    foiling_time_s: float | None = None
    max_speed_mps: float | None = None
    pump_count: int | None = None
    avg_cadence_hz: float | None = None
    metrics: dict | None = None
    track_geojson: dict | None = None
    segments: list[dict] | None = None
    accel_windows: list[dict] | None = None
    # Zahl der Startversuche (lockeres attempts-Preset, reines GPS: >= 2 s ueber ~8 km/h).
    # Nur die ANZAHL, nicht die Distanzen — die Detailansicht zeigt "Laeufe/Starts".
    # None = keine Versuchsdaten (dann zeigt die Kachel wie bisher nur die Laeufe).
    start_attempts: int | None = None
    # Laeufe und laengster Lauf. Standen bis 18.09.2026 NICHT hier — und weil der Teilen-Dialog
    # seine Kachel-Auswahl aus genau diesem Objekt ableitet, waren „Laeufe" und „laengster Lauf"
    # in KEINEM Client waehlbar: die PWA prueft `a.num_runs > 0`, das war immer `undefined > 0`,
    # also false; Android hatte die beiden daraufhin fest auf false gesetzt. Das PNG kann sie
    # laengst (`sharecard.py`, Zeilen „runs"/„longest"), die Spalten liegen im AnalysisResult.
    # Jan, 18.09.2026: „na dann bitte nachziehen, das ist doch quatsch."
    num_runs: int | None = None
    best_distance_m: float | None = None
    # Zusatzzahlen je Sportart (19.10.2026, app/sportzahlen.py): Fahrten (Wind, Pause <= 5 min),
    # Fahrzeit in Bewegung, Tempo ueber die ganze Fahrt, On-Foil-Anteil. Nur Detailansicht, nur
    # Wind/Motor; sonst None. Aeltere Apps ignorieren das Feld.
    sport_zahlen: dict | None = None
    # Fliegende Sprints (11.11.2026): je Kennzahl bester Wert (m/s), Lauf und Lage des Fensters (Session-ms) —
    # fuer die Hervorhebung, wenn man aus einer Sprint-Bestenliste kommt. Nur zu den normalen Laeufen (nicht bei
    # Empfindlichkeits-Presets, deren Laufnummern andere sind).
    sprints: dict | None = None


class SessionOut(BaseModel):
    id: int
    session_uuid: str
    sport: str
    started_at: datetime
    ended_at: datetime | None
    status: str
    trim_start_ms: int | None = None
    trim_end_ms: int | None = None
    # Laenge der SAMPLE-Achse in Session-ms (aktive Zeit). NICHT `ended_at - started_at`
    # ausrechnen: mit Pausen ist das die Wanduhr-Spanne und damit laenger. Alles, was in
    # Session-Koordinaten arbeitet (Zuschneiden, Ausschluss-Fenster), braucht DIESEN Wert.
    duration_ms: int | None = None
    # Pausen als [[t_session_ms, dauer_ms], …] (leer = keine bekannt). Damit rechnen Clients
    # Session-ms in eine Uhrzeit um: `started_at + t + Summe der Pausen, die vor t begannen`.
    # Fuer Laeufe gibt es das fertig als `t_start_clock_ms` je Segment.
    pause_windows: list[list[int]] = []
    app_version: str | None = None   # Version, mit der aufgenommen wurde (Fehlersuche)
    # "board" = Handy war am Brett befestigt -> Lage-Auswertung (Pitch/Roll/Gierrate) moeglich.
    # "phone" = am Koerper, misst den Fahrer. None = Uhr oder unbekannt.
    placement: str | None = None
    # "auto" = von der Analyse als „am Brett" erkannt, "nutzer" = vom Besitzer gesetzt, None = nie.
    placement_quelle: str | None = None
    # Aussortierte Läufe als Zeitfenster [[start_ms, end_ms], …] (ms ab Session-Start).
    # Betrifft NUR die Auswertung — die Rohdaten bleiben, jederzeit umkehrbar.
    excluded_ranges: list[list[int]] = []
    # Zurückgeholte Fremdkraft-Läufe (Erkennung v2): Zeitfenster in Session-ms. Die UI zeigt
    # dafür „wieder abtrennen" an; die VORSCHLÄGE selbst stehen in analysis.metrics["fremdkraft_laeufe"].
    fremdkraft_keep: list[list[int]] = []
    data_version: int | None = None   # epoch(s) „zuletzt geändert" — App-Caching (additiv)
    owned: bool = True   # gehört die Session dem aktuellen Nutzer? (Community = read-only)
    owner_name: str | None = None  # Anzeigename des Besitzers (für Community-Ansicht)
    owner_avatar_url: str | None = None  # Profilbild des Besitzers
    # Nutzer-ID des Besitzers — nur damit das Profilbild in der Detailansicht auf seine
    # Foiler-Seite verlinken kann (/foiler/<id>). Im OEFFENTLICHEN Teilen-Payload wird das
    # Feld bewusst geleert: die Foiler-Seite verlangt eine Anmeldung, der Link liefe ins Leere.
    owner_id: int | None = None
    merged_count: int = 0  # >0 = aus so vielen Sessions zusammengeführt (auflösbar)
    split_from: int | None = None  # Teil einer geteilten Session (auflösbar), s. app/split.py
    split_teile: list[int] = []    # alle Teile dieser Teilung, zeitlich sortiert (Links zwischen den Teilen)
    # Garmin Connect + eigene Aufnahme derselben Fahrt (09.12.2026, app/garmin_teilbar.py): {"garmin": id, "app": id,
    # "netz": "app"|"garmin" (welche Fassung im Netz zaehlt), "aktiv": angezeigte Fassung, "unterschied": bool}. Nur wenn
    # es beide gibt; ?quelle=app liefert die Auswertung der eigenen Aufnahme.
    garmin_varianten: dict | None = None
    # Alle Aufnahmen dieser Fahrt (09.12.2026, Jan: „ganz unten … ein hinweis wenn es mehrere aufnahmen gibt, welche es
    # gibt und welche angezeigt wird gerade"): [{id, art, quelle, geraet, angezeigt, netz}], nur bei mehr als einer.
    aufnahmen: list[dict] | None = None
    place_name: str | None = None  # Spot-Name (Ufer-Venue bevorzugt, sonst Gewässer)
    place_water: str | None = None  # Gewässername als Zusatz-Label (wenn place_name ein Ufer-Venue ist)
    spot_id: int | None = None      # Spot-Cluster-ID (additiv; künftige Clients gruppieren darüber)
    # „Ort verbergen" (25.09.2026): wahr = place_name/Spur zeigen Point Nemo statt des echten
    # Orts. Die Oberflaeche haengt daran das Abzeichen „Position verborgen".
    ort_verborgen: bool = False
    # „Uhrzeit verbergen" (17.11.2026): wahr = started_at/ended_at sind auf 12:00 Ortszeit des Tages geschoben, die
    # Oberflaeche zeigt nur das Datum (und Laufzeiten relativ). Nur fuer andere als den Besitzer.
    zeit_verborgen: bool = False
    # Der EIGENE Zustand dieser Aufnahme: None = folgt dem Profil, "show", "hide". Nur fuer den
    # Besitzer interessant (er stellt ihn dort um), aber unschaedlich fuer alle.
    ort_sichtbarkeit: str | None = None
    # Menschliche Sportart-Klassifikation (docs/sport-classification.md). `sport` oben ist der
    # Aktivitätstyp AUS DER AUFNAHME — etwas anderes.
    sport_class: str | None = None          # pumpfoil (Default) | wingfoil | foildrive | …
    # Anzeige-Profil der Sportart (app/sportprofil.py, 19.10.2026): Kartenmodus, Hauptzahl, Pump-Zahlen.
    # Zusaetzlich — aeltere Apps ignorieren es und zeigen wie bisher.
    sport_profil: dict | None = None
    # Hinweis „sieht nach Wind aus" (19.10.2026): nur fuer den Besitzer, nur Einzelansicht. {sportarten:
    # [vorgeschlagene Wind-Sportarten, beste zuerst], regel: Merkmale der Sportart-Regel} oder None.
    wind_vorschlag: dict | None = None
    perf_frist: str | None = None            # None | zu_spaet | ausnahme (app/perf_frist.py, zaehlt nicht im Performance-Board)
    data_quality: str | None = None         # ok | false_data | duplicate | test
    sport_source: str | None = None         # default | auto | owner | admin
    needs_classification: bool = False      # 2 Melder, noch nicht zugeordnet -> in keiner Auswertung
    # Begründung der automatischen Erkennung, nur für Besitzer/Admin: {hinweis, grund, merkmale}.
    # Der Hinweis-Schlüssel steuert den Text in der App, `grund` ist die Klartext-Begründung.
    sport_auto: dict | None = None
    flag_count: int = 0                     # nur für Besitzer/Admin sichtbar (Melder bleiben anonym)
    appeal_text: str | None = None           # Widerspruch des Besitzers (Besitzer/Admin)
    tz: str | None = None           # IANA-Zeitzone des Spots — Uhrzeiten in Spot-Ortszeit anzeigen
    device_label: str | None = None  # Uhr-/Geräte-Bezeichnung der Aufnahme (nur Detailansicht)
    # Eigene Liste: Rueckfrage an der Bewertung (Back to rider) -> Hinweis 'Bitte neu bewerten'.
    neu_bewerten: bool | None = None
    device_model: str | None = None  # Aufnahme-Gerät (Modell + OS) — nur Detailansicht, additiv
    # Kam ein Kreisel mit? Nur die Handy-Recorder liefern einen — Uhren nicht. Gate für die
    # Lage-Ansicht: ohne Kreisel gäbe es dort nur eine verrauschte Neigung und gar kein Gieren.
    has_gyro: bool | None = None
    # Montage-Drehung des Handys auf dem Brett (0/90/180/270), s. models.Session.
    attitude_rot_deg: int | None = None
    share_token: str | None = None    # öffentlicher Teilen-Token (nur dem Besitzer geliefert)
    share_gueltig_bis: datetime | None = None
    # Events, fuer die die Session zaehlt (16.11.2026): [{id, titel, team_slug, global, kategorien, laeufe_ms, plaetze}].
    events: list[dict] | None = None   # Ablauf des Teilen-Links (nur Besitzer; None = dauerhaft/keiner)
    caption: str | None = None  # eigene Beschriftung des Besitzers
    youtube_url: str | None = None  # Legacy-Spiegel: erstes YOUTUBE-Video (alle Clients)
    video_url: str | None = None    # erstes Video jeder Plattform (nur anzeige-fähige Clients)
    thumb_url: str | None = None  # Vorschaubild (neuestes Foto der Session)
    photo_count: int = 0
    like_count: int = 0
    liked: bool = False
    comment_count: int = 0  # sichtbare Kommentare (app/kommentare.py, 02.11.2026)
    comments_off: bool = False  # Inhaber hat Kommentare abgeschaltet (nur in der Detailansicht gesetzt)
    track_preview: str | None = None  # Mini-Track (normalisierte Polylinien als JSON)
    foil_id: int | None = None  # explizit gesetztes Foil dieser Session
    foil: dict | None = None  # aufgelöstes Foil (Session-Foil oder Nutzer-Standard) für Anzeige
    setup: dict | None = None  # aufgelöstes restliches Setup (Stab/Mast/Shim/Board) für Anzeige
    # Fahrergewicht des BESITZERS (kg) — die theoretische Leistung haengt quadratisch davon ab.
    # Ohne diese Zahl rechnete jeder Betrachter mit seinem EIGENEN Gewicht, und der oeffentliche
    # Teilen-Link (kein Login) mit dem Standardwert 95 kg: dieselbe Session zeigte 227 W bzw.
    # 243 W (Meldung 27.08.). Bewusst nur in der Einzel-Session-Ausgabe, nicht in Listen — dort
    # gibt es keine Leistungsanzeige. Jans Entscheidung 27.08.: „nutze das Gewicht des Besitzers".
    owner_weight_kg: int | None = None
    transfer_to: str | None = None  # offene Übertragung: Anzeigename des Empfängers (nur eigene Liste)
    upload_received: int | None = None  # empfangene Chunks (nur im Zwischenzustand recording/live)
    upload_total: int | None = None     # erwartete Chunks gesamt -> Upload-Fortschritt
    analysis: AnalysisOut | None = None


class TrimIn(BaseModel):
    trim_start_ms: int | None = None
    trim_end_ms: int | None = None


class ExcludeRunIn(BaseModel):
    # Zwei Wege, genau einer muss gesetzt sein:
    # a) Lauf-NUMMER (0-basiert, Index in der Lauf-Tabelle). Der Server schlägt daraus das
    #    Zeitfenster im gespeicherten Ergebnis nach und speichert das FENSTER — nie den Index.
    # b) freies Zeitfenster [start_ms, end_ms] (ms ab Session-Start, gleiche Basis wie trim_*).
    #    Nötig, weil der zu entfernende Teil KEIN Lauf sein muss: eine Autofahrt zwischen zwei
    #    Spots wird vom Detektor (Ø-/Max-Grenze) gar nicht als Lauf gezählt, verfälscht aber
    #    weiterhin Gesamtstrecke, Höchstgeschwindigkeit und Karte. Ohne diesen Weg gäbe es für
    #    genau den Fall, für den das Aussortieren gebaut wurde, keinen Griff.
    run_index: int | None = None
    start_ms: int | None = None
    end_ms: int | None = None


class IncludeRangeIn(BaseModel):
    # Index in excluded_ranges (aus SessionOut) — dieses Fenster wieder aufnehmen.
    range_index: int


class SessionMetaIn(BaseModel):
    # Nur mitgeschickte Felder werden geändert. "" = leeren.
    caption: str | None = None
    # „Ort verbergen" fuer DIESE Aufnahme: "" = wie im Profil, "show" = zeigen, "hide" =
    # verbergen. Drei Zustaende mit Absicht — s. models.Session.ort_sichtbarkeit.
    ort_sichtbarkeit: str | None = None
    youtube_url: str | None = None
    # Foil dieser Session (Foil.id). null = zurück auf Standard-Foil des Nutzers.
    foil_id: int | None = None
    # Restliches Setup dieser Session; je null = zurück auf den Standard des Nutzers.
    stab_id: int | None = None
    mast_len_cm: int | None = None
    shim_deg: float | None = None
    board_id: int | None = None
    # Weitere Ausruestung dieser Session (Ausruestung.id, 28.11.2026); [] = keine. Fehlt = unveraendert.
    ausruestung_ids: list[int] | None = None
    # Fahrergewicht dieser Session (kg); null = zurueck auf das Profilgewicht.
    rider_weight_kg: int | None = None
    # Wo das Geraet waehrend der Aufnahme war: "board" = Handy am Board befestigt, "phone" =
    # am Koerper (Tasche/Huefte/Arm). Nur "board" macht die Lage-Auswertung sinnvoll — am
    # Koerper misst das Handy den Fahrer, nicht das Brett. **Nur Admins duerfen das setzen**
    # (Jan, 20.09.): die Auswertung dahinter ist roh, und solange sie das ist, soll sie
    # niemand versehentlich aufrufen. "" = zurueck auf unbekannt.
    placement: str | None = None
    attitude_rot_deg: int | None = None



class SessionVideoIn(BaseModel):
    youtube_url: str


# --- Labels ---
class LabelIn(BaseModel):
    t_start_ms: int
    t_end_ms: int
    label: str  # "pump" | "glide" | "not_foiling"


class LabelOut(LabelIn):
    id: int


class PumpTruthIn(BaseModel):
    times_ms: list[int]            # getappte Pump-Zeitpunkte (ms ab Session-Start)
    run_idx: int | None = None     # optional: pro Lauf getappt
    take: int | None = None        # Durchlauf-Nr.; None = nächster freier Take (anhängen)


# --- Rohdaten (für Labeling-/Chart-Ansicht) ---
class RawDataOut(BaseModel):
    gps_t_ms: list[int]
    gps_speed_mps: list[float | None]
    gps_lat: list[float | None] = []
    gps_lon: list[float | None] = []
    accel_hz_effective: float
    accel_t_ms: list[int]
    accel_mag_g: list[float]
    accel_band_g: list[float]
