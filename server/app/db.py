"""SQLAlchemy-Setup. Immer PostgreSQL (via DATABASE_URL, s. app/config.py)."""
from __future__ import annotations

from contextlib import contextmanager

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()

# Federation (Knoten, Lauf 10 19.11.2026): Pool per Umgebung einstellbar; ohne Eintrag die SQLAlchemy-Vorgabe (5+10).
import os as _os  # noqa: E402
engine = create_engine(settings.database_url, future=True, pool_pre_ping=True,
                       pool_size=int(_os.environ.get("DB_POOL_SIZE", "5")),
                       max_overflow=int(_os.environ.get("DB_MAX_OVERFLOW", "10")))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# Nur-Lese-Modus (app/nurlesen.py): Sitzungen schicken keine Aenderungen ab.
from . import nurlesen as _nurlesen  # noqa: E402
if _nurlesen.AKTIV:
    _nurlesen.sitzung_einrichten(SessionLocal)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def _init_sperre():
    """Serialisiert den Start der vier uvicorn-Worker ueber eine Postgres-Beratungssperre.

    Warum das noetig ist (02.09., echter Ausfall): alle vier Worker rufen beim Start `init_db()`
    und damit `create_all()`. Solange sich an den Tabellen nichts aendert, ist das harmlos — beim
    Hinzufuegen einer NEUEN Tabelle rennen sie ins Messer: „duplicate key value violates unique
    constraint … Key (typname, typnamespace)=(health_alerts, 2200) already exists". Zwei Worker
    starben beim Start, der Dienst lief danach mit 2 statt 4 Arbeitern weiter und antwortete
    trotzdem — also ein Ausfall, den man nur im Journal sieht.

    Die Sperre gilt fuer die Verbindung und wird am Ende freigegeben; der Schluessel ist eine
    beliebige, aber feste Zahl (ASCII „POIL").
    """
    conn = engine.connect()
    try:
        conn.exec_driver_sql("select pg_advisory_lock(1347375692)")
        conn.commit()
        yield
    finally:
        try:
            conn.exec_driver_sql("select pg_advisory_unlock(1347375692)")
            conn.commit()
        except Exception:  # noqa: BLE001
            pass
        conn.close()


def init_db() -> None:
    """Tabellen anlegen. Für echte Migrationen später Alembic."""
    from . import models  # noqa: F401  (Modelle registrieren)

    with _init_sperre():
        Base.metadata.create_all(bind=engine)
        _migrate_add_columns()
        _migrate_add_indexes()
        _tokens_hashen()
        _tokens_verschluesseln()
        _seed_foils()
        _seed_stabs()
        _seed_news()


def _migrate_add_indexes() -> None:
    """Leichte Auto-Migration: fehlende Indexe für die häufigen Community-/Rekord-/Spot-
    Queries ergänzen (idempotent, non-destruktiv). Bei kleiner DB noch egal, aber
    zukunftssicher, sobald viele Sessions/Nachrichten zusammenkommen."""
    from sqlalchemy import text

    stmts = [
        # Spot-Filter (WHERE place_name = …) + GROUP BY place_name (spot-map/-sessions/-records).
        "CREATE INDEX IF NOT EXISTS ix_sessions_place_name ON sessions (place_name)",
        # „Meine Sessions" paginiert: user_id + neueste zuerst in einem Composite.
        "CREATE INDEX IF NOT EXISTS ix_sessions_user_id_started_at ON sessions (user_id, started_at DESC)",
        # Rekord-Queries ORDER BY <spalte> DESC LIMIT 1 (best_distance_m/best_speed_mps gibt's schon).
        "CREATE INDEX IF NOT EXISTS ix_analysis_results_best_duration_s ON analysis_results (best_duration_s)",
        "CREATE INDEX IF NOT EXISTS ix_analysis_results_best_glide_s ON analysis_results (best_glide_s)",
        "CREATE INDEX IF NOT EXISTS ix_analysis_results_num_runs ON analysis_results (num_runs)",
        # Max-Puls-Rekord: der einzige Rekord, der NICHT in einer Spalte steht, sondern per JSONB
        # aus metrics_json gezogen wird (community._MAX_HR). Ohne Index war das ein Seq Scan ueber
        # analysis_results, der je Zeile ~580 Byte JSON parst, nur um eine Zahl zu sortieren —
        # gemessen 10,9 ms je Zeitraum, also ~55 ms von 145 ms des Rekord-Endpunkts (18.08.).
        # Der Ausdruck muss ZEICHENGLEICH zu dem sein, den community._MAX_HR erzeugt, sonst nutzt
        # der Planer den Index nicht. Alle drei Bausteine (Cast auf jsonb, jsonb_extract_path_text,
        # Cast auf float) sind immutable, deshalb ueberhaupt indexierbar.
        "CREATE INDEX IF NOT EXISTS ix_analysis_results_max_hr ON analysis_results "
        "((CAST(NULLIF(jsonb_extract_path_text(CAST(metrics_json AS JSONB), 'max_hr'), '') AS FLOAT)) DESC)",
        # Per-User-Empfindlichkeit — neue Spalten idempotent ergänzen. Cache je Preset in einem
        # JSON-Feld (sensitivity_json); die früheren Einzel-*_personal-Spalten wieder entfernen.
        # Chat: Antwort auf eine Nachricht (Jan, 13.10.2026). Bewusst OHNE Fremdschluessel: Loeschen
        # (eigene Nachricht, DSGVO) darf nie an einer Antwort haengen bleiben; fehlt das Original,
        # zeigt die Antwort „nicht mehr verfuegbar".
        # Musik-Mixe: wie oft ein Video mit einem geteilten Mix exportiert wurde (24.11.2026, api/mixe.py)
        "ALTER TABLE musik_mixe ADD COLUMN IF NOT EXISTS exportiert INTEGER NOT NULL DEFAULT 0",
        # GPS-Kunst-Event: Runden/Abstimmung (18.11.2026, app/kunst.py)
        "ALTER TABLE team_events ADD COLUMN IF NOT EXISTS kunst_json TEXT",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS reply_to_id INTEGER",
        # Medien neuer Konten erst nach Freigabe fuer alle (12.11.2026, medienfreigabe.py)
        "ALTER TABLE session_photos ADD COLUMN IF NOT EXISTS freigabe_offen BOOLEAN NOT NULL DEFAULT false",
        "ALTER TABLE session_videos ADD COLUMN IF NOT EXISTS freigabe_offen BOOLEAN NOT NULL DEFAULT false",
        # Bewertungen: Bearbeitungsstand (22.10.2026, s. models.SessionBewertung).
        "ALTER TABLE session_bewertungen ADD COLUMN IF NOT EXISTS status VARCHAR(12) DEFAULT 'offen'",
        "ALTER TABLE session_bewertungen ADD COLUMN IF NOT EXISTS status_notiz TEXT",
        "ALTER TABLE session_bewertungen ADD COLUMN IF NOT EXISTS status_at TIMESTAMPTZ",
        "ALTER TABLE session_bewertungen ADD COLUMN IF NOT EXISTS antwort_fahrer TEXT",
        "ALTER TABLE session_bewertungen ADD COLUMN IF NOT EXISTS antwort_at TIMESTAMPTZ",
        # Verknuepfte Konten: Zugang vom Anbieter abgelehnt (19.10.2026, s. models.PolarLink).
        "ALTER TABLE polar_links ADD COLUMN IF NOT EXISTS zugang_abgelehnt_at TIMESTAMPTZ",
        "ALTER TABLE suunto_links ADD COLUMN IF NOT EXISTS zugang_abgelehnt_at TIMESTAMPTZ",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS foil_sensitivity VARCHAR(16) DEFAULT 'normal'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS pump_unit VARCHAR(8) DEFAULT 'hz'",
        "ALTER TABLE foils ADD COLUMN IF NOT EXISTS specs_estimated BOOLEAN DEFAULT false",
        # Unbekannte Profildicke darf eine Luecke bleiben (2026-08-20) — die meisten Hersteller
        # veroeffentlichen sie nicht, und ein marken-fremder Bandmedian ist schlechter als nichts.
        # DROP NOT NULL ist idempotent (auch wenn die Spalte schon nullable ist).
        "ALTER TABLE foils ALTER COLUMN thickness_mm DROP NOT NULL",
        # Durchsuchbare Zweitbezeichnungen (Produktcodes), „|"-getrennt, nicht angezeigt — s. models.Foil.
        "ALTER TABLE foils ADD COLUMN IF NOT EXISTS aliases VARCHAR(300)",
        "ALTER TABLE stabs ADD COLUMN IF NOT EXISTS aliases VARCHAR(300)",
        # Stadtteil als Unterscheidungs-Label fuer Spots mit Zaehler-Namen (s. models.Spot).
        "ALTER TABLE spots ADD COLUMN IF NOT EXISTS area_name VARCHAR(120)",
        # Marker-Position von Hand (15.11.2026), sonst Mittel der Session-Starts (s. models.Spot).
        "ALTER TABLE spots ADD COLUMN IF NOT EXISTS marker_lat DOUBLE PRECISION",
        "ALTER TABLE spots ADD COLUMN IF NOT EXISTS marker_lon DOUBLE PRECISION",
        # Puls-Anstieg je Session (Median des Hoechstpulses bis Minute 1/2/5), lazy gefuellt.
        "ALTER TABLE analysis_results ADD COLUMN IF NOT EXISTS hr_by_min_json TEXT",
        "ALTER TABLE analysis_results ADD COLUMN IF NOT EXISTS hr_foil_json TEXT",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS social_allowed BOOLEAN DEFAULT true",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS age_bracket VARCHAR(16)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS online_at TIMESTAMPTZ",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS show_online BOOLEAN DEFAULT true",
        # App-Caching: „zuletzt geändert" je Session (Backfill = created_at für Altbestand).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
        "UPDATE sessions SET updated_at = created_at WHERE updated_at IS NULL",
        # Aufnahme-Platzierung (Handy-Recorder „Record on Phone" = 'phone', sonst Uhr).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS placement VARCHAR(16)",
        # Wer „am Brett" gesetzt hat: auto | nutzer (15.10.2026, Brett-Automatik).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS placement_quelle VARCHAR(8)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS freunde_gemeldet_at TIMESTAMPTZ",
        # „Ort verbergen" je Aufnahme (25.09.2026). NULL = folgt dem Profil.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS ort_sichtbarkeit VARCHAR(8)",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS attitude_rot_deg INTEGER",
        # Puls-Diagnose der Aufnahme (15.09.2026). Ein Puls-Ausfall war bisher nur am Ergebnis
        # sichtbar — „keine Werte da" —, und ob der Recorder ueberhaupt gemessen hat, stand
        # ausschliesslich in einer Logzeile AUF DER UHR, die wir nie zu sehen bekommen. Das hat
        # bei einem Nutzer eine Woche gekostet. `hr_source`: active = aktive Messung angefordert
        # und geliefert · passive = nur mitgelesen, was das System ohnehin misst · none = nichts.
        # Wassersperre je Uhr (15.09.2026): "auto" | "on" | "off", NULL = Nutzer-Default.
        # Je GERAET und nicht je Nutzer, weil es eine Eigenschaft der Uhr ist — eine Uhr mit
        # zwei Tasten laesst sich kaum wieder entsperren, eine Apple Watch sperrt systemweit.
        # Changelog: Funktionspunkt vs. Store-Ereignis (18.09.2026, s. models.ChangelogItem.art).
        "ALTER TABLE changelog_items ADD COLUMN IF NOT EXISTS art VARCHAR(16) DEFAULT 'punkt'",
        "UPDATE changelog_items SET art = 'punkt' WHERE art IS NULL",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS water_lock VARCHAR(8)",
        # Wake-up-Sensor je Uhr (25.09.2026, Wear OS): "on" | "off", NULL = Konto/Standard.
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS accel_wakeup VARCHAR(8)",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS hr_samples INTEGER",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS hr_source VARCHAR(16)",
        # Messweg der Uhr (Wear ab 1.2.40): GPS-Quelle, Neuanforderungen, Accel-Modus (JSON).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS messweg_json TEXT",
        # Aufnahme-Gerät (Modell + OS) — nur zur Fehlersuche.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS device_model VARCHAR(80)",
        # Öffentlicher Teilen-Token (read-only Session-Link ohne Login).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS share_token VARCHAR(64)",
        # Ablauf der Teilen-Links (app/teilen.py). Bestehende Links zaehlen ab dem Einspielen —
        # das UPDATE trifft nur Zeilen mit Link und ohne Zeitpunkt, laeuft also genau einmal wirksam.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS share_created_at TIMESTAMPTZ",
        "UPDATE sessions SET share_created_at = now() WHERE share_token IS NOT NULL AND share_created_at IS NULL",
        # Eigene Stab-Einträge (user_id NULL = globaler Katalog) — die Hersteller-Landschaft ist
        # zu groß/volatil für einen vollständigen Katalog, jeder darf seinen Stab selbst benennen.
        "ALTER TABLE stabs ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id)",
        # Canary-Meldung der dynamischen Layouts je Uhr (selbstlernender Kill-Switch je Modell).
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS layout_canary_count INTEGER DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS layout_canary_at TIMESTAMPTZ",
        # Voller Object Store der Uhr, gemeldet MIT gepuffertem Volumen -> echte Store-Groesse je
        # Modell lernen, statt eine Warnschwelle zu raten (s. models.DeviceToken).
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS storage_full_count INTEGER DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS storage_full_kb INTEGER DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS storage_full_at TIMESTAMPTZ",
        # Lauf-Canary der Uhr (ab 1.0.77): unsauber beendeter App-Lauf samt Phase. S. models.py.
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS crash_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS crash_phase INTEGER",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS crash_at TIMESTAMPTZ",
        # Speicherverbrauch der App (Amazfit ab 1.0.12, `getPerformance`). S. models.py.
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS mem_peak_kb INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS mem_total_kb INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS hidden_at TIMESTAMPTZ",
        # Positionsmeldung beim ersten GPS-Fix (nur Zeit + Spot, keine Koordinaten). S. models.py.
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS pos_at TIMESTAMPTZ",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS pos_spot_id INTEGER",
        # Detailed Setup je Session (je NULL = Standard des Nutzers aus settings_json).
        # Stab = Katalog (stabs), Board = eigene Einträge (boards); Mast/Shim sind reine Werte.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS stab_id INTEGER REFERENCES stabs(id)",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS pause_windows TEXT",
        # Session teilen (app/split.py): Teile zeigen auf das archivierte Original.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS split_from INTEGER",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS mast_len_cm INTEGER",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS shim_deg DOUBLE PRECISION",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS board_id INTEGER REFERENCES boards(id)",
        # Fahrergewicht je Session (Schnappschuss beim Anlegen, NULL = Profil; kein Nachtrag).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS rider_weight_kg INTEGER",
        # „ausgewertet"-Push genau EINMAL je Session (kein Re-Push bei /complete-Retries/Re-Analyse).
        # Altbestand (schon analysiert) als benachrichtigt markieren -> keine Nachhol-Pushes.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS analyzed_notified BOOLEAN",
        "UPDATE sessions SET analyzed_notified = true WHERE analyzed_notified IS NULL AND status = 'analyzed'",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS pumpfoil_override BOOLEAN",
        # Feedback: ⭐-Markierung fürs Testimonial-Archiv (überlebt 'Alle löschen').
        "ALTER TABLE feedback ADD COLUMN IF NOT EXISTS starred BOOLEAN DEFAULT false",
        # Feedback-Text: VARCHAR(500) -> TEXT (28.10.2026, Grenze jetzt 2000 in api/feedback.py MAX_LEN).
        "ALTER TABLE feedback ALTER COLUMN text TYPE TEXT",
        # Feedback-Loeschen = Soft-Delete (17.12.2026, models.Feedback.deleted_at).
        "ALTER TABLE feedback ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_sessions_share_token ON sessions (share_token)",
        # Reverse-Pairing: Uhr meldet ihre Plattform/Label bei pair-init -> beim Claim übernommen.
        "ALTER TABLE device_pairings ADD COLUMN IF NOT EXISTS label VARCHAR(120)",
        "ALTER TABLE device_pairings ADD COLUMN IF NOT EXISTS platform VARCHAR(16)",
        "ALTER TABLE suunto_links ADD COLUMN IF NOT EXISTS suunto_username VARCHAR(128)",
        "ALTER TABLE suunto_links ALTER COLUMN refresh_token TYPE TEXT",
        "ALTER TABLE analysis_results ADD COLUMN IF NOT EXISTS sensitivity_json TEXT",
        # Start-Erfolgsquote (nur Anzeige): attempts-Preset-Lauf-Distanzen; additiv, keine anderen Stats.
        "ALTER TABLE analysis_results ADD COLUMN IF NOT EXISTS start_attempts_json TEXT",
        # Brett-Lage je Lauf, einmal gerechnet (Startseite lud 11 s, 06.10.2026; analysis/lage_cache.py).
        "ALTER TABLE analysis_results ADD COLUMN IF NOT EXISTS lage_json TEXT",
        # Sportart-Klassifikation durch Menschen (docs/sport-classification.md). Defaults so, dass
        # Altbestand unverändert als Pumpfoil zählt — die Migration darf nichts umklassifizieren.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS sport_class VARCHAR(16) DEFAULT 'pumpfoil'",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS data_quality VARCHAR(16) DEFAULT 'ok'",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS sport_source VARCHAR(10) DEFAULT 'default'",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS needs_classification BOOLEAN DEFAULT FALSE",
        # Begruendung der automatischen Sportart-Erkennung (app/analysis/sportauto.py).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS sport_auto_json TEXT",
        # Zurueckgeholte Fremdkraft-Laeufe (Erkennung v2, app/analysis/detect_v2.py).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS fremdkraft_keep TEXT",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS appeal_text TEXT",
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS appeal_at TIMESTAMPTZ",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS flag_blocked BOOLEAN DEFAULT FALSE",
        # Kam der Zuschnitt von der Automatik? Entscheidet, wo Startversuche gezaehlt werden
        # (app/analysis/__init__.py). NULL = unbekannt, wird per Heuristik nachgetragen.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS trim_auto BOOLEAN",
        # Automatisch erkannte Autofahrten (analysis/autofahrt.py, 04.10.2026).
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS auto_fahrten TEXT",
        # Aenderungen von Hand je Gruppe (app/manuell.py, 13.11.2026) — beim Verknuepfen mit Garmin/FIT nie verlieren.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS manuell_json TEXT",
        # Weitere Ausruestung je Session (Wing, Kite, Segel …, 28.11.2026, app/api/ausruestung.py): JSON-Liste von IDs.
        "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS ausruestung_json TEXT",
        # Garmin Connect: letztes Verbinden (verspaetete Abmeldung der alten Verbindung, app/api/garmin.py, 05.11.2026).
        "ALTER TABLE garmin_links ADD COLUMN IF NOT EXISTS verbunden_am TIMESTAMPTZ",
        # Polar: nicht bestaetigte Exercise-Transaktionen zaehlen (app/api/polar.py).
        "ALTER TABLE polar_links ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0",
        "ALTER TABLE analysis_results DROP COLUMN IF EXISTS foiling_time_s_personal",
        "ALTER TABLE analysis_results DROP COLUMN IF EXISTS foiling_distance_m_personal",
        "ALTER TABLE analysis_results DROP COLUMN IF EXISTS num_runs_personal",
        "ALTER TABLE analysis_results DROP COLUMN IF EXISTS segments_personal_json",
    ]
    # JEDE Anweisung einzeln (autocommit) und mit kurzem lock_timeout (25.10.2026, zwei Ausfaelle an einem Tag): vorher
    # liefen alle ~100 Anweisungen in EINER Transaktion. Ein `ALTER TABLE users … IF NOT EXISTS` braucht auch dann die
    # exklusive Sperre auf users, wenn die Spalte laengst da ist — sie hielt bis zum Ende der Transaktion, und wartete sie
    # selbst hinter einer offenen Lese-Transaktion eines anderen Workers, stauten sich ALLE Anfragen dahinter (Minuten).
    # Jetzt: wer nicht binnen 2 s sperren kann, gibt auf — die Spalte existiert ja meistens; beim naechsten Start erneut.
    # Zweiter Schritt am selben Tag (Neustart waehrend einer Reanalyse, 10:38): auch mit lock_timeout wartete JEDES
    # der ~80 ALTERs 2 s hinter den Lese-Transaktionen der Reanalyse, vier Worker nacheinander -> Minuten Start, und
    # waehrend jedes Wartens stauten sich die Leser von sessions dahinter. Darum erst nachsehen und nur schicken, was
    # wirklich fehlt (_migration_noetig) — im Normalfall laeuft beim Start KEIN einziges ALTER mehr.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("SET lock_timeout = '2s'"))
        stand = _schema_stand(conn)
        for s in stmts:
            if not _migration_noetig(s, stand):
                continue
            try:
                conn.execute(text(s))
            except Exception:  # noqa: BLE001 — bereits vorhanden/nicht anwendbar/Sperre nicht bekommen; idempotent gemeint
                pass


def _tokens_hashen() -> None:
    """Geraete- und Reset-Tokens einmalig auf SHA-256 umstellen (S-016, 29.10.2026; security.token_hash).

    Bewusst NICHT in der allgemeinen Liste oben: die verschluckt Fehler je Anweisung, und ein
    halber Lauf (Spalte da, Hashen gescheitert, oder umgekehrt) waere hier gefaehrlich. Also je
    Tabelle EINE Transaktion — ganz oder gar nicht. Der Merker `token_gehasht` verhindert, dass ein
    Hash je ein zweites Mal gehasht wird (das sperrte jede Uhr aus). Reihenfolge: Spalte ohne
    Vorgabe (Altbestand = NULL), Altbestand hashen, erst dann Vorgabe true fuer neue Zeilen.

    Im Normalfall (schon umgestellt) laeuft nur eine Katalogabfrage, kein ALTER. Scheitert es,
    bleibt alles beim Alten und die Suche findet rohe Tokens weiter (security-Helfer in deps).
    """
    import logging

    from sqlalchemy import text

    log = logging.getLogger(__name__)
    for tabelle in ("device_tokens", "password_resets"):
        with engine.connect() as conn:
            da = conn.execute(text(
                "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = :t "
                "AND column_name = 'token_gehasht'"),
                {"t": tabelle}).first() is not None
            if da and conn.execute(text(
                    f"SELECT 1 FROM {tabelle} WHERE token_gehasht IS NOT TRUE LIMIT 1")).first() is None:
                continue
            conn.rollback()   # die Pruefabfragen haben eine Transaktion begonnen
            try:
                with conn.begin():
                    conn.execute(text("SET LOCAL lock_timeout = '10s'"))
                    conn.execute(text(f"ALTER TABLE {tabelle} ADD COLUMN IF NOT EXISTS token_gehasht BOOLEAN"))
                    n = conn.execute(text(
                        f"UPDATE {tabelle} SET token = encode(sha256(convert_to(token, 'UTF8')), 'hex'), "
                        "token_gehasht = true WHERE token_gehasht IS NOT TRUE")).rowcount
                    conn.execute(text(f"ALTER TABLE {tabelle} ALTER COLUMN token_gehasht SET DEFAULT true"))
                    if tabelle == "device_tokens":
                        # Abgelaufene Kopplungen hielten das rohe Geraete-Token (pair-poll) und das alte.
                        conn.execute(text(
                            "UPDATE device_pairings SET device_token = NULL, old_token = NULL "
                            "WHERE expires_at < now() AND (device_token IS NOT NULL OR old_token IS NOT NULL)"))
                log.warning("Tokens gehasht: %s, %d Zeilen", tabelle, n)
            except Exception:  # noqa: BLE001 — dann bleibt es roh; die Suche kann beides
                log.exception("Tokens hashen fehlgeschlagen: %s (bleibt unveraendert)", tabelle)


# Spalten mit Anbieter-Tokens (geheim.Verschluesselt). Erst auf TEXT, weil die verschluesselte Form
# laenger ist als das Token (COROS-KI-Tokens fuellten 2048 Zeichen fast aus).
_VERSCHLUESSELT = {
    "polar_links": ("access_token",),
    "coros_mcp_links": ("access_token", "refresh_token"),
    "coros_links": ("access_token", "refresh_token"),
    "garmin_links": ("access_token", "refresh_token"),
    "suunto_links": ("access_token", "refresh_token"),
    "strava_links": ("access_token", "refresh_token"),
}


def _tokens_verschluesseln() -> None:
    """Anbieter-Tokens im Altbestand einmalig verschluesseln (S-016, 29.10.2026; app/geheim.py).

    Je Tabelle eine Transaktion: Spalten auf TEXT, dann jede Klartext-Zeile (ohne `enc1:`) neu
    geschrieben. Ohne Schluessel passiert nichts. Im Normalfall (alles verschluesselt, schon TEXT)
    laufen nur Lese-Abfragen. Scheitert etwas, bleibt die Tabelle wie sie war — Klartext wird
    weiter gelesen."""
    import logging

    from sqlalchemy import text

    from . import geheim

    log = logging.getLogger(__name__)
    if geheim._f() is None:
        log.error("FOIL_TOKEN_KEY fehlt — Anbieter-Tokens bleiben unverschluesselt")
        return
    for tabelle, spalten in _VERSCHLUESSELT.items():
        with engine.connect() as conn:
            if conn.execute(text("SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = :t"),
                            {"t": tabelle}).first() is None:
                continue
            typen = dict(conn.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema() "
                "AND table_name = :t"),
                {"t": tabelle}).all())
            offen = " OR ".join(f"({c} IS NOT NULL AND {c} <> '' AND {c} NOT LIKE 'enc1:%')" for c in spalten)
            zeilen = conn.execute(text(f"SELECT id, {', '.join(spalten)} FROM {tabelle} WHERE {offen}")).all()
            if not zeilen and all(typen.get(c) == "text" for c in spalten):
                continue
            conn.rollback()
            try:
                with conn.begin():
                    conn.execute(text("SET LOCAL lock_timeout = '10s'"))
                    for c in spalten:
                        if typen.get(c) != "text":
                            conn.execute(text(f"ALTER TABLE {tabelle} ALTER COLUMN {c} TYPE TEXT"))
                    for z in zeilen:
                        werte = {c: geheim.verschluesseln(getattr(z, c)) for c in spalten}
                        conn.execute(text(f"UPDATE {tabelle} SET {', '.join(f'{c} = :{c}' for c in spalten)} "
                                          "WHERE id = :id"), {**werte, "id": z.id})
                log.warning("Anbieter-Tokens verschluesselt: %s, %d Zeilen", tabelle, len(zeilen))
            except Exception:  # noqa: BLE001 — dann bleibt es Klartext; gelesen wird beides
                log.exception("Verschluesseln fehlgeschlagen: %s (bleibt unveraendert)", tabelle)


def _schema_stand(conn) -> dict:
    """Spalten (mit Typ/Nullbarkeit) und Indexnamen des aktuellen Schemas (sonst public), in zwei billigen Katalog-Abfragen."""
    from sqlalchemy import text
    spalten = {(r[0], r[1]): (r[2], r[3]) for r in conn.execute(text(
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = current_schema()"))}
    indexe = {r[0] for r in conn.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"))}
    return {"spalten": spalten, "indexe": indexe}


def _migration_noetig(stmt: str, stand: dict) -> bool:
    """False, wenn die Anweisung nichts aendern wuerde (Spalte/Index schon da, Spalte schon weg, schon nullbar/TEXT).
    Unbekannte Formen (UPDATE …) laufen weiter — die brauchen keine Tabellensperre."""
    import re
    sp, ix = stand["spalten"], stand["indexe"]
    m = re.match(r"ALTER TABLE (\w+) ADD COLUMN IF NOT EXISTS (\w+)", stmt)
    if m:
        return (m.group(1), m.group(2)) not in sp
    m = re.match(r"ALTER TABLE (\w+) DROP COLUMN IF EXISTS (\w+)", stmt)
    if m:
        return (m.group(1), m.group(2)) in sp
    m = re.match(r"CREATE (?:UNIQUE )?INDEX IF NOT EXISTS (\w+)", stmt)
    if m:
        return m.group(1) not in ix
    m = re.match(r"ALTER TABLE (\w+) ALTER COLUMN (\w+) DROP NOT NULL", stmt)
    if m:
        return sp.get((m.group(1), m.group(2)), (None, "YES"))[1] != "YES"
    m = re.match(r"ALTER TABLE (\w+) ALTER COLUMN (\w+) TYPE TEXT", stmt)
    if m:
        return sp.get((m.group(1), m.group(2)), ("text", None))[0] != "text"
    return True


def _seed_foils() -> None:
    """Foil-Katalog einmalig aus app/data/foils.json befüllen (idempotent)."""
    import json
    from pathlib import Path

    from . import models

    db = SessionLocal()
    try:
        f = Path(__file__).parent / "data" / "foils.json"
        if not f.exists():
            return
        # Idempotent je Variante (brand/model/size): vorhandene überspringen, neue ergänzen.
        existing = {(x.brand, x.model, x.size) for x in db.query(
            models.Foil.brand, models.Foil.model, models.Foil.size).all()}
        added = 0
        for r in json.loads(f.read_text()):
            key = (r["brand"], r["model"], r["size"])
            if key in existing:
                continue
            db.add(models.Foil(
                brand=r["brand"], model=r["model"], size=r["size"],
                span_cm=r["span_cm"], area_cm2=r["area_cm2"],
                thickness_mm=r.get("thickness_mm"),   # darf fehlen = unbekannt
                thickness_estimated=bool(r.get("thickness_estimated")),
                # Flaeche/Spannweite nicht direkt vom Hersteller, sondern aus zwei seiner Zahlen
                # abgeleitet (z. B. Flaeche = Spannweite² / Streckung). Die Spalte gab es laengst,
                # der Seeder hat sie nur nie mitgetragen — seit 20.09.2026 tut er es, sonst stuende
                # eine abgeleitete Zahl ununterscheidbar neben einer veroeffentlichten.
                specs_estimated=bool(r.get("specs_estimated")),
                is_baseline=bool(r.get("is_baseline")),
                aliases=(r.get("aliases") or None),
            ))
            added += 1
        # Zweitbezeichnungen NACHTRAGEN, auch bei laengst vorhandenen Zeilen: sie sind gepflegte
        # Metadaten, kein Teil der Identitaet (brand/model/size). Ohne diesen Schritt wuerden neue
        # Aliase nur bei Katalog-Neuzugaengen ankommen — genau falsch, denn gebraucht werden sie
        # bei den ALTEN Zeilen, die Nutzer nicht finden.
        geaendert = 0
        mit_alias = {(r["brand"], r["model"], r["size"]): (r.get("aliases") or None)
                     for r in json.loads(f.read_text()) if r.get("aliases")}
        if mit_alias:
            for row in db.query(models.Foil).all():
                soll = mit_alias.get((row.brand, row.model, row.size))
                if soll and row.aliases != soll:
                    row.aliases = soll
                    geaendert += 1
        if added or geaendert:
            db.commit()
    finally:
        db.close()


def _seed_stabs() -> None:
    """Stab-Katalog aus app/data/stabs.json befüllen (nur Bezeichnungen).

    In erster Linie Marke/Modell/Größe — genau die Bezeichnung, die der Nutzer auswählt und
    angezeigt bekommt (z. B. „GONG Stab Trail L"). Maße werden nirgends VERRECHNET, wir gehen sie
    also nicht suchen; fehlt eine Bezeichnung im Katalog, legt der Nutzer sie sich privat selbst
    an (`Stab.user_id`). Idempotent je Variante wie `_seed_foils`.

    Seit 20.09.2026 trägt der Seeder `span_cm`/`area_cm2` MIT, wenn sie in der Datei stehen. Die
    Spalten gab es längst und elf Gong-Zeilen waren auch gefüllt — nur kamen die aus einem
    Einmal-Skript und wären bei einem Seed auf eine leere Datenbank still verschwunden. Wo ein
    Hersteller die Zahlen selbst veröffentlicht (KPARTS, AlpineFoil), ist das Wegwerfen die
    schlechtere Wahl als das Mitschreiben. Gesucht wird weiterhin nichts.
    """
    import json
    from pathlib import Path

    from . import models

    db = SessionLocal()
    try:
        f = Path(__file__).parent / "data" / "stabs.json"
        if not f.exists():
            return
        existing = {(x.brand, x.model, x.size) for x in db.query(
            models.Stab.brand, models.Stab.model, models.Stab.size).all()}
        added = 0
        for r in json.loads(f.read_text()):
            key = (r["brand"], r["model"], r["size"])
            if key in existing:
                continue
            db.add(models.Stab(brand=key[0], model=key[1], size=key[2],
                               aliases=(r.get("aliases") or None),
                               span_cm=r.get("span_cm"), area_cm2=r.get("area_cm2")))
            added += 1
        # Zweitbezeichnungen auch bei vorhandenen Zeilen nachtragen (Begruendung s. _seed_foils).
        geaendert = 0
        datei = json.loads(f.read_text())
        mit_alias = {(r["brand"], r["model"], r["size"]): (r.get("aliases") or None)
                     for r in datei if r.get("aliases")}
        # Masse ebenso auf VORHANDENE Zeilen nachtragen — sonst bliebe eine Zeile, die es schon
        # gab (z. B. `AlpineFoil HA 175`), fuer immer ohne die inzwischen belegten Zahlen.
        mit_massen = {(r["brand"], r["model"], r["size"]): (r.get("span_cm"), r.get("area_cm2"))
                      for r in datei if r.get("span_cm") or r.get("area_cm2")}
        if mit_alias or mit_massen:
            for row in db.query(models.Stab).filter(models.Stab.user_id.is_(None)).all():
                schluessel = (row.brand, row.model, row.size)
                soll = mit_alias.get(schluessel)
                if soll and row.aliases != soll:
                    row.aliases = soll
                    geaendert += 1
                span, flaeche = mit_massen.get(schluessel, (None, None))
                if span is not None and row.span_cm is None:
                    row.span_cm = span
                    geaendert += 1
                if flaeche is not None and row.area_cm2 is None:
                    row.area_cm2 = flaeche
                    geaendert += 1
        if added or geaendert:
            # 4 uvicorn-Worker seeden gleichzeitig. Der Zweite läuft entweder in
            # uq_stab_variant (IntegrityError) oder — bei größeren Batches — in einen
            # Postgres-Deadlock, weil beide dieselben Zeilen in anderer Reihenfolge sperren.
            # Beides ist harmlos: der Gewinner schreibt alle Zeilen, der Verlierer verwirft.
            # (Ohne das Abfangen stirbt EIN Worker beim Start — real passiert 2026-07-26.)
            from sqlalchemy.exc import IntegrityError, OperationalError
            try:
                db.commit()
            except (IntegrityError, OperationalError):
                db.rollback()
    finally:
        db.close()


def _seed_news() -> None:
    """News-Banner-Singleton einmalig anlegen (idempotent). Danach nur noch per Admin
    gepflegt (Version/Text) — kein PWA-Rebuild mehr nötig."""
    import json

    from . import models

    db = SessionLocal()
    try:
        if db.query(models.NewsBanner).first():
            return
        texts = {
            "de": "Neue Updates für die Android- und iOS-App im Store — jetzt aktualisieren!",
            "de-AT": "Neue Updates für die Android- und iOS-App im Store — jetzt aktualisieren!",
            "gsw": "Nöii Updates für d Android- und iOS-App im Store — jetz aktualisiere!",
            "en": "New updates for the Android and iOS app in the store — update now!",
            "fr": "Nouvelles mises à jour de l'app Android et iOS dans le store — mets à jour maintenant !",
            "it": "Nuovi aggiornamenti per l'app Android e iOS nello store — aggiorna ora!",
            "es": "Nuevas actualizaciones para la app de Android e iOS en la tienda — ¡actualiza ahora!",
        }
        db.add(models.NewsBanner(version=3, enabled=True, text_json=json.dumps(texts, ensure_ascii=False)))
        db.commit()
    finally:
        db.close()


def _migrate_add_columns() -> None:
    """Leichte Auto-Migration: fehlende Spalten ergänzen (Dev ohne Alembic)."""
    from sqlalchemy import inspect, text

    want = {
        "sessions": {
            "trim_start_ms": "INTEGER",
            "trim_end_ms": "INTEGER",
            "excluded_ranges": "TEXT",
            "app_version": "VARCHAR(20)",
            "place_name": "VARCHAR(120)",
            "place_water": "VARCHAR(120)",
            "deleted": "BOOLEAN DEFAULT 0",
            "is_pumpfoil": "BOOLEAN",
            "flagged": "BOOLEAN DEFAULT 0",
            "mod_ok": "BOOLEAN DEFAULT 0",
            "place_lat": "FLOAT",
            "place_lon": "FLOAT",
            "foil_id": "INTEGER",
            "merged_into": "INTEGER",
            "spot_id": "INTEGER",
            "expected_chunks": "INTEGER",
        },
        "users": {
            "display_name": "VARCHAR(40)",
            "avatar_url": "VARCHAR(255)",
            "is_admin": "BOOLEAN DEFAULT 0",
            "blocked": "BOOLEAN DEFAULT 0",
            "chat_readonly": "BOOLEAN DEFAULT false",
            "hidden": "BOOLEAN DEFAULT false",
            "session_epoch": "TIMESTAMP WITH TIME ZONE",
            "last_seen_at": "TIMESTAMP WITH TIME ZONE",
        },
        "session_photos": {
            "blocked": "BOOLEAN DEFAULT 0",
            "merged_from_session_id": "INTEGER",
        },
        "device_tokens": {
            "revoked_at": "TIMESTAMP WITH TIME ZONE",
            "app_version": "VARCHAR(20)",
            "platform": "VARCHAR(16)",
            "part_number": "VARCHAR(32)",
            "record_mode": "VARCHAR(8)",
            "gnss_mode": "VARCHAR(8)",
            "gps_sparen": "BOOLEAN",
            "fit_accel": "VARCHAR(8)",
        },
        "foils": {
            "thickness_estimated": "BOOLEAN DEFAULT false",
        },
        "analysis_results": {
            "detection": "VARCHAR(20)",
            "num_runs": "INTEGER",
            "best_distance_m": "FLOAT",
            "best_duration_s": "FLOAT",
            "best_speed_mps": "FLOAT",
            "best_glide_s": "FLOAT",
            "best_distance_idx": "INTEGER",
            "best_duration_idx": "INTEGER",
            "best_speed_idx": "INTEGER",
            "best_glide_idx": "INTEGER",
            "max_pump_hz": "FLOAT",
            "carve_s": "INTEGER",
            "carve_m": "INTEGER",
            "carve_l": "INTEGER",
            "low_end_json": "TEXT",   # Low End je Lauf (Cache, analysis/lowend.py)
            "tempo_hist_json": "TEXT",   # Tempo-Verteilung (Cache, analysis/tempo_hist.py)
            # Fliegende Sprints (analysis/sprint.py, 09.11.2026): bestes Fenster der Session in m/s
            "sprint_100m_mps": "FLOAT",
            "sprint_200m_mps": "FLOAT",
            "sprint_300m_mps": "FLOAT",
            "sprint_60s_mps": "FLOAT",
            "sprint_json": "TEXT",
            # Pump-/Gleit-Erkennung pg-1, zusaetzlich (app/pumpgleit_anzeige.py)
            "pg_version": "VARCHAR(16)",
            "pg_pump_count": "INTEGER",
            "pg_avg_cadence_hz": "FLOAT",
            "pg_best_glide_s": "FLOAT",
            "pg_best_glide_idx": "INTEGER",
        },
    }
    want.setdefault("device_pairings", {})["old_token"] = "VARCHAR(64)"
    # Teambild (01.11.2026)
    want.setdefault("teams", {}).update({"banner_url": "VARCHAR(300)", "banner_fokus": "VARCHAR(12)",
                                         "frei_banner_url": "VARCHAR(300)"})
    # Events weich loeschen (01.11.2026)
    want["teams"].update({"geloescht_am": "TIMESTAMP WITH TIME ZONE", "geloescht_von": "INTEGER"})
    want.setdefault("team_events", {}).update({"geloescht_am": "TIMESTAMP WITH TIME ZONE", "geloescht_von": "INTEGER",
                                               "banner_url": "VARCHAR(300)", "banner_fokus": "VARCHAR(12)",
                                               "ohne_dateien": "BOOLEAN DEFAULT FALSE",
                                               "teambild_zeigen": "BOOLEAN DEFAULT TRUE",
                                               "summen_json": "TEXT", "summen_ergebnis_json": "TEXT",
                                               "teilnehmer_json": "TEXT", "summen_sportart": "VARCHAR(40)",
                                               "summen_accel_only": "BOOLEAN",
                                               # Globale Events (06.11.2026)
                                               "global_event": "BOOLEAN DEFAULT FALSE", "team_wertung_n": "INTEGER",
                                               # Endstand festhalten (08.11.2026)
                                               "team_zuordnung_json": "TEXT", "spots_fest_json": "TEXT",
                                               # Regel-/Auswertungsstand beim Festschreiben (16.11.2026)
                                               "stand_json": "TEXT",
                                               # Als globales Event vorschlagen (16.11.2026)
                                               "vorschlag_status": "VARCHAR(14)",
                                               "vorschlag_am": "TIMESTAMP WITH TIME ZONE", "vorschlag_von": "INTEGER",
                                               "vorschlag_entschieden_am": "TIMESTAMP WITH TIME ZONE",
                                               "vorschlag_entschieden_von": "INTEGER", "vorschlag_notiz": "TEXT",
                                               "vorschlag_gesehen": "BOOLEAN"})
    want["teams"]["land"] = "VARCHAR(10)"        # Team-Herkunft (03.11.2026)
    want.setdefault("event_korrekturen", {})["bearbeitet_am"] = "TIMESTAMP WITH TIME ZONE"   # Referee (16.11.2026)
    want["event_korrekturen"]["von_teilnehmer"] = "BOOLEAN DEFAULT FALSE"
    want.setdefault("team_mitglieder", {})["primaer"] = "BOOLEAN DEFAULT FALSE"   # Primaeres Team (10.11.2026)
    want.setdefault("analysis_results", {}).update({"lauf_start_at": "TIMESTAMP WITH TIME ZONE",   # app/laufzeiten.py
                                                    "lauf_ende_at": "TIMESTAMP WITH TIME ZONE"})
    want.setdefault("device_tokens", {})["app_closed_at"] = "TIMESTAMP WITH TIME ZONE"
    # Auswertung festhalten (11.11.2026, s. models.Session.auswertung_fest)
    want.setdefault("sessions", {}).update({"auswertung_fest": "BOOLEAN DEFAULT FALSE", "auswertung_fest_notiz": "TEXT"})
    # Einreichfrist Performance-Board (22.12.2026, app/perf_frist.py)
    want["sessions"].update({"eingang_at": "TIMESTAMP WITH TIME ZONE", "perf_ausnahme": "BOOLEAN", "perf_ausnahme_notiz": "TEXT"})
    insp = inspect(engine)
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))   # nie unbegrenzt hinter einer fremden Transaktion warten
        for table, cols in want.items():
            if not insp.has_table(table):
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, sqltype in cols.items():
                if name not in existing:
                    # IF NOT EXISTS: mehrere uvicorn-Worker rufen init_db() beim Start GLEICHZEITIG auf.
                    # Ohne IF NOT EXISTS gewinnt ein Worker das ADD, ein anderer (dessen `existing`-
                    # Snapshot die Spalte noch nicht sah) crasht mit DuplicateColumn -> "startup failed".
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {sqltype}"))
        # Eindeutigkeit des Anzeigenamens (mehrere NULL bleiben erlaubt).
        # Nur anlegen, wenn er fehlt: CREATE INDEX IF NOT EXISTS holt sich die Tabellensperre VOR der Pruefung (25.10.2026).
        vorhanden = _schema_stand(conn)["indexe"]
        if insp.has_table("users") and "ix_users_display_name" not in vorhanden:
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_display_name "
                "ON users(display_name)"
            ))
        # Sortier-/Cutoff-Spalte für Feed/Rekorde/Verlauf/Monatsfilter.
        if insp.has_table("sessions") and "ix_sessions_started_at" not in vorhanden:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_sessions_started_at ON sessions(started_at)"
            ))
