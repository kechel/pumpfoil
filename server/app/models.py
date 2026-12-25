"""Datenbankmodelle.

Rohdaten (GPS/Accel-Samples) liegen NICHT in der DB, sondern unveränderlich als Dateien
unter settings.data_dir/<session_uuid>/ (siehe storage.py). Die DB hält nur Metadaten,
Analyse-Ergebnisse und Labels.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .geheim import Verschluesselt   # Anbieter-Tokens verschluesselt (S-016)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Öffentlicher Anzeigename (Community), eindeutig. Mehrere NULL erlaubt.
    display_name: Mapped[str | None] = mapped_column(String(40), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Freie Nutzer-Einstellungen als JSON (z. B. Farbskala-Grenzen).
    settings_json: Mapped[str | None] = mapped_column(Text)
    # Öffentliche /media-URL des Profilbilds (Community).
    avatar_url: Mapped[str | None] = mapped_column(String(255))
    # Admin: darf moderieren (alles sehen, freigeben/löschen).
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # „Sieht nicht nach Pumpfoil aus" gesperrt (Missbrauch). Seit eine EINZELNE Meldung wirkt, ist das
    # der Hebel gegen Störer — statt alle Meldungen zu entwerten (docs/sport-classification.md).
    flag_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Gesperrt: kein Login, Token ungültig, Inhalte aus der Community ausgeblendet.
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Chat-Read-Only: darf Chats lesen, aber nicht mehr posten (Moderation).
    chat_readonly: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Versteckt: Testkonto (App-Store-Review). Inhalte für ALLE ANDEREN unsichtbar
    # (Feed/Rekorde/Spots/Chat), Konto selbst sieht alles normal. Login bleibt erlaubt.
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Bevorzugte UI-Sprache (de, gsw, de-AT, en, fr, it, es). Default Deutsch.
    language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    # Persönliche Erkennungs-Empfindlichkeit (normal|light|attempts) — übersteuert die vier
    # Foil-Limits (leichte/langsame Fahrer, kurze Startversuche). Die Stufe des BESITZERS ist die
    # maßgebliche Auswertung seiner Sessions, ÜBERALL: Community, Rekorde und Bestenlisten lesen
    # dieselben kanonischen Spalten, und die sind mit genau diesem Preset gerechnet.
    #   Hier stand bis 11.09.2026 das Gegenteil ("Community/Rekorde nutzen immer normal"). Das war
    #   seit dem 08.07. falsch; analysis/gps.py hatte es am 01.09. schon richtiggestellt und dort
    #   auch nachgemessen (12 von 12 Sessions). Nur dieser Kommentar blieb stehen — wer hier
    #   nachsieht, glaubt sonst, die Einstellung sei eine reine Privatansicht.
    # Siehe analysis.gps.SENSITIVITY_PRESETS (Quelle der Wahrheit).
    foil_sensitivity: Mapped[str] = mapped_column(String(16), default="normal", server_default="normal")
    # Anzeige der Pump-Kadenz: "hz" (1.43 Hz) oder "ppm" (86 Pumps/min). Reine DARSTELLUNG, kein
    # Einfluss auf Analyse oder Rekorde — Nutzerwunsch: Hz sind zu technisch, man kann sich nichts
    # darunter vorstellen. Serverseitig am Nutzer, damit alle Clients dieselbe Einheit zeigen.
    pump_unit: Mapped[str] = mapped_column(String(8), default="hz", server_default="hz")
    # Social-Freigabe (UGC/Feed/Chat): für unter-13 gesperrt (Apple-Vorgabe „soziale Medien",
    # via iOS Declared Age Range API ermittelt). Default true; nur die iOS-Alters-Abfrage setzt es
    # ggf. auf false. age_bracket = zuletzt gemeldete Spanne (under13|13-15|16-17|18+|undisclosed).
    social_allowed: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    age_bracket: Mapped[str | None] = mapped_column(String(16))
    # "Alle Geräte abmelden": Tokens, die VOR diesem Zeitpunkt ausgestellt wurden (iat),
    # werden abgelehnt. NULL = keine Invalidierung. Betrifft nur diesen Nutzer.
    session_epoch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Zuletzt aktiv (letzter authentifizierter Request; gedrosselt aktualisiert) — für den Admin.
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Wann zuletzt den Freunden „gerade am Spot" gemeldet wurde (app/freunde.py, `melden`) —
    # damit ein Pumptag EINE Nachricht ergibt und nicht eine je Timer-Lauf.
    freunde_gemeldet_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # ONLINE-PUNKT (Jan, 01.10.2026: „im chat so einen kleinen gruenen kreis … bei usern die gerade
    # online sind", dann „ueberall wo das profilbild angezeigt wird", „egal ob app oder web").
    # `online_at` = letzter Request bei OFFENER App/Seite, minuetlich gedrosselt (s. deps.py);
    # `show_online` = im Profil abschaltbar, Standard an (Jan: „erstmal default an fuer alle").
    online_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    show_online: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")

    devices: Mapped[list["DeviceToken"]] = relationship(back_populates="user")
    sessions: Mapped[list["Session"]] = relationship(back_populates="user")


class PairingCode(Base):
    """Kurzlebiger Code, den die Website generiert und der Nutzer in der Uhr einträgt."""

    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DeviceCrash(Base):
    """Logbuch der Absturz-Meldungen der Uhren (Jan, 21.11.2026: „fuehren wir logbuch ueber die crash-reports? … und einen
    zaehler je modell"). Bis dahin stand je Uhr nur ein Zaehler plus Phase/Zeit der LETZTEN Meldung — jede neue
    ueberschrieb die vorige. Eine Zeile je GEZAEHLTEM Ereignis (gleiche Entprellung wie die Zaehler in device_tokens).
    Nur fuer den Betreiber (Admin › Abstuerze)."""

    __tablename__ = "device_crashes"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("device_tokens.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    # lauf = Lauf-Canary (App-Lauf nicht ueber onStop beendet), layout = Layout-Canary, speicher = Object Store voll
    art: Mapped[str] = mapped_column(String(12))
    phase: Mapped[int | None] = mapped_column(Integer)        # nur lauf: 1 Start, 2 Startbildschirm, 3 Aufnahme, 4 Upload
    kb: Mapped[int | None] = mapped_column(Integer)           # nur speicher: gemeldetes Puffervolumen
    app_version: Mapped[str | None] = mapped_column(String(20))
    part_number: Mapped[str | None] = mapped_column(String(32))
    platform: Mapped[str | None] = mapped_column(String(16))


class ModellAbsturzTag(Base):
    """Tageszaehlung der Absturz-Meldungen je Modell — NICHT personenbezogen (kein Nutzer, keine Uhr) und deshalb von
    Konto-/Uhr-Loeschungen unberuehrt (Jan, 21.11.2026: „der zaehler ist eine … taegliche zaehlung die von loeschungen
    nicht beeintraechtigt wird? … nicht personenbezogen"). Das Logbuch je Uhr (DeviceCrash) geht mit dem Konto."""

    __tablename__ = "modell_absturz_tag"
    __table_args__ = (UniqueConstraint("tag", "modell", "platform", "app_version", "art", "phase",
                                       name="uq_modell_absturz_tag"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[date] = mapped_column(Date, index=True)
    modell: Mapped[str] = mapped_column(String(120))          # Garmin: Part-Number, sonst Modellname der Uhr
    platform: Mapped[str] = mapped_column(String(16), default="")
    app_version: Mapped[str] = mapped_column(String(20), default="")
    art: Mapped[str] = mapped_column(String(12))              # lauf | speicher | layout
    phase: Mapped[int] = mapped_column(Integer, default=-1)   # nur lauf: 1-4; sonst -1
    anzahl: Mapped[int] = mapped_column(Integer, default=0)


class DeviceContact(Base):
    """Wann hat sich welches Geraet beim Server gemeldet, und wobei (Jan, 14.10.2026: „mit loggen
    wann sich welche Uhr gemeldet hat, damit wir Daten haben"). Grundlage, um zu sehen, ob „nimmt
    vermutlich auf" / Live-Status ueberhaupt genutzt werden und stimmen, bevor weitere Community-
    Funktionen (Live-Karte, Zaehler) gebaut werden. Nur fuer den Betreiber; Chunk-Uploads werden
    NICHT einzeln geloggt (Hunderte je Session), nur Start und Abschluss."""

    __tablename__ = "device_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("device_tokens.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    kind: Mapped[str] = mapped_column(String(32))   # z. B. devices/config, ingest/start, pair
    app_version: Mapped[str | None] = mapped_column(String(20))


class AppProtokoll(Base):
    """Technisches Protokoll zur Fehlersuche an der HUAWEI-Strecke Uhr -> Handy -> Server (Jan, 23.12.2026: „ich will genau
    wissen, ob die Wear Engine irgendwas bekommen hat, ob die Uhr sich da jemals gemeldet hat"). Ein Eintrag je Zeile.

    Nur Konten, die eine HUAWEI-Uhr verbinden (oder es versucht haben), und die Store-Testkonten — die Auswahl trifft die
    App (android/…/Protokoll.kt), niemand sonst schickt etwas. Kein Zugriffs-Protokoll: keine Orte, keine E-Mail, keine
    Tokens. Aufbewahrung app/protokoll.TAGE, mit dem Konto weg (loeschung.py leitet das aus dem Verweis auf users ab)."""

    __tablename__ = "app_protokoll"
    # Doppelt geschickte Zeilen (Antwort ging verloren) fallen hier heraus; Zeilen des Servers haben keine Nummer.
    __table_args__ = (UniqueConstraint("user_id", "kennung", "nr", name="uq_app_protokoll"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    empfangen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))   # Uhrzeit des Geraets (Uhr/Handy) bzw. des Servers
    # handy | uhr | vorab (Handy ohne Anmeldung, nur Store-Testkonten: Absender unbewiesen) | server (Anmeldeversuch)
    quelle: Mapped[str] = mapped_column(String(8))
    kennung: Mapped[str] = mapped_column(String(16), default="")    # zufaellig je App-Installation
    nr: Mapped[int | None] = mapped_column(BigInteger)              # laufende Nummer im Protokoll der App
    app_version: Mapped[str | None] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(String(400))


class DevicePairing(Base):
    """Reverse-Pairing: die UHR erzeugt einen Code (zeigt ihn an), der Web-Nutzer
    gibt ihn auf pumpfoil.org ein. Die Uhr pollt mit claim_token auf den Device-Token.
    Nötig, weil die Garmin-App keine Phone-Settings-Seite mehr hat."""

    __tablename__ = "device_pairings"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)       # auf der Uhr angezeigt
    claim_token: Mapped[str] = mapped_column(String(64), unique=True, index=True) # Geheimnis fürs Polling
    device_token: Mapped[str | None] = mapped_column(String(64))                  # gesetzt nach Claim
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))           # gesetzt nach Claim
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Von der Uhr bei pair-init gemeldet (die Uhr kennt ihre Plattform) -> beim Claim aufs
    # DeviceToken übernommen, damit z. B. eine Amazfit nicht als „Garmin" gelabelt wird.
    label: Mapped[str | None] = mapped_column(String(120))
    # Token, mit dem die Uhr VORHER verbunden war (pair-init, optional). Holt sie das neue Token
    # ab, wird das alte widerrufen — sonst bliebe die Uhr im alten Konto als Karteileiche stehen
    # (Konto-Wechsel ohne „erst dort entfernen", Jan 14.10.2026).
    old_token: Mapped[str | None] = mapped_column(String(64))
    platform: Mapped[str | None] = mapped_column(String(16))


class DeviceToken(Base):
    """Dauerhafter Token einer gepairten Uhr. Wird bei jedem Upload mitgeschickt."""

    __tablename__ = "device_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    label: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Zuletzt gemeldete App-Version der Uhr + Plattform (garmin/wear/apple) — beim Sync
    # übertragen, um im Web einen Update-Hinweis zu zeigen.
    app_version: Mapped[str | None] = mapped_column(String(20))
    platform: Mapped[str | None] = mapped_column(String(16))
    # Roh gemeldete Geräte-Part-Number (Garmin worldWidePartNumber) -> später
    # serverseitige Modell-Zuordnung (sobald echte Werte vorliegen).
    part_number: Mapped[str | None] = mapped_column(String(32))
    # Aufzeichnungsmodus PRO UHR (full|lite|gps). NULL = User-Default (settings_json).
    # Erlaubt getrennte Raten je Gerät (z. B. fēnix voll, FR55 sparsam).
    record_mode: Mapped[str | None] = mapped_column(String(8))
    # GNSS-Stufe PRO UHR (best|l1|two|gps). NULL = "best" (bisheriges Verhalten seit 1.0.75:
    # beste vom Geraet unterstuetzte Stufe). Mehr Systeme = bessere Abdeckung, aber messbar mehr
    # Akku — deshalb je Uhr einstellbar wie der Aufzeichnungsmodus (Jan, 16.08.), statt es fuer
    # alle gleich zu entscheiden. Die Uhr holt den Wert beim App-Start ueber /config.
    gnss_mode: Mapped[str | None] = mapped_column(String(8))
    # GPS nur um bewegte Abschnitte speichern (Garmin 96/128-KB-Uhren ab 1.0.92, Jan 09.10.2026):
    # None/True = an (Standard), False = jeden Punkt speichern. Je Uhr in „Meine Uhren".
    gps_sparen: Mapped[bool | None] = mapped_column(Boolean)
    # Bewegungsdaten in Garmins Aktivitaetsdatei (SensorLogger, Uhr ab 1.0.100): "auto" | "on" | "off"; NULL = nie angefasst
    # (dann schickt der Server nichts Neues). Getrennt vom Aufzeichnungsmodus, der unsere eigenen Bloecke regelt (21.11.2026).
    fit_accel: Mapped[str | None] = mapped_column(String(8))
    # Uhr-App ohne laufende Aufnahme verlassen (POST /devices/app-closed, Garmin ab 1.0.93): dann ist
    # „Meldung in der letzten Stunde" KEIN Hinweis auf eine laufende Aufnahme (devices._uhren_status).
    app_closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Erster GPS-Fix im Startbildschirm (POST /devices/position, Jan 15.10.2026): WANN und an welchem
    # Spot (<= 1 km). Die Koordinaten selbst werden NICHT gespeichert. pos_at gesetzt + pos_spot_id
    # NULL = kein bekannter Spot in der Naehe -> zaehlt nicht als „gerade am Pumpen" (devices._zustand).
    pos_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pos_spot_id: Mapped[int | None] = mapped_column(Integer)
    # Wassersperre dieser Uhr: "auto" (Uhr entscheidet) | "on" | "off"; None = Nutzer-Default.
    water_lock: Mapped[str | None] = mapped_column(String(8))
    # Wake-up-Beschleunigungssensor dieser Uhr (nur Wear OS, ab 1.2.33): "on" | "off";
    # None = Konto-Einstellung bzw. globaler Standard (api/devices.py, ACCEL_WAKEUP_DEFAULT).
    accel_wakeup: Mapped[str | None] = mapped_column(String(8))
    # Soft-Revoke: Token ungültig, Record bleibt (Session-Zuordnung + Historie erhalten).
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Canary der dynamischen Layouts: die Uhr setzt beim Aufnahme-Start ein Storage-Flag und
    # löscht es beim sauberen Ende. Liegt es beim App-Start noch da, ist die letzte Session
    # abgestürzt -> die Uhr fällt auf die statische Ansicht zurück UND meldet das hier beim
    # nächsten Config-Abruf. Der Server zählt es je MODELL (s. WatchModelFlag) und liefert
    # Layouts für dieses Modell dann per Default nicht mehr aus.
    layout_canary_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    layout_canary_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Voller Object Store der Uhr: seit 1.0.74 faengt die Uhr den fehlgeschlagenen Storage-Write
    # ab (vorher starb die App mit „IQ!") und meldet ihn beim naechsten Config-Abruf — MIT dem
    # gepufferten Volumen. Damit lernen wir die echte Store-Groesse je Modell, statt eine
    # Warnschwelle zu raten: eine Anzahl Sessions ist unbrauchbar (20 x 2 min = 0,7 MB gegen
    # 3 x 5 h = 10 MB). `storage_full_kb` ist das GROESSTE gemeldete Volumen dieser Uhr.
    storage_full_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    storage_full_kb: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    storage_full_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Lauf-Canary (Uhr ab 1.0.77): die App ist gestorben, OHNE dass es an einem der beiden
    # bekannten Faelle lag. Anlass 16.08.: eine Forerunner 55 stuerzte mit „IQ!" ab, und bei uns
    # kam nichts an — `layout_canary_count` und `storage_full_count` stehen bei ALLEN zwoelf FR55
    # im Bestand auf 0, weil beide Marken nur Layout-Faelle abdecken und obendrein `(:full)` sind
    # (im Lite-Build der speicherarmen Uhren gab es also gar keine).
    # `crash_phase` ist die zuletzt gemeldete Phase: 1 App-Start · 2 Leerlauf · 3 Aufnahme ·
    # 4 Upload. REINE DIAGNOSE — anders als der Layout-Canary schaltet das nichts ab, sonst
    # wuerde eine Uhr, die `onStop` nicht zuverlaessig ruft, sich selbst Funktionen abklemmen.
    crash_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    crash_phase: Mapped[int | None] = mapped_column(Integer)
    crash_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Speicherverbrauch der App, gemeldet von Amazfit ab 1.0.12 (`getPerformance`, Zepp OS
    # API_LEVEL 4.0). `mem_peak_kb` ist der GROESSTE je gemeldete Spitzenwert dieser Uhr,
    # `mem_total_kb` der Systemspeicher — eine Modell-Konstante, deshalb zuletzt gewinnt.
    #
    # WOZU (22.09.2026): Die Uhr eines Nutzers startete waehrend eines Uploads dreimal neu. Ob die App
    # dabei am Speicherlimit stand oder aus einem ganz anderen Grund starb, konnten wir nicht
    # sagen — wir hatten keine einzige Zahl dazu. Zusammen mit `crash_phase` beantwortet das
    # Paar genau diese Frage: wie nah war sie dran, und in welcher Phase.
    #
    # REINE DIAGNOSE wie die Marken darueber. Es haengt keine Abschaltung daran, und eine Uhr
    # ohne API_LEVEL 4.0 meldet einfach nichts — dann bleiben beide Werte 0.
    mem_peak_kb: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    mem_total_kb: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Vom Nutzer ausgeblendet: rein kosmetisch. Erneutes Pairing legt IMMER eine neue Zeile
    # an (devices.py), und Zeilen mit Sessions duerfen nicht weg (sonst verlieren die
    # Sessions ihre Geraete-Zuordnung). Ein Nutzer hatte dadurch 5 Eintraege fuer EINE Uhr
    # (Feedback 07.08. + 11.08.). Ausblenden loest das ohne Datenwanderung: die Uhr
    # funktioniert weiter, sie steht nur nicht mehr in der Liste.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="devices")


class Foil(Base):
    """Foil-Katalog (Stammdaten). Abgeleitetes (AR/CL/Drag/Power) wird gerechnet."""

    __tablename__ = "foils"
    __table_args__ = (UniqueConstraint("brand", "model", "size", name="uq_foil_variant"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    brand: Mapped[str] = mapped_column(String(60), index=True)
    model: Mapped[str] = mapped_column(String(80))
    size: Mapped[str] = mapped_column(String(20))
    span_cm: Mapped[float] = mapped_column(Float)
    area_cm2: Mapped[float] = mapped_column(Float)
    # NULL erlaubt (2026-08-20, Jan: „einfach leer lassen halt wenn unbekannt"). Die meisten
    # Hersteller veroeffentlichen die Profildicke nicht; wo sich auch aus der eigenen Baureihe
    # nichts ableiten laesst, ist eine Luecke ehrlicher als ein marken-fremder Bandmedian (die
    # Nachrechnung dieser Ableitung ergab r = 0,30 bei 3,14 pp Streuung). Alle Verbraucher pruefen
    # auf leer: der Rechner laesst solche Fluegel aus, die Uhr faellt auf die manuellen
    # Alarmgrenzen zurueck, die Liste zeigt „—" statt einer erfundenen Zahl.
    # 10.12.2026 (Jan): Luecken stattdessen per scripts/foil-dicke-schaetzen.py geschaetzt (t/c 0,12 auf die
    # Wurzel-Chord, je Streckungsband an echten Dicken kalibriert), immer mit thickness_estimated = true.
    thickness_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Dicke nicht aus Quelle, sondern geschätzt (t/c-Annahme) -> in der UI markieren.
    thickness_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Auch GEOMETRIE abgeleitet (Hersteller veröffentlicht nur eines von Fläche/Spannweite, der Rest
    # folgt aus der Streckung der Baureihe). Strenger als thickness_estimated: hier hängt die ganze
    # Leistungsrechnung dran. Gleiche Bedeutung wie das Feld bei Stab.
    specs_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    is_baseline: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    # DURCHSUCHBARE Zweitbezeichnungen, mit „|" getrennt, NICHT angezeigt.
    # Grund (Katalog-Bereinigung 17.08.): 4 von 7 Dopplungen entstanden, weil Nutzer den offiziellen
    # PRODUKTCODE eintippen — `SDW/375`, `150AR`, „Monobloc" — waehrend wir den Marketing-Namen
    # fuehren. Wer seinen Code nicht findet, legt einen privaten Eintrag an, und das Teil steht
    # zweimal im Katalog. Hier gepflegt, findet die Suche beides.
    aliases: Mapped[str | None] = mapped_column(String(300))



class Stab(Base):
    """Stabilizer-/Rear-Wing-**Bezeichnungen** (Marke/Modell/Größe), Aufbau wie der Foil-Katalog.

    Nur der Name zählt — genau die Bezeichnung, die der Nutzer auswählt und angezeigt bekommt
    („GONG Stab Trail L"). Die Größenbezeichnung ist herstellereigen (GONGs S/M/L = Kombi aus
    Schaftlänge UND Fläche) und wird wörtlich übernommen, nie interpretiert. span_cm/area_cm2
    bleiben als Altlast nullable, werden aber nicht mehr gepflegt (nichts rechnet damit).
    """

    __tablename__ = "stabs"
    __table_args__ = (UniqueConstraint("brand", "model", "size", name="uq_stab_variant"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # NULL = globaler Katalog (geseedet). Gesetzt = EIGENER Eintrag dieses Nutzers: die
    # Hersteller-Landschaft ist zu groß und ändert sich jährlich, deshalb kann jeder seinen
    # Stab selbst benennen (wie bei den Boards) statt auf den Katalog zu warten.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    brand: Mapped[str] = mapped_column(String(60), index=True)
    model: Mapped[str] = mapped_column(String(80))
    size: Mapped[str] = mapped_column(String(20))
    span_cm: Mapped[float | None] = mapped_column(Float)
    area_cm2: Mapped[float | None] = mapped_column(Float)
    specs_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    # Wie bei Foil: durchsuchbare Zweitbezeichnungen, „|"-getrennt, nicht angezeigt.
    aliases: Mapped[str | None] = mapped_column(String(300))



class Ausruestung(Base):
    """Weitere Ausruestung des Nutzers (28.11.2026): Wing, Kite, Parawing, Segel, Paddel, Sonstiges — wie die Boards
    KEIN Katalog und keine Vorschlaege, jeder pflegt seine eigene Liste (Jan: „ohne dass wir anfangen wieder alle 800
    Kitemarken selber zu recherchieren"). Typ aus fester Liste (app/api/ausruestung.TYPEN), damit Groessen vergleichbar
    bleiben; welche Typen eine Sportart anbietet, steht in data/sportarten.json („ausruestung")."""

    __tablename__ = "ausruestung"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    typ: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(80))
    groesse: Mapped[float | None] = mapped_column(Float)      # Einheit je Typ (m² bei Wing/Kite/Parawing/Segel)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Board(Base):
    """Board des Nutzers — KEIN Katalog (Recherche-Aufwand ≫ Nutzen), sondern eigene Einträge.

    Deshalb user-eigene Zeilen statt globaler Stammdaten; Volumen/Länge optional.
    """

    __tablename__ = "boards"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    volume_l: Mapped[float | None] = mapped_column(Float)
    length_cm: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class WatchModelFlag(Base):
    """Feature-Zustand je UHRENMODELL (Katalog-ID, z. B. "fenix7xpro").

    Selbstlernender Kill-Switch (Entscheidung Jan): Uhren melden einen ausgelösten Canary beim
    nächsten Config-Abruf; sind es ZWEI VERSCHIEDENE Uhren desselben Modells, liefert der Server
    dynamische Layouts für dieses Modell per Default nicht mehr aus. Diese Tabelle hält NUR den
    manuellen Override (`layouts_allowed`: True = erzwingen, False = sperren, NULL = automatisch),
    die Zählung kommt live aus `DeviceToken.layout_canary_count` — so gibt es keine doppelte
    Buchführung, die auseinanderlaufen kann.
    """

    __tablename__ = "watch_model_flags"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    layouts_allowed: Mapped[bool | None] = mapped_column(Boolean)
    note: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class WatchLayout(Base):
    """Ein frei gestaltetes Uhr-Layout (EINE Seite) — s. docs/setup-and-watch-layouts.md (F2).

    `elements` ist ein JSON-**Array von Arrays** im kompakten Format
    `[typ, x, y, size, color, flags, extra…]` — bewusst keine Dicts mit String-Keys, weil die Uhr
    das Server-JSON im Object Store cached und Object-Store-Volllauf ein bekannter Fehlerpfad ist.
    Koordinaten sind relativ 0…1000, also auflösungs- und formunabhängig (Katalog: 176×176 …
    454×454, round/rect/semioctagon).

    `authored_w/h/shape` = Displaygröße/Form, auf der das Layout ENTWORFEN wurde. Das ist ein
    Hinweis (Badge + Galerie-Filter), **keine Schranke**: kopieren und anpassen darf man jedes
    Layout, auch von einer anderen Größe oder Form.
    """

    __tablename__ = "watch_layouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    # on_foil = während des Laufs (beliebig viele Seiten) | off_foil = nach dem Lauf (eine)
    # | pause = Dümpeln zwischen den Läufen (eine).
    category: Mapped[str] = mapped_column(String(10), index=True)
    shape: Mapped[str] = mapped_column(String(12), default="round", server_default="round")
    bg_color: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    elements: Mapped[str] = mapped_column(Text, default="[]")
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    copied_from_id: Mapped[int | None] = mapped_column(ForeignKey("watch_layouts.id"))
    authored_w: Mapped[int | None] = mapped_column(Integer)
    authored_h: Mapped[int | None] = mapped_column(Integer)
    authored_shape: Mapped[str | None] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class KunstVorlage(Base):
    """Eine gespeicherte Einstellung des Media-Reiters „Kunst" (docs/MEDIA.md Teil C, Jan 29.11.2026): Stil, Farben,
    Tropfen … unter freiem Namen, optional in der Community geteilt — wie die Musik-Mixe (MusikMix). `cfg` ist
    geprueftes JSON (api/kunstvorlagen.py, `pruefe_cfg`). Keine Laufdaten: eine Vorlage passt auf jeden Lauf."""

    __tablename__ = "kunst_vorlagen"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    cfg: Mapped[str] = mapped_column(Text, default="{}")
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    geladen: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    exportiert: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # Video/Bild damit erzeugt (Zaehler)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class MusikMix(Base):
    """Eine gespeicherte Musik-Einstellung der Media-Ansicht (docs/MEDIA.md, Jan 24.11.2026): Stimmen, Vorlage,
    Effekte — unter freiem Namen, optional in der Community geteilt. `cfg` ist geprueftes JSON (api/mixe.py,
    `pruefe_cfg`): daraus wird bei jedem, der den Mix laedt, Strudel-Code — deshalb nur bekannte Felder und Werte.
    Keine Laufdaten: ein Mix passt auf jeden Lauf."""

    __tablename__ = "musik_mixe"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    cfg: Mapped[str] = mapped_column(Text, default="{}")
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    copied_from_id: Mapped[int | None] = mapped_column(ForeignKey("musik_mixe.id"))
    geladen: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # wie oft andere ihn geladen haben
    # wie oft andere ein Video MIT diesem Mix exportiert haben — der ehrlichere Zuspruch als „geladen" (Jan 24.11.).
    # Reiner Zaehler, kein Protokoll wer/wann (kein Analytics).
    exportiert: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChatMessage(Base):
    """Chat/Diskussion — gemeinsame Engine. scope = "session:<id>" | "spot:<name>"."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(140), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(String(2000))
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    report_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    # Antwort auf diese Nachricht (gleicher scope). Kein Fremdschluessel, s. db.py.
    reply_to_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ChatPhoto(Base):
    """Bild an einer Chat-Nachricht (Jan, 30.09.2026: Bilder im Community- und 1:1-Chat, vorerst
    nur fuer Admins). Hochgeladen VOR dem Senden (dann `message_id` leer), beim Senden an die
    Nachricht gehaengt. Datei wie bei Session-/Spot-Fotos: WebP ohne EXIF unter /media/chat/."""

    __tablename__ = "chat_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("chat_messages.id"), index=True, nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    url: Mapped[str] = mapped_column(String(255))
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChatReport(Base):
    """Meldung einer Chat-Nachricht (1× je Nutzer)."""

    __tablename__ = "chat_reports"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_chatreport"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class MediaReport(Base):
    """Meldung eines Fotos oder verlinkten Videos einer Session (1x je Nutzer und Medium), 12.11.2026 —
    api/medienmeldung.py. Ab 3 Meldungen wird das Medium gesperrt (blocked); erledigt_at setzt ein Admin."""

    __tablename__ = "media_reports"
    __table_args__ = (UniqueConstraint("art", "media_id", "user_id", name="uq_mediareport"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    art: Mapped[str] = mapped_column(String(8))                 # photo | video
    media_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    erledigt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChatLike(Base):
    """👍 auf eine Chat-Nachricht (1× je Nutzer). Zählung on-the-fly."""

    __tablename__ = "chat_likes"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_chatlike"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChatRoomState(Base):
    """Pro Nutzer & Chatraum: zuletzt gelesen, verlassen, Push-Abo (Unread/Leave/Subscribe)."""

    __tablename__ = "chat_room_state"
    __table_args__ = (UniqueConstraint("user_id", "scope", name="uq_chatroomstate"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scope: Mapped[str] = mapped_column(String(140), index=True)
    last_read_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    left: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    push: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PushSubscription(Base):
    """Web-Push-Subscription eines Browsers/Geräts (VAPID)."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(500), unique=True, index=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Session(Base):
    """Eine aufgezeichnete Foil-Session."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("device_tokens.id"))
    # SHA-256 der FIT-Bytes (für Duplikat-Erkennung beim Upload).
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)

    sport: Mapped[str] = mapped_column(String(40), default="pumpfoil")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gps_hz: Mapped[int] = mapped_column(Integer, default=1)
    accel_hz: Mapped[int] = mapped_column(Integer, default=25)
    accel_scale: Mapped[int] = mapped_column(Integer, default=2048)
    # Aufnahme-Platzierung, von der Uhr/App gemeldet: None/"" = Uhr am Handgelenk, "phone" = Handy
    # (Tasche/Hüfte, „Record on Phone"-Beta). Für spätere platzierungs-spezifische Pump-Analyse.
    placement: Mapped[str | None] = mapped_column(String(16))
    # Wer `placement = "board"` gesetzt hat: "auto" = die abschliessende Analyse (Brett-Automatik,
    # 15.10.2026), "nutzer" = der Besitzer selbst. NULL = nie angefasst. Eine Besitzer-Entscheidung
    # gewinnt immer — die Automatik setzt nur, solange hier NULL steht.
    placement_quelle: Mapped[str | None] = mapped_column(String(8))
    # „Ort verbergen" je Aufnahme. NULL = folgt der Einstellung im Profil (s. ORT_SICHTBARKEIT
    # unten und `hide_location` in api/settings.py). Versetzt wird erst bei der AUSGABE, die
    # gespeicherten Koordinaten bleiben echt — sonst waere der Schalter nicht umkehrbar.
    ort_sichtbarkeit: Mapped[str | None] = mapped_column(String(8))
    # Wie das HANDY auf dem Brett gedreht lag, in Grad um die Hochachse (0/90/180/270).
    # NULL/0 = so, wie die Geraeteachsen liegen. Noetig, weil sich das nicht messen laesst: die
    # Neigungs-Hauptachse (`kennzahlen.ausrichtung_deg`) findet die ACHSE, aber nicht die
    # Richtung — 14° und 194° sehen in den Daten gleich aus. Belegt an #9484: beim Dropstart
    # zeigte die Ansicht +43° Nase HOCH, tatsaechlich haengt das Brett dort rund 45° nach unten
    # (Jan, 21.09.). Der Versuch, die Richtung aus dem GPS zu holen (Vorwaerts-Beschleunigung
    # gegen dv/dt), lieferte -0,64 / -0,27 / +0,18 auf denselben Daten — unbrauchbar.
    attitude_rot_deg: Mapped[int | None] = mapped_column(Integer)
    # Puls-Diagnose, vom Recorder beim Abschluss gemeldet (optional, alte App-Versionen
    # schicken sie nicht). `hr_samples` = wie viele Pulswerte wirklich ankamen,
    # `hr_source` = wie sie zustande kamen ("active" | "passive" | "none").
    hr_samples: Mapped[int | None] = mapped_column(Integer)
    hr_source: Mapped[str | None] = mapped_column(String(16))
    # Messweg der Uhr (Wear ab 1.2.40): {"gps": "hs"|"lm", "gps_neu", "gps_wechsel", "accel"} als JSON.
    messweg_json: Mapped[str | None] = mapped_column(Text)
    # Aufnahme-Gerät (Modell + OS), von der App gemeldet — z. B. "Pixel 7 · Android 14" oder
    # "iPhone15,2 · iOS 17.5". Rein zur gezielten Fehlersuche (welches Telefon/OS).
    device_model: Mapped[str | None] = mapped_column(String(80))
    # App-Version, mit der DIESE Session aufgenommen wurde (z. B. "1.1.18", "1.0.69"). Bewusst auf
    # der Session und nicht nur am Gerät: DeviceToken.app_version wandert mit jedem Update weiter,
    # die Frage bei einer Fehlermeldung ist aber immer "welche Version war es DAMALS?". Anlass: ein
    # Nutzer meldete eine 25 h verzögerte Übertragung, und es war nicht feststellbar, ob er den
    # Apple-Watch-Upload-Fix aus 1.1.17 schon hatte. Quelle: Angabe des Clients beim Start, sonst
    # die letzte vom Gerät gemeldete Version (Uhren melden sie bei jedem Config-Abruf).
    app_version: Mapped[str | None] = mapped_column(String(20))
    # Öffentlicher Teilen-Token (unguessbar): gesetzt = jeder mit dem Link sieht die Session read-only
    # (ohne Login). Nur vom Besitzer erzeugbar/widerrufbar. None = nicht öffentlich geteilt.
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    # Wann der Teilen-Link erzeugt wurde — er laeuft nach teilen.GUELTIG ab (Jan, 29.10.2026).
    share_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # "recording" → Chunks kommen rein; "complete" → Rohdaten persistiert; "analyzed".
    status: Mapped[str] = mapped_column(String(20), default="recording")
    # "Session ausgewertet"-Push wurde für diese Session schon verschickt -> nie erneut pushen,
    # egal wie oft /complete (Retry/Watchdog) oder eine Re-Analyse feuert. Genau EINE Nachricht.
    # NULL/false = noch nicht benachrichtigt (pushbar), true = schon gepusht. Nullable, damit der
    # Altbestand-Backfill (bereits analysierte Sessions -> true) idempotent bleibt.
    analyzed_notified: Mapped[bool | None] = mapped_column(Boolean)
    total_chunks: Mapped[int | None] = mapped_column(Integer)
    # Erwartete Gesamt-Chunk-Zahl (gps+accel), von der Uhr beim /session-Start gemeldet — für die
    # Upload-Fortschrittsanzeige während GPS-first-Uploads (received/expected). NULL = unbekannt.
    expected_chunks: Mapped[int | None] = mapped_column(Integer)
    # Optionaler Zuschnitt (ms ab Session-Start). Gesetzt -> alle Analysen nutzen nur
    # [trim_start_ms, trim_end_ms] (z. B. Auto-Heimfahrt nach dem Foilen abschneiden).
    trim_start_ms: Mapped[int | None] = mapped_column(Integer)
    trim_end_ms: Mapped[int | None] = mapped_column(Integer)
    # Aussortierte Läufe als ZEITFENSTER (JSON-Liste von [start_ms, end_ms], ms ab
    # Session-Start wie trim_*). Bewusst Zeit statt Lauf-Index: Läufe werden bei jeder
    # Neuanalyse neu durchnummeriert, ein gespeicherter Index würde nach dem nächsten
    # Detektor-Update auf einen anderen Lauf zeigen. Wirkung: die Fenster fallen in der
    # Analyse aus den GPS-Daten (genau wie der Trim) -> Läufe/Zeit/Distanz/Pumps/Rekorde
    # stimmen automatisch. Kein Datenverlust: die Rohdaten bleiben, jederzeit umkehrbar.
    excluded_ranges: Mapped[str | None] = mapped_column(Text)
    # Kam der Zuschnitt von `maybe_auto_trim` (True) oder vom Nutzer (False)? Der Unterschied
    # entscheidet, wo Startversuche gezaehlt werden: bei einem AUTO-Zuschnitt ueber die ganze
    # Aufnahme (die Fehlversuche liegen ja genau davor), bei einem MANUELLEN nur innerhalb —
    # dort hat der Nutzer Autofahrten und vergessene Stopps ausdruecklich weggeschnitten
    # (Jan, 04.09.). NULL = unbekannt/kein Zuschnitt.
    trim_auto: Mapped[bool | None] = mapped_column(Boolean)
    # PAUSEN der Aufnahme als JSON-Liste [[t_session_ms, dauer_ms], …]. Die Uhr schickt sie im
    # `/complete`; NULL = die Aufnahme kannte keine Pause (oder eine alte App-Version).
    # WOZU: die Sample-Zeitachse (GPS-`t_ms`, Accel) ist AKTIVE Zeit — der Garmin-Recorder zieht
    # die Pausendauer ab, damit die Achse lueckenlos bleibt und `index = t·hz` gilt
    # (`SessionRecorder._elapsedMs`). Jede UHRZEIT-Anzeige rechnet aber `started_at + t` und lag
    # damit nach der ersten Pause um die gesamte Pausendauer zu frueh (gemeldet 10.09.2026: ein
    # Lauf um 10:00 stand als 09:08 in der Tabelle). Mit diesen Fenstern rechnet
    # `app/clockmap.py` Session-ms in Wanduhr-ms um — die Achse selbst bleibt unberuehrt, die
    # Analyse merkt nichts davon.
    pause_windows: Mapped[str | None] = mapped_column(Text)
    # Zurückgeholte Fremdkraft-Läufe (Erkennung v2): ZEITFENSTER wie excluded_ranges (JSON-Liste
    # von [start_ms, end_ms], ms ab Session-Start). Läufe in diesen Fenstern beurteilt die
    # Fremdkraft-Erkennung NICHT mehr — der Besitzer hat gesagt „der zählt doch". Bewusst dieselbe
    # Zeit-statt-Index-Mechanik wie oben (Läufe werden bei jeder Neuanalyse neu nummeriert).
    fremdkraft_keep: Mapped[str | None] = mapped_column(Text)
    # Was der Fahrer (oder ein Admin) VON HAND eingestellt hat: {gruppe: ISO-Zeit} (app/manuell.py, 13.11.2026). Beim
    # Verknuepfen zweier Aufnahmen derselben Fahrt gewinnt je Gruppe die juengere Aenderung von Hand.
    manuell_json: Mapped[str | None] = mapped_column(Text)
    # Weitere Ausruestung dieser Session (28.11.2026): JSON-Liste von Ausruestung.id, sortiert, z. B. "[12, 15]".
    # NULL = nichts eingetragen. Schnappschuss beim Anlegen aus dem Standard der Sportart (app/equipment_sport.py).
    ausruestung_json: Mapped[str | None] = mapped_column(Text)
    # „Auswertung festgehalten" (Jan, 11.11.2026): von Hand gesetzter Sonderfall — z. B. Laeufe, die wir nach
    # Pruefung zurueckgeholt haben (Kind/Anfaenger, die das Modell uebersieht). `run_analysis` rechnet solche Sessions
    # NICHT neu (Empfindlichkeit, Hintergrund-Neuauswertung, Detektor-Laeufe, Nutzer-Aktionen); nur ein Admin mit
    # `erzwingen`. Gesetzt per scripts/auswertung-festhalten.py, Grund in der Notiz.
    auswertung_fest: Mapped[bool | None] = mapped_column(Boolean, default=False)
    auswertung_fest_notiz: Mapped[str | None] = mapped_column(Text)
    # Einreichfrist des Performance-Boards (22.12.2026, app/perf_frist.py): Eingang beim Server, nur gesetzt, wo die Zeile
    # juenger ist als die Aufnahme (Zusammenfuehren/Teilen/Verknuepfen/Umzug), sonst gilt created_at. Ausnahme = Admin.
    eingang_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    perf_ausnahme: Mapped[bool | None] = mapped_column(Boolean)
    perf_ausnahme_notiz: Mapped[str | None] = mapped_column(Text)
    # Automatisch erkannte Autofahrten [[start_ms, end_ms, spitze_kmh], …] (Session-ms), von
    # run_analysis aus den Roh-GPS-Punkten gesetzt (analysis/autofahrt.py). Wirken wie aussortierte
    # Fenster, ausser der Nutzer hat sie per `fremdkraft_keep` zurueckgeholt (04.10.2026).
    auto_fahrten: Mapped[str | None] = mapped_column(Text)
    # Bevorzugt ein Ufer-/Venue-Name (leisure=sports_centre/marina/beach…), sonst der Gewässername.
    place_name: Mapped[str | None] = mapped_column(String(120))
    # Gewässername als Zusatz-Label (immer mitgenommen, wenn gefunden) — z. B. wenn place_name
    # ein Ufer-Venue ist, steht hier weiterhin der See/Fluss.
    place_water: Mapped[str | None] = mapped_column(String(120))
    # Repräsentative Koordinaten (Median der GPS-Punkte) — für die Spot-Karte.
    place_lat: Mapped[float | None] = mapped_column(Float)
    place_lon: Mapped[float | None] = mapped_column(Float)
    # Mit welchem Foil gefahren (Foil.id). null -> Standard-Foil des Nutzers.
    foil_id: Mapped[int | None] = mapped_column(ForeignKey("foils.id"))
    # Restliches Setup dieser Session — je null = Standard des Nutzers (settings_json).
    # Bewusst KEIN kombiniertes „Setup"-Objekt: man wechselt real meist nur Stab oder Shim.
    stab_id: Mapped[int | None] = mapped_column(ForeignKey("stabs.id"))
    mast_len_cm: Mapped[int | None] = mapped_column(Integer)
    shim_deg: Mapped[float | None] = mapped_column(Float)
    board_id: Mapped[int | None] = mapped_column(ForeignKey("boards.id"))
    # Fahrergewicht (kg) DIESER Session — Schnappschuss des Profilgewichts beim Anlegen, je Session
    # aenderbar (Nutzerwunsch 06.10.2026: Gewicht aendert sich, gehoert zum Setup). NULL = Profil
    # (Altbestand bewusst ohne Nachtrag, Jan). Rechnet die theoretische Leistung.
    rider_weight_kg: Mapped[int | None] = mapped_column(Integer)
    # Eigene Beschriftung des Besitzers (frei, max 30 Zeichen) + optionale YouTube-URL.
    caption: Mapped[str | None] = mapped_column(String(40))
    # LEGACY-SPIEGEL: erstes (ältestes, nicht geblocktes) SessionVideo — Quelle der Wahrheit
    # ist die session_videos-Tabelle (mehrere Videos pro Session). Bleibt für alte Clients
    # (Apps lesen/schreiben youtube_url via /meta) und die Session-Card-Vorschau gepflegt.
    youtube_url: Mapped[str | None] = mapped_column(String(255))
    # Zeitpunkt der Video-Verknüpfung (für „neueste Medien"-Sortierung im Community-Feed).
    youtube_added_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Soft-Delete: Tombstone bleibt erhalten (content_hash/started_at) -> blockt Reimport.
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Gehoert zu einer zusammengefuehrten Session: id der Ziel-Session (Quellen archiviert,
    # deleted=True). NULL = eigenstaendig. Siehe app/merge.py.
    merged_into: Mapped[int | None] = mapped_column(Integer)
    # Teil einer GETEILTEN Session: id des Originals (archiviert, deleted=True). NULL = nicht geteilt.
    # Siehe app/split.py.
    split_from: Mapped[int | None] = mapped_column(Integer, index=True)
    # Spot-Cluster (Track-Ueberlappung, siehe app/spots.py). NULL = kein/mehrdeutiger Spot
    # (dann steht in place_name der Gewaessername). Spots sind review-/mergebar (spots-Tabelle).
    spot_id: Mapped[int | None] = mapped_column(Integer, index=True)
    # Pumpfoil-Klassifikation (bei der Analyse gesetzt). NULL = noch nicht analysiert.
    is_pumpfoil: Mapped[bool | None] = mapped_column(Boolean)
    # Admin-Override der Klassifikation: NULL = automatisch (Detektor), False = zwangsweise
    # aussortiert („als hätte der Detektor es aussortiert" — kein Shadow-Ban, Besitzer sieht sie
    # im Aussortiert-Tab), True = zwangsweise Pumpfoil (für späteren Nutzer-Einspruch reserviert).
    # Überlebt Reanalysen (run_analysis wendet ihn nach der Klassifikation an).
    pumpfoil_override: Mapped[bool | None] = mapped_column(Boolean)
    # --- Sportart-Klassifikation durch MENSCHEN (docs/sport-classification.md) ---
    # Bewusst getrennt von is_pumpfoil/detection: die gehören dem Detektor und werden von jeder
    # Reanalyse überschrieben. Zwei Achsen, weil sie sich unterschiedlich verhalten:
    #   sport        = andere Sportart, aber GÜLTIGE Messung (wingfoil, kitefoil, surf_downwind,
    #                  sup_paddle, wake, efoil, foildrive, other) -> darf eigene Rekorde begründen
    #   data_quality = Müll/Dopplung (false_data, duplicate, test) -> zählt NIRGENDS
    # ACHTUNG: NICHT `sport` — das gibt es schon (Aktivitätstyp aus der Aufnahmedatei, weiter oben).
    # `sport_class` ist das MENSCHLICHE Urteil und eine andere Sache: die Uhr kann „surfing" melden,
    # während die Session tatsächlich Wingfoil war.
    sport_class: Mapped[str] = mapped_column(String(16), default="pumpfoil", server_default="pumpfoil")
    data_quality: Mapped[str] = mapped_column(String(16), default="ok", server_default="ok")
    # Wer hat den Wert gesetzt: default (Import) | auto (Erkennung) | owner | admin. „community"
    # gibt es NICHT — eine Fremdmeldung setzt keine Kategorie, sie stellt nur eine Frage (Jans
    # Vorgabe). „auto" ist die SCHWÄCHSTE Quelle: sie greift nur, solange kein Mensch geurteilt hat,
    # und jeder Mensch überstimmt sie ohne Umweg (siehe sessions.set_classification).
    sport_source: Mapped[str] = mapped_column(String(10), default="default", server_default="default")
    # Begründung der automatischen Einordnung (JSON: grund, hinweis, merkmale) — für den Hinweis an
    # den Nutzer, den Admin-Bereich und die Nachvollziehbarkeit. Nur gesetzt, wenn sport_source
    # jemals „auto" war; ein menschliches Urteil löscht es nicht (Historie).
    sport_auto_json: Mapped[str | None] = mapped_column(Text)
    # Zwei unabhängige Melder (oder der Besitzer selbst) -> unklassifiziert: erscheint in KEINER
    # Kategorie, bis Besitzer oder Admin zuordnet.
    needs_classification: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Widerspruch des Besitzers („war doch Pumpfoiling") -> Admin entscheidet.
    appeal_text: Mapped[str | None] = mapped_column(Text)
    appeal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Moderation: flagged = als unangemessen gemeldet -> in Community ausgeblendet,
    # bis ein Admin entscheidet. mod_ok = vom Admin freigegeben (nicht erneut flaggen).
    flagged: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    mod_ok: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # „Zuletzt geändert" — bumpt automatisch bei jedem UPDATE (Caption/Foil/Trim/Analyse-Rückschrieb)
    # und explizit bei Foto-Add/Delete. Basis fürs App-Caching (data_version): Apps laden nur nach,
    # was neuer ist als ihr Cache.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    user: Mapped["User"] = relationship(back_populates="sessions")
    chunks: Mapped[list["IngestChunk"]] = relationship(back_populates="session")
    result: Mapped["AnalysisResult | None"] = relationship(back_populates="session")
    labels: Mapped[list["Label"]] = relationship(back_populates="session")


class IngestChunk(Base):
    """Eingegangener Roh-Chunk (zum Tracking von Vollständigkeit/Resume)."""

    __tablename__ = "ingest_chunks"
    __table_args__ = (
        UniqueConstraint("session_id", "kind", "index", name="uq_chunk"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # "gps" | "accel"
    index: Mapped[int] = mapped_column(Integer)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["Session"] = relationship(back_populates="chunks")


class AnalysisResult(Base):
    """Ergebnis der serverseitigen Analyse (GPS-MVP, später Accel/ML)."""

    __tablename__ = "analysis_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), unique=True)
    algo_version: Mapped[str] = mapped_column(String(40))

    total_distance_m: Mapped[float | None] = mapped_column(Float)
    foiling_distance_m: Mapped[float | None] = mapped_column(Float)
    foiling_time_s: Mapped[float | None] = mapped_column(Float)
    max_speed_mps: Mapped[float | None] = mapped_column(Float)
    pump_count: Mapped[int | None] = mapped_column(Integer)
    avg_cadence_hz: Mapped[float | None] = mapped_column(Float)

    # GeoJSON-Track + Segment-Liste als JSON-Text (Pydantic serialisiert beim Lesen).
    track_geojson: Mapped[str | None] = mapped_column(Text)
    segments_json: Mapped[str | None] = mapped_column(Text)
    # Cache der persönlichen Auswertung JE EMPFINDLICHKEITS-PRESET (nur die != "normal", also
    # aktuell "light"/"attempts"): JSON {preset: {foiling_time_s, foiling_distance_m, num_runs,
    # segments}}. Einmal berechnet -> Umschalten OHNE Neurechnung. "normal" = kanonische Spalten
    # oben. Der Besitzer sieht sein Preset (v. a. die einzelnen LÄUFE auf der Karte), Community
    # nutzt immer die kanonischen (Standard-)Werte.
    sensitivity_json: Mapped[str | None] = mapped_column(Text)
    # Start-Erfolgsquote (nur diese Anzeige): Distanzen der attempts-Preset-Läufe als JSON-Liste
    # [distance_m, …] — lockerer Detektor (ab ~8 km/h, keine Landgänge), erfasst auch kurze Fehl-
    # startversuche, die die kanonische On-Foil-Erkennung nicht als Lauf zählt. ADDITIV, beeinflusst
    # KEINE anderen Stats/Rekorde. Wird bei jeder Analyse mitgeschrieben; für Altbestand per Backfill.
    start_attempts_json: Mapped[str | None] = mapped_column(Text)
    # Accel-Fenster (Pump/Glide/Idle) als JSON-Text (Phase 2).
    accel_windows_json: Mapped[str | None] = mapped_column(Text)
    # Brett-Lage je Lauf (nur Handy am Brett), mit Fingerabdruck der Eingaben — s. analysis/lage_cache.py.
    lage_json: Mapped[str | None] = mapped_column(Text)
    # Erweiterte Kennzahlen (Puls, Ø/Max/Min-Speed, Segment-Extreme …) als JSON.
    metrics_json: Mapped[str | None] = mapped_column(Text)
    # Kompakte Track-Vorschau: normalisierte Polylinien der Foiling-Läufe (ohne Karte),
    # als JSON {"w":..,"h":..,"lines":[[[x,y],...],...]} — für Mini-SVG in der Liste.
    track_preview: Mapped[str | None] = mapped_column(Text)

    # Denormalisierte Bestwerte je Session (für schnelle Community-Aggregate ohne
    # JSON-Parsing/Full-Scan). In run_analysis gesetzt.
    detection: Mapped[str | None] = mapped_column(String(20), index=True)
    num_runs: Mapped[int | None] = mapped_column(Integer)
    best_distance_m: Mapped[float | None] = mapped_column(Float, index=True)
    best_duration_s: Mapped[float | None] = mapped_column(Float)
    best_speed_mps: Mapped[float | None] = mapped_column(Float, index=True)
    best_glide_s: Mapped[float | None] = mapped_column(Float)
    best_distance_idx: Mapped[int | None] = mapped_column(Integer)
    best_duration_idx: Mapped[int | None] = mapped_column(Integer)
    best_speed_idx: Mapped[int | None] = mapped_column(Integer)
    best_glide_idx: Mapped[int | None] = mapped_column(Integer)
    max_pump_hz: Mapped[float | None] = mapped_column(Float)
    # Pump-/Gleit-Erkennung pg-1 (Weg B, 23.10.2026): ZUSAETZLICH gespeichert, die Spalten oben bleiben die
    # der bisherigen Zaehlung. Gesetzt von analysis/pumpgleit.stufe (nur zustaendige Sessions, sonst NULL);
    # welche Zahl die Ausgaben zeigen, entscheidet app/pumpgleit_anzeige.py (env PUMPGLEIT_ANZEIGE).
    pg_version: Mapped[str | None] = mapped_column(String(16))
    pg_pump_count: Mapped[int | None] = mapped_column(Integer)
    pg_avg_cadence_hz: Mapped[float | None] = mapped_column(Float)
    pg_best_glide_s: Mapped[float | None] = mapped_column(Float)
    pg_best_glide_idx: Mapped[int | None] = mapped_column(Integer)

    # Carve-Anzahl je Grad-Kategorie (s=90–180°, m=180–360°, l=>360°), lazy gecacht fürs
    # persönliche Home-Aggregat (/community/carve-stats). NULL = noch nicht berechnet -> beim
    # nächsten Aufruf einmalig aus GPS ermittelt + gespeichert. run_analysis setzt sie auf NULL
    # zurück (Trim/Reanalyse ändert Segmente -> Neuberechnung). Fixe Kategorien, kein User-Setting.
    # Puls-Anstieg im Lauf, lazy gecacht (wie carve_*). JSON:
    # {"60": {"med": 152, "n": 7}, "120": {…}, "300": {…}} — je Marke der MEDIAN des Hoechstpulses
    # bis Minute 1/2/5 ueber alle Laeufe, die so lange gedauert haben, plus deren Anzahl.
    # Zweck (Jan, 17.08.): der Trainingseffekt wird genau hier sichtbar — wer fitter wird, hat nach
    # zwei Minuten Pumpen einen niedrigeren Puls als vorher. Median statt Bestwert, weil ein
    # einzelner Ausreisser sonst die ganze Kurve verzieht.
    # NULL = noch nicht gerechnet; "{}" = geprueft, aber nichts zu holen (kein Puls / keine Laeufe)
    # -> wird nicht bei jedem Aufruf neu versucht. run_analysis setzt auf NULL zurueck.
    hr_by_min_json: Mapped[str | None] = mapped_column(Text)
    # Ø Puls nur ueber die Laeufe (Feedback Fahrer A, 01.11.2026): Cache {"v": 1, "avg": int|None}, api/sessions.py (Fall 2026-11-01-e)
    # _hr_foil; run_analysis setzt ihn zurueck.
    hr_foil_json: Mapped[str | None] = mapped_column(Text)

    # Erster Lauf-Start / letztes Lauf-Ende (UTC), von run_analysis gesetzt (app/laufzeiten.py, 03.11.2026) — fuer
    # Early Bird / Nachteule, ohne segments_json zu dekodieren. NULL = keine Laeufe oder noch nicht nachgetragen.
    lauf_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lauf_ende_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    carve_s: Mapped[int | None] = mapped_column(Integer)
    carve_m: Mapped[int | None] = mapped_column(Integer)
    carve_l: Mapped[int | None] = mapped_column(Integer)
    # Low End je Lauf (m/s, JSON-Liste; analysis/lowend.py) — Cache wie carve_*: NULL = noch nicht gerechnet.
    low_end_json: Mapped[str | None] = mapped_column(Text)
    # Tempo-Verteilung (Sekunden je 0,5 km/h auf dem Foil, Gleiten getrennt; analysis/tempo_hist.py) — Cache wie
    # low_end_json: NULL = noch nicht gerechnet.
    tempo_hist_json: Mapped[str | None] = mapped_column(Text)
    # Fliegende Sprints (analysis/sprint.py, 09.11.2026): Durchschnittstempo (m/s) des besten Fensters der Session ueber
    # 100/200/300 m bzw. 60 s. NULL = noch nicht gerechnet, 0 = kein gueltiges Fenster. Je Lauf in `sprint_json`.
    sprint_100m_mps: Mapped[float | None] = mapped_column(Float)
    sprint_200m_mps: Mapped[float | None] = mapped_column(Float)
    sprint_300m_mps: Mapped[float | None] = mapped_column(Float)
    sprint_60s_mps: Mapped[float | None] = mapped_column(Float)
    sprint_json: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["Session"] = relationship(back_populates="result")


class Label(Base):
    """Vom Nutzer auf der Website gesetztes Segment-Label (Trainingsdaten fürs ML)."""

    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    t_start_ms: Mapped[int] = mapped_column(Integer)
    t_end_ms: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(20))  # "pump" | "glide" | "not_foiling"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["Session"] = relationship(back_populates="labels")


class SessionVideo(Base):
    """Vom Besitzer verlinktes YouTube-Video zu einer eigenen Session (mehrere möglich).
    Das erste (älteste, nicht geblockte) Video wird zusätzlich nach Session.youtube_url
    gespiegelt (Legacy-Clients + Listen-Vorschau)."""

    __tablename__ = "session_videos"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    youtube_url: Mapped[str] = mapped_column(String(255))
    # Ursprungs-Session, falls dieses Video beim Zusammenfuehren uebernommen wurde
    # (fuer sauberes Auflösen -> Video wandert zurueck). NULL = original hier.
    merged_from_session_id: Mapped[int | None] = mapped_column(Integer)
    # Vom Admin geblockt -> aus Anzeige/Feed raus (Eintrag bleibt, kann freigegeben werden).
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Konto juenger als 7 Tage beim Anlegen -> nur der Uploader sieht es, bis ein Admin freigibt (medienfreigabe.py)
    freigabe_offen: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SessionLike(Base):
    """Like eines Nutzers auf eine (fremde oder eigene) Session."""

    __tablename__ = "session_likes"
    __table_args__ = (UniqueConstraint("user_id", "session_id", name="uq_like_user_session"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SessionVote(Base):
    """Community-Moderationssignal: 'fake' (sieht unecht aus) oder 'inappropriate'."""

    __tablename__ = "session_votes"
    __table_args__ = (UniqueConstraint("user_id", "session_id", "kind", name="uq_vote_user_session_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # "fake" | "inappropriate"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SessionPhoto(Base):
    """Vom Besitzer hochgeladenes Foto zu einer eigenen Session."""

    __tablename__ = "session_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    url: Mapped[str] = mapped_column(String(255))           # öffentliche /media-URL
    # Ursprungs-Session, falls dieses Foto beim Zusammenfuehren uebernommen wurde
    # (fuer sauberes Auflösen -> Foto wandert zurueck). NULL = original hier.
    merged_from_session_id: Mapped[int | None] = mapped_column(Integer)
    # Vom Admin geblockt -> aus Anzeige/Feed raus (Datei bleibt, kann freigegeben werden).
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Konto juenger als 7 Tage beim Anlegen -> nur der Uploader sieht es, bis ein Admin freigibt (medienfreigabe.py)
    freigabe_offen: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpotNote(Base):
    """Beschreibung EINES Nutzers zu EINEM Spot ("mein Spot" — Startstelle, Untergrund, Hinweise).

    Genau eine Zeile je (Nutzer, Spot) — deshalb der Unique-Index. Fremde koennen nicht
    ueberschreiben, jeder pflegt nur seine eigene; im Spot stehen alle untereinander, je Nutzer ein
    Abschnitt (Vorgabe Jan, 24.08.). Bewusst KEIN Sprachfeld und keine Struktur-Tags: Freitext
    genuegt, Spracherkennung waere geraten.

    `hidden` = durch eine Community-Meldung ausgeblendet (dieselbe Regel wie bei Sessions: EINE
    neue "unangemessen"-Meldung blendet aus, Ruecknahme blendet nie automatisch wieder ein);
    `mod_ok` = vom Admin geprueft und gegen Auto-Ausblenden geschuetzt.
    """

    __tablename__ = "spot_notes"
    __table_args__ = (UniqueConstraint("user_id", "spot_id", name="uq_spotnote_user_spot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    mod_ok: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpotNotePhoto(Base):
    """Foto zu einer Spot-Beschreibung. `sort` = Reihenfolge, die der Besitzer selbst festlegt.

    `from_session_photo_id` haelt fest, dass das Bild aus einem eigenen Session-Foto uebernommen
    wurde — die Datei wird dabei KOPIERT und nicht verlinkt: sonst reisst das Loeschen des
    Session-Fotos (das `delete_media` aufruft) das Spot-Bild mit, und der Nutzer wuerde nie
    verstehen, warum. Ein paar hundert Kilobyte sind der Preis dafuer.
    """

    __tablename__ = "spot_note_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("spot_notes.id"), index=True)
    url: Mapped[str] = mapped_column(String(255))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    from_session_photo_id: Mapped[int | None] = mapped_column(Integer)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpotNoteLike(Base):
    """Herzchen auf eine Spot-Beschreibung. Eigene Tabelle, weil `session_likes` an Sessions haengt."""

    __tablename__ = "spot_note_likes"
    __table_args__ = (UniqueConstraint("user_id", "note_id", name="uq_spotnote_like"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("spot_notes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpotNoteVote(Base):
    """Meldung "unangemessen" zu einer Spot-Beschreibung (Analogon zu SessionVote)."""

    __tablename__ = "spot_note_votes"
    __table_args__ = (UniqueConstraint("user_id", "note_id", name="uq_spotnote_vote"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("spot_notes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PasswordReset(Base):
    """Einmal-Token für Passwort-Reset per E-Mail (zeitlich begrenzt)."""

    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AdminAudit(Base):
    """Protokoll der Admin-/Moderationsaktionen (wer, was, woran, wann)."""

    __tablename__ = "admin_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(40))        # z. B. "session_delete", "user_block"
    target_type: Mapped[str] = mapped_column(String(20))   # "session" | "user" | "photo"
    target_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class WaterPolygon(Base):
    """Gecachte OSM-Wasserfläche je Ort (Raster ~111 m). Für Land/Wasser-Prüfung
    der Lauf-Endpunkte. rings_json="" = nachgeschlagen, kein Wasser gefunden."""

    __tablename__ = "water_polygons"

    id: Mapped[int] = mapped_column(primary_key=True)
    grid_key: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    rings_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Spot(Base):
    """Spot = Cluster sich überschneidender Foiling-Tracks (siehe app/spots.py).
    Der Name hängt hier (einmal geocodet / admin-korrigierbar), nicht an jeder Session.
    name=None → noch nicht benannt (Geocode-Retry). merged_into → Admin-Merge."""

    __tablename__ = "spots"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str | None] = mapped_column(String(120), index=True)  # Spot-Name (venue/water/manual)
    name_source: Mapped[str | None] = mapped_column(String(12))        # "venue" | "water" | "manual"
    water_name: Mapped[str | None] = mapped_column(String(120))        # Gewässer-Label
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    poly_wkt: Mapped[str | None] = mapped_column(Text)                 # gepuffertes Cluster-Polygon (lat/lon-WKT)
    # Stadtteil/Ortslage als UNTERSCHEIDUNGS-Label (nicht als Name!). Warum getrennt vom Namen:
    # Spots am selben Ort bekommen einen Zaehler ("Berlin 3", "Berlin 4"), und im Auswahlfeld sind
    # die nicht auseinanderzuhalten. Das Gewaesser waere das bessere Label, fehlt aber bei 17 von
    # 21 solcher Spots (Overpass antwortet dieser VM oft nicht) — der Stadtteil kommt zuverlaessig
    # von Nominatim ("Tegel", "Wannsee") und genau so benennt ihn auch ein Einheimischer.
    # BEWUSST nicht im Spot-NAMEN (places.py, "Paris-Lektion": Mikro-Viertel als Name ist Muell).
    area_name: Mapped[str | None] = mapped_column(String(120))
    # Marker auf der Karte von Hand gesetzt (15.11.2026, Wunsch eines Nutzers: der Spot liegt an der Mole, die Starts
    # am Strand). Leer = Mittel der Session-Startpunkte wie bisher (community._spot_eintraege).
    marker_lat: Mapped[float | None] = mapped_column(Float)
    marker_lon: Mapped[float | None] = mapped_column(Float)
    merged_into: Mapped[int | None] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class OAuthIdentity(Base):
    """Verknüpfung eines externen OAuth-Kontos (Google/Apple/Strava/Garmin) mit
    einem lokalen User. provider+subject ist eindeutig."""

    __tablename__ = "oauth_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_oauth"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20), index=True)  # google|apple|strava|garmin
    subject: Mapped[str] = mapped_column(String(191))             # stabile User-ID beim Provider
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Feedback(Base):
    """Nutzer-Feedback aus dem globalen Feedback-Widget. Speichert Text + die
    Ansicht/URL, auf die es sich bezieht. Nur im Admin-Bereich sichtbar."""

    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text)   # TEXT seit 28.10.2026, Grenze in api/feedback.py MAX_LEN
    url: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # ⭐ = fürs Testimonial-Archiv markiert (Werbe-Zitate): überlebt „Alle löschen".
    # Vor ÖFFENTLICHER Nutzung eines Zitats den Autor fragen (Privacy) — Namen nie ungefragt publizieren.
    starred: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Geloescht = nur ausgeblendet (Jan 17.12.2026: „bau feedback loeschen mal auf soft-delete um"). Zeile und Anhaenge
    # bleiben, Admin-Liste/Zaehler/Posteingang sehen sie nicht mehr. Die Kontoloeschung (loeschung.py) loescht weiter hart.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SocialChannel(Base):
    """Der EINE Social-Media-Kanal eines Nutzers fuer den Community-Feed (Jan, 30.08.).

    Zwei URL-Felder mit Absicht: `url` ist der freigegebene Kanal und bleibt live, `pending_url`
    ist eine Aenderung, die auf Jans Freigabe wartet. Erst beim Genehmigen ersetzt sie die alte —
    so kann niemand einen freigegebenen Kanal still gegen etwas anderes tauschen.

    `channel_id` ist die aufgeloeste YouTube-Kennung (UC…). Aufgeloest wird EINMALIG bei der
    Freigabe ueber die Kanalseite (Browser-Kennzeichner + Weiterleitungen folgen, der Treffer
    steht als `channel/UC…` im HTML). Danach haengt der Abruf nur noch am stabilen RSS-Feed.
    """

    __tablename__ = "social_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    # Freigegeben und live. NULL = es gibt (noch) keinen freigegebenen Kanal.
    url: Mapped[str | None] = mapped_column(String(255))
    channel_id: Mapped[str | None] = mapped_column(String(64))
    # Eingereicht, wartet auf Freigabe. Ersetzt bei der Freigabe url/channel_id.
    pending_url: Mapped[str | None] = mapped_column(String(255))
    pending_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Abgelehnt -> Grund fuer den Nutzer sichtbar (er soll wissen, warum).
    rejected_reason: Mapped[str | None] = mapped_column(String(200))
    # Vom Admin geblockt: der Kanal bleibt stehen, faellt aber aus dem Feed (wie session_videos).
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Letzter erfolgreicher RSS-Abruf (Diagnose: haengt ein Kanal, sieht man es hier).
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SocialItem(Base):
    """Ein Video aus dem Feed eines freigegebenen Kanals.

    Wird NIE geloescht: der RSS-Feed zeigt nur die letzten 15, was wir einmal geholt haben,
    bleibt stehen. Genau daraus entsteht die Historie (Jan, 30.08.). `external_id` ist eindeutig,
    das stuendliche Abholen ist damit ein simpler Upsert."""

    __tablename__ = "social_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(16), default="youtube")
    external_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    url: Mapped[str] = mapped_column(String(255))
    title: Mapped[str | None] = mapped_column(String(300))
    thumb_url: Mapped[str | None] = mapped_column(String(255))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    # Einzelnes Video geblockt (der Kanal darf bleiben).
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    reports: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FeedbackAttachment(Base):
    """Anhang an einer Feedback-Meldung (Screenshot oder Log-Datei).

    Bewusst NICHT unter `media_dir`: Feedback enthaelt oft Kontodaten, Fehlermeldungen oder
    Screenshots mit fremden Namen. Die Dateien liegen unter `data_dir/feedback/` und sind nur
    ueber eine Admin-Route abrufbar — nicht ueber `/media`, das statisch ausgeliefert wird.

    Bilder werden beim Annehmen NEU KODIERT (WebP): das entfernt eingebettete Skripte, Zusatzdaten
    und EXIF-Geokoordinaten. Textdateien werden als reiner Text abgelegt und nur mit
    `Content-Disposition: attachment` und `text/plain` ausgeliefert, damit ein als `.txt` getarntes
    HTML im Browser des Admins nichts anrichten kann."""

    __tablename__ = "feedback_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    feedback_id: Mapped[int] = mapped_column(ForeignKey("feedback.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))          # image | text
    stored: Mapped[str] = mapped_column(String(120))       # Dateiname unter data_dir/feedback/
    filename: Mapped[str | None] = mapped_column(String(120))   # Originalname, nur zur Anzeige
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PolarLink(Base):
    """Verknüpfung eines Nutzers mit Polar AccessLink: gespeichertes Access-Token +
    die Polar-User-ID (x_user_id), um dessen Trainings (TCX) abzurufen und als Sessions
    zu importieren. Ein Link pro Nutzer."""

    __tablename__ = "polar_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    polar_user_id: Mapped[str] = mapped_column(String(40), index=True)  # x_user_id von Polar
    access_token: Mapped[str] = mapped_column(Verschluesselt())             # langlebiges AccessLink-Token
    member_id: Mapped[str] = mapped_column(String(64))                 # von uns vergebene member-id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Wie oft hintereinander eine Exercise-Transaktion NICHT bestaetigt wurde, weil ein Training
    # hart gescheitert ist (s. polar._pull_import). Nach MAX_OFFENE_VERSUCHE geben wir sie
    # trotzdem frei, damit die Warteschlange nicht dauerhaft klemmt.
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    # Anbieter hat den Zugang endgueltig abgelehnt (19.10.2026, wie COROS): Nutzer hat ihn dort
    # entzogen o. ae. Gesetzt beim Ablehnen, geleert bei jedem Erfolg und beim Neu-Verbinden.
    # /status meldet dann expired -> Oberflaeche zeigt „Verbindung abgelaufen“ + Neu verbinden.
    zugang_abgelehnt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncProgress(Base):
    """Fortschritt eines laufenden Imports aus einem verknuepften Konto — je Nutzer und Anbieter.

    Warum in der DB und nicht im Prozess (Jan, 07.09.): der Sync laeuft synchron, und bei einem
    langsamen Anbieter sieht der Nutzer minutenlang nur einen deaktivierten Knopf ohne jede
    Meldung — genau so passiert, als Polar zwei Trainings lieferte. Der Uhr-Upload zeigt seit
    immer „x von y", das Gleiche gehoert hierher.

    Der Zustand MUSS in der DB stehen: uvicorn laeuft mit vier Arbeitsprozessen, die Abfrage des
    Fortschritts landet also fast sicher in einem anderen Prozess als der laufende Sync.
    """

    __tablename__ = "sync_progress"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_sync_progress"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    laeuft: Mapped[bool] = mapped_column(Boolean, default=False)
    gesamt: Mapped[int] = mapped_column(Integer, default=0)
    fertig: Mapped[int] = mapped_column(Integer, default=0)
    schritt: Mapped[str | None] = mapped_column(String(64))   # was gerade passiert
    gestartet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    beendet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Schlusssatz fuer die Oberflaeche („2 importiert, 1 doppelt" bzw. die Fehlermeldung). Der
    # Aufruf ist ja längst beantwortet, wenn der Lauf fertig wird — ohne dieses Feld erfaehrt
    # der Nutzer das Ergebnis nie.
    ergebnis: Mapped[str | None] = mapped_column(String(300))
    # Dasselbe Ergebnis noch einmal als JSON. Der Text ist fuer den Notfall; die Oberflaeche
    # braucht die Struktur, um die Gruende in der Sprache des Nutzers zu benennen (Suunto sagt
    # z. B. „3 zu kurz, 1 doppelt" — als fertiger Satz vom Server waere das englisch/deutsch
    # gemischt und nicht uebersetzbar).
    ergebnis_json: Mapped[str | None] = mapped_column(Text)


class ImportSportPref(Base):
    """Welche Sportart-Modi eines verknuepften Kontos wir fuer diesen Nutzer importieren.

    Warum das noetig ist (Jan, 07.09.2026): fuer Pumpfoil gibt es auf keiner Uhr einen eigenen
    Modus, also stellen die Leute irgendetwas ein — Flatwater, Speedsurfing, sogar Radfahren
    (nachgezaehlt: 8 Suunto-Sessions kamen als „cycling" herein und waren echtes Pumpfoilen).
    Eine feste Liste erlaubter Sportarten waere damit ein Verlustgeschaeft: sie wuerde genau die
    Leute aussieben, die einen ungewoehnlichen Modus benutzen, und zwar unbemerkt, weil wir die
    Datei nie gesehen haetten.

    Deshalb umgekehrt: wir merken uns, was der Nutzer TATSAECHLICH uebertraegt, zeigen ihm genau
    diese Modi zum Abwaehlen — und importieren im Zweifel. Ein neu auftauchender Modus steht auf
    `importieren = True`, bis der Nutzer etwas anderes sagt.

    `sport_key` ist der Schluessel des ANBIETERS (COROS-Sportcode, Suunto-`activityId`, Polar-
    Sportname), nicht unsere Sportart: nur damit laesst sich schon aus der Liste entscheiden, ob
    ein Download sich lohnt. `label` ist der lesbare Name fuer die Oberflaeche.
    """

    __tablename__ = "import_sport_prefs"
    __table_args__ = (UniqueConstraint("user_id", "provider", "sport_key",
                                       name="uq_import_sport_pref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(16), index=True)   # coros | suunto | polar
    sport_key: Mapped[str] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(String(64))
    importieren: Mapped[bool] = mapped_column(Boolean, default=True)
    # Nur Modi MIT GPS gehoeren in die Oberflaeche (Jan): eine Hallenaufnahme kann man nicht
    # auswerten, sie waere dort eine Zeile ohne Sinn. Bleibt None, solange wir es nicht wissen.
    hat_gps: Mapped[bool | None] = mapped_column(Boolean)
    gesehen: Mapped[int] = mapped_column(Integer, default=0)
    zuerst_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    zuletzt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CorosMcpLink(Base):
    """Verknüpfung eines Nutzers mit dem COROS **MCP-Server** (`app/api/coros_mcp.py`).

    Getrennt von `coros_links`: das ist der klassische Partner-Weg (Push per Webhook, offener
    Antrag). Der MCP-Weg braucht weder Vertrag noch Client-Secret — nur OAuth mit PKCE, und
    er liefert die FIT-Dateien auf Abruf. Beide Wege sollen sich nicht ins Gehege kommen,
    deshalb eine eigene Tabelle statt zusätzlicher Spalten mit anderer Bedeutung."""

    __tablename__ = "coros_mcp_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    access_token: Mapped[str] = mapped_column(Verschluesselt())
    refresh_token: Mapped[str] = mapped_column(Verschluesselt())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PumpTruth(Base):
    """Vom Owner/Admin getappte echte Pump-Zeitpunkte (Tap-to-Label in der Play-Ansicht,
    synchron zum Video). Ground Truth zur Validierung + zum Training der Pump-Erkennung.
    t_ms = ms ab Session-Start. run_idx optional (pro Lauf getappt). take = Durchlauf-Nr.
    (derselbe Lauf kann mehrfach getappt werden -> Vergleich/Konsens, Start-Offset rauskalibrieren)."""

    __tablename__ = "pump_truth"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    t_ms: Mapped[int] = mapped_column(Integer)
    run_idx: Mapped[int | None] = mapped_column(Integer)
    take: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class CorosLink(Base):
    """Verknüpfung eines Nutzers mit der COROS Open API. Workouts kommen per Push
    (Abschnitt 5.3): COROS POSTet Summaries inkl. fitUrl, wir laden die .fit und
    importieren sie. open_id ist die COROS-User-ID (Mapping Push -> unser Nutzer).
    access_token/refresh_token für deauthorize + optionalen Pull. Ein Link pro Nutzer."""

    __tablename__ = "coros_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    open_id: Mapped[str] = mapped_column(String(64), index=True)        # COROS openId
    access_token: Mapped[str] = mapped_column(Verschluesselt())             # gültig 30 Tage
    refresh_token: Mapped[str] = mapped_column(Verschluesselt())            # läuft nie ab
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GarminLink(Base):
    """Verknuepfung mit dem Garmin Connect Developer Program (Starter Access, freigegeben 05.11.2026; app/api/garmin.py).
    Garmin pusht neue Aktivitaeten an uns, `garmin_user_id` ordnet sie dem Nutzer zu. Access-Token gilt einen Tag, das
    Refresh-Token drei Monate und wird bei jeder Erneuerung ersetzt. Ein Link pro Nutzer."""

    __tablename__ = "garmin_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    garmin_user_id: Mapped[str] = mapped_column(String(64), index=True)
    access_token: Mapped[str] = mapped_column(Verschluesselt())
    refresh_token: Mapped[str] = mapped_column(Verschluesselt())
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Freigaben des Nutzers in Garmin Connect (kommagetrennt, z. B. ACTIVITY_EXPORT); ohne ACTIVITY_EXPORT kommt nichts.
    permissions: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Zeitpunkt des letzten Verbindens (auch erneut verbunden) — fuer verspaetete Abmeldungen der alten Verbindung.
    verbunden_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SuuntoLink(Base):
    """Verknüpfung eines Nutzers mit der Suunto Cloud API (OAuth2). accessToken läuft
    täglich ab (expires_in 86400) -> refresh_token. Workouts werden gezogen und je FIT
    importiert (fitimport/import_parsed_session). Ein Link pro Nutzer."""

    __tablename__ = "suunto_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    access_token: Mapped[str] = mapped_column(Verschluesselt())                    # JWT
    refresh_token: Mapped[str] = mapped_column(Verschluesselt())                   # JWT (>255 Zeichen!)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Suunto-Username (aus dem Token-Response, Feld "user") — für die Webhook-Zuordnung
    # (Notification enthält den Username, nicht unsere user_id).
    suunto_username: Mapped[str | None] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Anbieter hat den Zugang endgueltig abgelehnt (19.10.2026, wie COROS): Nutzer hat ihn dort
    # entzogen o. ae. Gesetzt beim Ablehnen, geleert bei jedem Erfolg und beim Neu-Verbinden.
    # /status meldet dann expired -> Oberflaeche zeigt „Verbindung abgelaufen“ + Neu verbinden.
    zugang_abgelehnt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SuuntoPending(Base):
    """Workouts, die uns Suunto gemeldet hat, die wir aber (noch) nicht holen konnten.

    Grund ist fast immer das Wochen-Kontingent der Developer-API (200 Aufrufe fuer ALLE Nutzer
    zusammen, Antwort 403 „Out of call volume quota"). Bisher war so ein Ping verloren: Suunto
    schickt ihn nicht noch einmal, und einen periodischen Sync gibt es nicht. Jetzt landet der
    Schluessel hier und wird nachgeholt, sobald wieder Kontingent da ist.

    Eintraege verschwinden nach erfolgreichem Import; `tries` deckelt endlose Wiederholungen bei
    einem dauerhaft kaputten Workout.
    """

    __tablename__ = "suunto_pending"
    __table_args__ = (UniqueConstraint("user_id", "workout_key", name="uq_suunto_pending"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    workout_key: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_try_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(200))


class StravaLink(Base):
    """Verknüpfung eines Nutzers mit der Strava API (OAuth2). access_token läuft alle 6h ab
    (expires_at = absoluter Unix-Stempel) -> refresh_token (langlebig). Aktivitäten werden
    gezogen und aus den GPS-Streams (latlng/time/velocity) als Session importiert — Strava
    bietet KEINEN FIT-Download über die API. Ein Link pro Nutzer."""

    __tablename__ = "strava_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    access_token: Mapped[str] = mapped_column(Verschluesselt())
    refresh_token: Mapped[str] = mapped_column(Verschluesselt())
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    athlete_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NewsBanner(Base):
    """Singleton (id=1): Inhalt + Version des Willkommens-/News-Banners der PWA.
    Wird per API abgefragt; die PWA vergleicht `version` mit ihrem localStorage-Wert
    und zeigt den Banner, wenn `enabled` und version > weggeklickte Version. So lässt
    sich News posten, ohne die PWA neu zu bauen — nur `version` bumpen / `text_json` ändern.
    text_json = JSON {lang: text} (de/gsw/de-AT/en/fr/it/es), Fallback auf 'de'."""

    __tablename__ = "news_banner"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    text_json: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpeicherStand(Base):
    """Wie viel Platz das Projekt belegt — EINE Zeile je Tag, fuer den Verlauf.

    Warum eine Tabelle und nicht bei jedem Aufruf gemessen: `server/data` besteht aus rund
    620.000 Dateien (GPS-Haeppchen, Accel-Rohdaten, Original-Uploads). Sie zu summieren dauert
    ~1,7 s und liest das halbe Verzeichnis — das darf nicht am Oeffnen einer Admin-Seite haengen.
    Der Zeitgeber schreibt einmal taeglich, der Bildschirm liest die letzte Zeile.

    `db_tabellen_json` haelt die groessten Tabellen als [[name, bytes], …]. Ohne die sagt eine
    wachsende Datenbank nur, DASS sie waechst; mit ihr sieht man, wo (aktuell:
    `analysis_results` 278 MB, `ingest_chunks` 56 MB von 360 MB).
    """

    __tablename__ = "speicher_stand"

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[date] = mapped_column(Date, unique=True, index=True)
    db_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    db_tabellen_json: Mapped[str | None] = mapped_column(Text)
    data_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    data_dateien: Mapped[int] = mapped_column(Integer, default=0)
    media_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    media_dateien: Mapped[int] = mapped_column(Integer, default=0)
    # Zum Einordnen: was das Projekt belegt, ist ohne die Plattengroesse keine Aussage.
    platte_belegt: Mapped[int] = mapped_column(BigInteger, default=0)
    platte_gesamt: Mapped[int] = mapped_column(BigInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChangelogItem(Base):
    """EIN Punkt des oeffentlichen Changelogs — eine Zeile je Punkt, mit Datum.

    Warum eine Zeile je PUNKT und nicht je Tag: genau daran lag der Fehler, der das hier
    ausgeloest hat. Die Liste stand fest im PWA-Code, und am 07.09.2026 stand dort der
    7. September zweimal und der 6. dreimal — jede Aenderung brauchte ausserdem einen
    Neubau der PWA. Mit dieser Form ist ein doppeltes Datum strukturell unmoeglich: die API
    gruppiert nach `tag`, es kann also gar nicht zwei Ueberschriften fuer denselben Tag geben.
    Und ein neuer Punkt ist eine INSERT-Zeile, kein Deploy.

    `tag` ist ein echtes Datum (nicht „September 7, 2026"), damit Sortierung und
    Formatierung stimmen; die Anzeige formatiert der Client in seiner Sprache.
    `pos` ordnet innerhalb eines Tages, kleinste Zahl zuerst.
    `img` ist der optionale Bildpfad, den einzelne Punkte tragen (wie bisher `{text, img}`).
    `entwurf` haelt einen Punkt zurueck, bis die zugehoerige Version wirklich draussen ist —
    bisher musste man dafuer den Text in `appmeta.IN_REVIEW` parken und spaeter abschreiben.
    """

    __tablename__ = "changelog_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[date] = mapped_column(Date, index=True)
    pos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    text: Mapped[str] = mapped_column(Text)
    img: Mapped[str | None] = mapped_column(String(200))
    img_alt: Mapped[str | None] = mapped_column(String(200))
    entwurf: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Mit WELCHER Version je Plattform kommt dieser Punkt heraus? JSON, z. B.
    # {"ios": "1.1.31", "android": "1.1.26", "wear": "1.2.26"}. Leer/NULL heisst „gilt ueberall
    # sofort" — Web- und Serveraenderungen sind mit dem Deploy da, und fuer die 52 historischen
    # Punkte laesst sich das nicht mehr sauber rekonstruieren (bewusst leer statt geraten).
    #
    # Wozu: Jans Idee (07.09.2026) — die Apps sollen zeigen, welche Version LAEUFT und welche
    # Funktionen ein Update BRINGT. Die Rechnung „ist diese Version neuer als meine" macht damit
    # der Server an einer Stelle, nicht jede der vier Apps fuer sich; die Live-Version je
    # Plattform kennt er schon aus `appmeta._APP_META`.
    versionen: Mapped[str | None] = mapped_column(Text)
    # „punkt" = eine Funktion/Korrektur, wie bisher. „ereignis" = ein Schritt im Store-Lauf
    # („zur Pruefung eingereicht", „freigegeben"). Getrennt, weil beides verschieden gelesen wird:
    # ein Punkt sagt, was du kannst, ein Ereignis sagt, wo eine Fassung gerade steht.
    #
    # Idee von Jan (18.09.2026): „immer wenn ein neues Release in einem der Stores eingeliefert
    # wurde, also nur kurz Android Release Version 1.2.3 zur Pruefung eingereicht … genauso auch,
    # wann irgendeine Version approved wurde. Dann hat man da auch schoen die Historie." Die
    # Tabelle oben auf /changelog zeigt naemlich nur den JETZIGEN Stand — sobald eine Fassung live
    # geht, verschwindet die Einreichung daraus spurlos, und wie lange eine Pruefung gedauert hat,
    # ist danach nirgends mehr zu sehen.
    #
    # `versionen` traegt bei einem Ereignis die betroffene Fassung (z. B. {"android": "1.1.30",
    # "wear": "1.2.30"}) — damit steht die Nummer strukturiert da und nicht nur im Text.
    art: Mapped[str] = mapped_column(String(16), default="punkt", server_default="punkt")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserBlock(Base):
    """1:1-Chat: blocker_id hat blocked_id blockiert -> keine Direktnachrichten mehr
    zwischen den beiden (in beide Richtungen geprüft). Melden bleibt davon unberührt."""

    __tablename__ = "user_blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id", name="uq_user_block"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    blocker_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    blocked_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Friendship(Base):
    """Freundschaft zwischen zwei Nutzern (Jan, 15.10.2026). EINE Zeile je Paar, `user_lo` < `user_hi`.

    Gegenseitig mit zwei Zustimmungen: die Anfrage ist die Zustimmung des Anfragenden, die
    Bestaetigung die des anderen. Erst bei `status = "accepted"` gibt der Server etwas heraus
    (app/freunde.py, `freund_ids`). `declined` bleibt stehen, damit eine neue Anfrage erst nach
    `freunde.SPERRE_NACH_ABLEHNUNG` moeglich ist — der Anfragende sieht davon nichts (weiter
    „angefragt"). Beenden loescht die Zeile."""

    __tablename__ = "friendships"
    __table_args__ = (UniqueConstraint("user_lo", "user_hi", name="uq_friendship_pair"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_lo: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    user_hi: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(10), default="pending")   # pending|accepted|declined|withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessionTransfer(Base):
    """Übertragung einer Session an einen anderen Nutzer (z. B. Uhr verliehen, der andere ist
    gefahren). Absender (from_user_id) initiiert → Empfänger (to_user_id) nimmt an, dann wandert
    die Eigentümerschaft (Session.user_id = to_user_id). status: pending|accepted|declined|cancelled.
    Höchstens eine offene (pending) Übertragung je Session."""

    __tablename__ = "session_transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    to_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RateEvent(Base):
    """Ein Treffer für den Rate-Limiter (DB-gestützt → worker-übergreifend konsistent bei
    mehreren uvicorn-Prozessen). `key` = "<scope>:<ip>" bzw. "<scope>:u<uid>:<stufe>".
    Sliding-Window: pro Prüfung alte Einträge des Keys löschen + im Fenster zählen."""

    __tablename__ = "rate_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class ReanalysisProgress(Base):
    """Fortschritt der Hintergrund-Reanalyse je Nutzer (DB → jeder Worker kann ihn lesen/schreiben)."""

    __tablename__ = "reanalysis_progress"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    running: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    done: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RecordSnapshot(Base):
    """Aktuelle Bestmarke je (Metrik, Scope, Fenster). Wird vom täglichen Snapshot-Job gepflegt.
    key = "<metric>|<scope>|<window>" (scope = "global" oder "spot:<spot_id>"; window = 10d|30d|365d|all)."""

    __tablename__ = "record_snapshots"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    value: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RecordEvent(Base):
    """Log: jede echte Verbesserung einer Bestmarke (vom täglichen Snapshot erkannt). Basis für Badges
    (1/5/10/100× Rekord je Fenster/Spot/global). Nur Verbesserungen — kein Eintrag, wenn die Marke durch
    Alterung (rollierendes Fenster) sinkt."""

    __tablename__ = "record_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"))
    metric: Mapped[str] = mapped_column(String(12))      # distance|duration|speed|glide|runs
    scope: Mapped[str] = mapped_column(String(32))       # "global" | "spot:<spot_id>"
    window: Mapped[str] = mapped_column(String(8))       # 10d|30d|365d|all
    value: Mapped[float] = mapped_column(Float)
    prev_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    prev_session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"))
    prev_value: Mapped[float | None] = mapped_column(Float)
    pushed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class SessionBewertung(Base):
    """„Rate this analysis" — der Besitzer bewertet die Auswertung SEINER Session (Jan, 22.10.2026).

    Nur fuer den Besitzer und den Admin sichtbar (nie oeffentlich, nie in Listen). Eine Bewertung je
    Session, aenderbar. `antworten_json` = die angetippten Antworten (s. api/bewertung.py), `schnappschuss_json`
    = was wir beim Bewerten angezeigt haben (Laeufe, Pumps, Auswertungs-Version, Uhr) — damit eine spaetere
    Neuauswertung gegen die Antwort des Fahrers gestellt werden kann (echte Laufzahl = Vergleichsdaten).
    """

    __tablename__ = "session_bewertungen"
    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_session_bewertung_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    antworten_json: Mapped[str] = mapped_column(Text, default="{}")
    kommentar: Mapped[str | None] = mapped_column(Text)
    schnappschuss_json: Mapped[str | None] = mapped_column(Text)
    # Bearbeitung durch uns (Jan, 22.10.2026): offen | rueckfrage (zurueck an den Fahrer mit Bitte um
    # Kontrolle und Neubewertung) | erledigt (gefixt oder geklaert, im Admin-Tab ausgeblendet).
    # Bewertet der Fahrer neu, springt der Status auf offen. `status_notiz` = was wir getan haben.
    status: Mapped[str] = mapped_column(String(12), default="offen", server_default="offen")
    status_notiz: Mapped[str | None] = mapped_column(Text)
    status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bei „rueckfrage": unsere Nachricht an den Fahrer — geht als 1:1 raus und steht an seiner Bewertung,
    # bis er neu bewertet. `status_notiz` bleibt intern.
    antwort_fahrer: Mapped[str | None] = mapped_column(Text)
    antwort_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class SessionFlag(Base):
    """„Sieht nicht nach Pumpfoil aus" — EINE Meldung eines Nutzers zu EINER Session.

    Bewusst eine eigene Tabelle statt eines Zählers: wir müssen unabhängige Melder zählen können
    (die Wirkung tritt erst beim zweiten ein, sonst wäre eine einzelne anonyme Meldung eine Waffe
    gegen den Führenden) und der Admin muss sehen, WER gemeldet hat. Für den Besitzer bleiben die
    Melder unsichtbar — sonst entstehen Privatfehden aus einer Klassifikationsfrage.
    Design: docs/sport-classification.md.
    """

    __tablename__ = "session_flags"
    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_session_flag_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PerfSperre(Base):
    """Fahrer, die ein Admin fuer eine Saison aus dem Performance-Board genommen hat (app/perf_sperre.py, 24.12.2026).
    Aufheben = Zeile loeschen. Der Fahrer sieht `grund` und kann `admin_id` anschreiben."""

    __tablename__ = "perf_sperren"
    __table_args__ = (UniqueConstraint("user_id", "jahr", name="uq_perf_sperre_user_jahr"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    jahr: Mapped[int] = mapped_column(Integer)
    grund: Mapped[str | None] = mapped_column(Text)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SystemSample(Base):
    """Eine Messung der Systemgesundheit (CPU, Speicher, Platten, Last).

    Warum ueberhaupt gespeichert: „laeuft langsam voll" sieht man an einer Momentaufnahme NICHT.
    Geschrieben wird hoechstens eine Zeile pro Minute, und nur wenn ein Admin den Bildschirm
    anschaut (kein Scheduler, s. `api/health.py`) — es ist also eine Spur der Beobachtung, keine
    vollstaendige Zeitreihe. Zeilen aelter als 14 Tage werden beim Schreiben mit entfernt.

    Alle Felder sind optional: faellt eine Quelle aus (z. B. `/proc/stat` nicht lesbar), fehlt
    genau dieser Wert und der Rest bleibt brauchbar.
    """

    __tablename__ = "system_samples"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    cpu_prozent: Mapped[float | None] = mapped_column(Float)
    speicher_prozent: Mapped[float | None] = mapped_column(Float)
    swap_prozent: Mapped[float | None] = mapped_column(Float)
    last1: Mapped[float | None] = mapped_column(Float)
    platte_root_prozent: Mapped[float | None] = mapped_column(Float)
    platte_tmp_prozent: Mapped[float | None] = mapped_column(Float)


class HealthAlert(Base):
    """Buchfuehrung ueber gemeldete System-Warnungen — damit Push nicht zur Plage wird.

    Eine Zeile je PROBLEM (`schluessel`, z. B. `platte:/tmp`), nicht je Wortlaut: „91 % voll" und
    „93 % voll" sind dasselbe Problem. Gemeldet wird beim ersten Auftreten, danach fruehestens
    nach `WIEDERHOLUNG_H` erneut, und einmal beim Verschwinden („wieder im Rahmen"). Verschwindet
    das Problem, verschwindet die Zeile.
    """

    __tablename__ = "health_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    schluessel: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    stufe: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(String(300))
    seit: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    letzte_meldung: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))



class ClientSeen(Base):
    """Wer hat an welchem TAG ueber welchen Client hereingeschaut — eine Zeile je (Nutzer, Client,
    Tag), nie mehr.

    Bewusst KEIN Zugriffs-Protokoll: hier steht nicht, WANN oder WIE OFT jemand da war, nur dass
    dieser Nutzer an diesem Tag diesen Client benutzt hat. Damit laesst sich genau eine Frage
    beantworten — „Nutzer pro Tag je Client" in der Admin-Uebersicht, dieselbe Kennzahl wie bei
    „Aktivitaet je Plattform" —, und keine, die einen einzelnen Menschen durch seinen Tag verfolgt.
    Das ist der Weg, den [[no-analytics-ever]] fuer echten Bedarf offenlaesst: serverseitige,
    anonyme Aggregate aus eigenen Daten, keine Drittdienste, kein Tracking-Speicher im Browser.

    `client` ist die Kennung aus dem Header `X-Pumpfoil-Client`, auf die FAMILIE reduziert:
    "web" (PWA), "android", "ios". Die Version daran wird verworfen — sie gehoert nicht zur Frage.
    Ein Client ohne Kennung (aeltere App-Fassungen, fremde Aufrufe) zaehlt als "unbekannt".
    """

    __tablename__ = "client_seen"
    __table_args__ = (UniqueConstraint("user_id", "client", "tag", name="uq_client_seen"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client: Mapped[str] = mapped_column(String(16), index=True)
    tag: Mapped[date] = mapped_column(Date, index=True)


class PageHit(Base):
    """Seitenaufrufe der oeffentlichen Website — eine Zeile je Tag und Art, sonst nichts.

    Bewusst NICHT aus dem Zugriffs-Log abgeleitet: dort sind 87 % der Aufrufe von `GET /` unsere
    EIGENEN Pruefungen (localhost + die Sonde der Proxy-VM, gemessen 12.09.2026 ueber zwei Tage:
    2310 von 2641), und der Rest verteilt sich auf 212 Adressen mit je ein bis zwei Aufrufen —
    also Crawler. Dazu kommt, dass der Service Worker die Huelle aus dem Cache liefert, ein
    wiederkehrender Besucher den Server also gar nicht erst fragt. Eine Log-Zahl haette beides
    falsch: zu hoch durch uns selbst, zu niedrig bei echten Leuten.

    Deshalb zaehlt die LAUFENDE Seite selbst: einmal je Seitenaufruf meldet sich das JS. Ein
    Crawler, der nur HTML einliest, taucht dadurch gar nicht erst auf; wer sich per User-Agent
    als Bot zu erkennen gibt, wird getrennt gezaehlt (`art="bot"`) — so ist die Stoergroesse
    sichtbar, statt in der Zahl zu stecken.

    Gespeichert wird EIN ZAEHLER je Tag. Keine Adresse, keine Kennung, kein Verlauf je Besucher —
    aus derselben Ueberlegung wie bei [[ClientSeen]]: die Frage ist „kommt jemand", nicht „wer".
    """

    __tablename__ = "page_hits"
    __table_args__ = (UniqueConstraint("tag", "art", name="uq_page_hit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[date] = mapped_column(Date, index=True)
    art: Mapped[str] = mapped_column(String(16))   # "web" = laufende Seite, "bot" = deklarierter Crawler
    zahl: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


# --- MCP: eigener OAuth-2.1-Autorisierungsserver -----------------------------------------------
#
# Damit ein KI-Agent die EIGENEN Aufnahmen eines Nutzers auswerten kann, ohne dass der Nutzer uns
# ein Passwort oder einen Dauer-Schluessel in eine Konfigdatei schreibt. Der Weg ist derselbe, den
# COROS im September aufgemacht hat und den wir in `api/coros_mcp.py` bereits als CLIENT bedienen
# — nur stehen wir hier auf der anderen Seite. Alles Weitere dort im Kopfkommentar.
#
# Drei Tabellen, weil OAuth drei Lebensdauern kennt:
#   OAuthClient — der registrierte Client (Dynamic Client Registration, RFC 7591). Bleibt.
#   OAuthGrant  — ein Autorisierungscode. Lebt Minuten und wird genau EINMAL eingeloest.
#   OAuthToken  — ein Refresh-Token. Lebt Wochen, wird bei jeder Nutzung getauscht.
#
# Access-Tokens stehen NICHT in der DB: sie sind kurzlebige JWTs (s. `api/mcp_oauth.py`). Der
# Widerruf haengt deshalb am Refresh-Token plus der kurzen Laufzeit — wer widerruft, ist
# spaetestens nach der Laufzeit eines Access-Tokens draussen. Das ist der uebliche Handel;
# die Alternative waere ein DB-Treffer bei JEDEM MCP-Aufruf.


class OAuthClient(Base):
    """Ein per Dynamic Client Registration angemeldeter MCP-Client (Claude, Cursor, …).

    **Oeffentlicher Client, kein Secret.** Genau wie COROS es uns gegenueber macht
    (`token_endpoint_auth_method: none`): ein Programm auf dem Rechner des Nutzers kann kein
    Geheimnis bewahren. Die Sicherheit haengt deshalb an PKCE und an der exakten Rueckkehr-Adresse,
    nicht an einem Secret.

    **`/register` ist unangemeldet erreichbar** — das ist so vorgesehen, sonst koennte sich kein
    neuer Client anmelden. Es ist damit aber ein Schreib-Endpunkt ohne Login: er gehoert hinter die
    Rate-Begrenzung, und ein Client, den nie jemand benutzt hat, wird wieder aufgeraeumt
    (`last_used_at`). Registriert sein heisst NICHT, Zugriff auf Daten zu haben — den gibt allein
    der Nutzer im Zustimmungsschritt.
    """

    __tablename__ = "oauth_clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_name: Mapped[str | None] = mapped_column(String(120))
    # JSON-Liste. EXAKTER Abgleich beim Authorize — kein Praefix, keine Platzhalter.
    redirect_uris: Mapped[str] = mapped_column(Text)
    client_uri: Mapped[str | None] = mapped_column(String(255))
    software_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthGrant(Base):
    """Ein ausgegebener Autorisierungscode. Kurzlebig, einmalig einloesbar.

    Der Code steht nur als Hash hier: wer die DB liest, kann damit nichts einloesen. `used_at`
    statt Loeschen, weil ein ZWEITER Einloeseversuch ein Angriffssignal ist — dann werden nach
    RFC 6749 §10.5 auch die daraus entstandenen Tokens ungueltig.
    """

    __tablename__ = "oauth_grants"

    id: Mapped[int] = mapped_column(primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    redirect_uri: Mapped[str] = mapped_column(String(255))
    # PKCE ist Pflicht, und zwar S256 — `plain` lehnen wir ab.
    code_challenge: Mapped[str] = mapped_column(String(128))
    scope: Mapped[str] = mapped_column(String(255))
    # RFC 8707: fuer WELCHE Ressource das Token gilt. Wird ins Token geschrieben und beim
    # Zugriff geprueft, damit ein Token fuer uns nirgendwo anders passt (und umgekehrt).
    resource: Mapped[str | None] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthToken(Base):
    """Ein Refresh-Token. Wird bei jeder Nutzung gegen ein neues getauscht (Rotation).

    Rotation ist bei oeffentlichen Clients vorgeschrieben und hat einen zweiten Zweck: taucht ein
    SCHON GETAUSCHTES Token wieder auf, hat es jemand kopiert — dann fliegt die ganze Kette raus.
    Dafuer steht `ersetzt_durch` hier.

    Diese Zeilen sind zugleich die Liste, die der Nutzer im Profil sieht: welcher Agent hat
    gerade Zugriff, seit wann, zuletzt benutzt wann — und der Knopf, der ihn wieder zumacht.
    Dieselbe Idee wie bei den Teilen-Links (25.09.2026).
    """

    __tablename__ = "oauth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scope: Mapped[str] = mapped_column(String(255))
    resource: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ersetzt_durch: Mapped[str | None] = mapped_column(String(64))


class McpCallStat(Base):
    """Nutzung des MCP-Servers, fuer die Admin-Ansicht (Jan, 25.09.2026).

    EIN Zaehler je Tag, Nutzer und Werkzeug — nicht je Aufruf. Damit lassen sich beide Fragen
    beantworten, die Jan gestellt hat: wie viele NUTZER den MCP ueberhaupt benutzen (verschiedene
    `user_id` im Fenster) und wie viele EINZELAUFRUFE es insgesamt waren (Summe ueber `zahl`),
    je Tag, Woche, Monat. Das Werkzeug steht mit dabei, weil sich daran ablesen laesst, welche
    Aufrufe wirklich gebraucht werden und welche nur gut gemeint waren.

    **Warum hier eine `user_id` steht und bei [[PageHit]] nicht:** dort lautet die Frage „kommt
    jemand", hier lautet sie „wie viele Leute" — und die laesst sich aus Tagessummen nicht
    zurueckrechnen. Gespeichert wird trotzdem nur die Zahl: kein Zeitpunkt je Aufruf, keine
    Parameter, keine Antwort, keine Session-IDs. Das ist keine Verhaltensmessung
    ([[no-analytics-ever]] gilt), sondern der Betriebszaehler einer Schnittstelle — dieselbe Art
    Zahl, die der Admin-Bereich fuer Anmeldungen und Aufnahmen ohnehin zeigt.

    Die Rate-Begrenzung (200 Aufrufe je Stunde und Nutzer) laeuft NICHT hierueber, sondern wie
    gehabt ueber `RateEvent` — die Zeilen dort verfallen mit dem Fenster, diese hier bleiben.
    """

    __tablename__ = "mcp_call_stats"
    __table_args__ = (UniqueConstraint("tag", "user_id", "werkzeug", name="uq_mcp_call_stat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[date] = mapped_column(Date, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    werkzeug: Mapped[str] = mapped_column(String(48))
    zahl: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class BoardAttitudeCache(Base):
    """Zwischengespeicherte Lage-Rechnung je Aufnahme (Jan, 25.09.2026: „sollten wir das nicht
    besser cachen dann?").

    **Warum ueberhaupt.** `lage.kennzahlen_je_lauf` liest die vollen Beschleunigungs- und
    Kreiseldaten und rechnet JE LAUF einen komplementaeren Filter. Gemessen an echten Aufnahmen:
    80 bis 420 ms bei 20 Minuten, und es waechst mit der Zahl der Laeufe (rund 150-200 ms je
    Lauf). Eine Zwei-Stunden-Session mit 40 Laeufen laege bei sechs bis acht Sekunden — je Abruf,
    jedes Mal dasselbe Ergebnis.

    **Warum in der DB und nicht im Prozess.** Es laufen vier uvicorn-Arbeiter; ein Merker im
    Speicher wuerde bis zu viermal dieselbe Rechnung machen und bei jedem Neustart verfallen.

    **Wann er verfaellt.** `schluessel` ist ein Fingerabdruck aller Eingaben, aus denen die
    Rechnung entsteht: Algorithmus-Fassung, Trim-Versatz, vorgegebene Montage-Drehung und die
    Lauf-Segmente. Aendert sich eines davon — Reanalyse, anderer Trim, andere Laeufe —, passt der
    Schluessel nicht mehr und es wird neu gerechnet. Es gibt also nichts zu „leeren": ein
    veralteter Eintrag kann gar nicht gelesen werden.
    """

    __tablename__ = "board_attitude_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), unique=True, index=True)
    schluessel: Mapped[str] = mapped_column(String(64))
    daten: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# --- „Ort verbergen" --------------------------------------------------------------------------
#
# Drei Zustaende je Aufnahme, nicht ja/nein: NULL = „folgt dem Profil", "show" = zeigen,
# "hide" = verbergen. Ein blosser Haken, der beim Anlegen den Profilwert KOPIERT, wuerde eine
# spaetere Aenderung im Profil fuer alte Aufnahmen nicht mehr erreichen — und genau das ist der
# Fall, der zaehlt: wer den Schalter aus Sorge umlegt, meint alles, was schon oben ist.
# Damit gehen beide Richtungen: Profil oeffentlich + einzelne verbergen, oder Profil verborgen +
# einzelne freigeben.
ORT_SICHTBARKEIT = ("show", "hide")


class GemerkteRoute(Base):
    """Eine gemerkte Route an einem Spot (Jan, 16.10.2026): aus der Routenplanung der Spot-Seite,
    oeffentlich fuer alle sichtbar — gezeigt wird nur, WANN sie gemerkt wurde, nie von wem.

    Gespeichert sind die KOORDINATEN der Punkte, nicht die Nummern der Startpunkte: die werden
    taeglich neu gebuendelt und koennen sich verschieben. `einstellungen` = das Formular, mit dem
    die Route entstand (Zuverlaessigkeit, Start, Richtung, Abstaende, Punktzahl, Kreuzungen,
    Rundkurs) — beim Aufrufen stellt es sich wieder so ein. `schluessel` = die Punktfolge gerundet
    und richtungsunabhaengig, damit dieselbe Route nur EINMAL in der Liste steht.

    `user_id` nur fuer das Loeschen der eigenen und die Kontoloeschung (die generische Runde in
    loeschung.py raeumt die Zeilen mit ab). Mit dem Spot verschwindet sie (ondelete CASCADE).
    """

    __tablename__ = "gemerkte_routen"

    id: Mapped[int] = mapped_column(primary_key=True)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    schluessel: Mapped[str] = mapped_column(String(1000), index=True)
    punkte_json: Mapped[str] = mapped_column(Text)
    einstellungen_json: Mapped[str] = mapped_column(Text, default="{}")
    meter: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# --- Tanz-App (watch-dance/, nur sport == "dance", Regel „nur Pumpfoil -> Tanz") ---------------------------
# Bis 22.10.2026 lag das als data/<uuid>/tanz.json. An dem Abend lasen vier gleichzeitige Web-Korrekturen
# an #18834 eine halb geschriebene Datei als leer und schrieben sie ohne Uhr-Original, Rhythmus-Werte und
# GPS-Fixe zurueck. Jan: „da kommen viele daten, mit json zu hantieren macht keinen sinn". Jetzt Tabellen,
# Schreiben in einer Transaktion unter Zeilensperre (app/tanz.py). Alles zeigt direkt auf sessions.id,
# damit loeschung.session_verweise_weg es von selbst mit abraeumt.


class TanzSession(Base):
    """Kopf je Tanz-Session: woher die aktuelle Tabelle stammt (uhr|web|nachanalyse) und wann.
    Die Zeile ist auch der Sperr-Anker fuer Lesen-Aendern-Schreiben (SELECT … FOR UPDATE)."""

    __tablename__ = "tanz_sessions"

    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), primary_key=True)
    quelle: Mapped[str] = mapped_column(String(20))
    stand: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    notiz: Mapped[str | None] = mapped_column(Text)


class TanzAbschnitt(Base):
    """Eine Zeile der Tabelle „Taenze". `uhr` = True: das Original der Uhr (bleibt fuer den Vergleich,
    wird nie geaendert); False: die aktuelle Tabelle mit Jans Korrekturen. `pos` = Reihenfolge (die
    Web-Korrektur adressiert Zeilen per Index). Zeiten in Session-ms wie die Accel-Achse."""

    __tablename__ = "tanz_abschnitte"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    uhr: Mapped[bool] = mapped_column(Boolean, default=False)
    pos: Mapped[int] = mapped_column(Integer)
    start_ms: Mapped[int] = mapped_column(BigInteger)
    ende_ms: Mapped[int | None] = mapped_column(BigInteger)
    vorschlag: Mapped[str | None] = mapped_column(String(20))
    gewaehlt: Mapped[str | None] = mapped_column(String(20))
    quelle: Mapped[str] = mapped_column(String(30))
    tempo: Mapped[int | None] = mapped_column(Integer)
    dreh: Mapped[int | None] = mapped_column(Integer)


class TanzFenster(Base):
    """Rhythmus-Werte der UHR je 10-s-Fenster (Tanz.mc), zum Abgleich mit der Server-Rechnung."""

    __tablename__ = "tanz_fenster"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    t_ms: Mapped[int] = mapped_column(BigInteger)
    tempo: Mapped[int] = mapped_column(Integer)
    klar: Mapped[float] = mapped_column(Float)
    quer: Mapped[float] = mapped_column(Float)
    umdr: Mapped[float | None] = mapped_column(Float)


class TanzOrt(Base):
    """GPS-Einzel-Fix der Tanz-App (alle 30 min). Nur fuer den Besitzer, nie Karte/Spot."""

    __tablename__ = "tanz_orte"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    t_ms: Mapped[int] = mapped_column(BigInteger)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    genauigkeit: Mapped[int | None] = mapped_column(Integer)


class SpotTrennung(Base):
    """Zwei Spots, die NIE automatisch zusammengelegt werden duerfen (Jan, 23.10.2026).

    Anlass Fahrer A: zwei Anlegestellen 350 m auseinander, durch eine Landzunge getrennt. Die Track-Puffer (Fall 2026-10-23-w)
    (je 500 m, spots.SAME_SPOT_GAP_M) ueberlappen, also landeten Sessions vom zweiten Steg im ersten Spot.
    Von Hand getrennt (scripts/spot-trennen.py); `spots._auto_mergeable` und `dubletten_zusammenfuehren`
    fragen diese Tabelle, und `assign_one` ordnet eine Session dann dem Spot mit dem naeheren Steg zu.
    Bewusst ohne Fremdschluessel: Spot-Zeilen werden beim Aufraeumen geloescht/gemerged.
    """

    __tablename__ = "spot_trennungen"
    __table_args__ = (UniqueConstraint("spot_a", "spot_b", name="uq_spot_trennung"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    spot_a: Mapped[int] = mapped_column(Integer, index=True)   # immer die kleinere id
    spot_b: Mapped[int] = mapped_column(Integer, index=True)
    notiz: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FeedbackBeitrag(Base):
    """Ein Beitrag eines Nutzers, der uns geholfen hat — egal aus welcher Quelle (Jan, 23.10.2026).

    Grundlage fuer den Supporter-Badge („Welle + Herz", brand/badges/supporter.svg): wer in den letzten
    4 Wochen etwas beigetragen hat, bekommt ihn am Profilbild; die Zahl der Beitragstage bestimmt die Stufe.
    Quellen u. a.: Feedback-Formular, 1:1 an Jan, Foil-/Stab-Hinweise (Katalog), Spot-Namen, Meldungen
    „kein Pumpfoil", Spot-Infos, Handy-am-Brett-Sessions, Bewertungen, Tests, Mails (von Hand).
    `quelle` + `ref` sind eindeutig, damit das Nachtragen (scripts/feedback-beitraege.py) wiederholbar ist.
    """

    __tablename__ = "feedback_beitraege"
    __table_args__ = (UniqueConstraint("quelle", "ref", name="uq_feedback_beitrag"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    quelle: Mapped[str] = mapped_column(String(24), index=True)
    ref: Mapped[str] = mapped_column(String(80))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    notiz: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------- Teams (31.10.2026) ----
# Plan und Jans Entscheidungen: docs/TEAMS.md. Regeln: app/teams.py.

class Team(Base):
    """Ein Team mit eigenen Bestenlisten. Intern darf es sofort alles; nach AUSSEN (Community-
    Abschnitt, oeffentliche Bestenliste, Adresse) erscheint nur die von einem Admin freigegebene
    Fassung `frei_*` — eine spaetere Aenderung gilt intern sofort, aussen erst nach neuer Freigabe."""

    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    slug: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    beschreibung: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(String(300))
    # Teambild ueber dem Kopf (01.11.2026): hoechstens 1600 px breit, nie zugeschnitten. `banner_fokus` = "x,y" in
    # Prozent — die Stelle, die bei jeder Bildschirmbreite sichtbar bleibt; gilt innen wie aussen ohne Freigabe,
    # weil sie nur den Ausschnitt eines (freigegebenen) Bildes waehlt.
    banner_url: Mapped[str | None] = mapped_column(String(300))
    banner_fokus: Mapped[str | None] = mapped_column(String(12))
    # Herkunft (03.11.2026): ISO-Land ("PL") oder Kontinent/Erde ("k:eu", "k:earth", s. teams.KONTINENTE). Wie
    # `banner_fokus` ohne Freigabe — sie waehlt nur aus einer festen Liste, nichts Freies.
    land: Mapped[str | None] = mapped_column(String(10))
    farbe: Mapped[str | None] = mapped_column(String(20))
    anmeldungen_zulassen: Mapped[bool] = mapped_column(Boolean, default=True)
    automatisch_akzeptieren: Mapped[bool] = mapped_column(Boolean, default=False)
    # Bestenlisten auch ohne Anmeldung sichtbar (nur mit freigegebener Fassung wirksam).
    oeffentlich: Mapped[bool] = mapped_column(Boolean, default=False)
    mitglieder_sichtbar: Mapped[str] = mapped_column(String(12), default="mitglieder")   # mitglieder|angemeldete
    # keine (nie beantragt) | wartet | frei | abgelehnt
    freigabe: Mapped[str] = mapped_column(String(10), default="keine")
    freigabe_notiz: Mapped[str | None] = mapped_column(Text)
    frei_name: Mapped[str | None] = mapped_column(String(60))
    frei_slug: Mapped[str | None] = mapped_column(String(40))
    frei_beschreibung: Mapped[str | None] = mapped_column(Text)
    frei_logo_url: Mapped[str | None] = mapped_column(String(300))
    frei_banner_url: Mapped[str | None] = mapped_column(String(300))
    frei_farbe: Mapped[str | None] = mapped_column(String(20))
    frei_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    angelegt_von: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    angelegt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Weich geloescht (Jan, 01.11.2026, wie bei Events): ueberall weg — Adresse, Listen, Chat, Abzeichen,
    # Mitgliedschaften zaehlen nicht mehr —, aber alles bleibt in der DB fuer einen spaeteren Papierkorb.
    # Name und Adresse bleiben belegt (die Adresse ohnehin, s. TeamSlugAlt); der Name wird wieder frei.
    geloescht_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geloescht_von: Mapped[int | None] = mapped_column(Integer)


class TeamMitglied(Base):
    __tablename__ = "team_mitglieder"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_mitglied"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    rolle: Mapped[str] = mapped_column(String(10), default="mitglied")     # leiter|moderator|mitglied
    status: Mapped[str] = mapped_column(String(10), default="aktiv")       # aktiv|angefragt
    seit: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Zustimmung zur moeglichen Oeffentlichkeit der Bestenlisten (Jan, 31.10.2026: bei JEDEM Beitritt).
    zustimmung_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Primaeres Team (Jan, 10.11.2026): wer in mehreren Teams ist, zaehlt in globalen Events nur fuer EIN Team — das
    # primaere, je Event ueberschreibbar (TeamEventTeamWahl). Hoechstens eines je Nutzer (teams.primaer_setzen).
    # Ohne Wahl gilt das groesste Team (teams.team_zuordnung).
    primaer: Mapped[bool] = mapped_column(Boolean, default=False)


class TeamEventTeamWahl(Base):
    """Fuer welches Team jemand in EINEM globalen Event antritt (Jan, 10.11.2026: „je event auch anders einstellen …
    auf der event-seite"). Gilt vor dem primaeren Team; aenderbar bis zum Ende des Events."""

    __tablename__ = "team_event_teamwahl"
    __table_args__ = (UniqueConstraint("event_id", "user_id", name="uq_event_teamwahl"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("team_events.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TeamEinladung(Base):
    """Je Team genau ein join- und ein apply-Link. Der Token muss in den Einstellungen wieder
    anzeigbar sein -> verschluesselt; gesucht wird ueber `token_hash`."""

    __tablename__ = "team_einladungen"
    __table_args__ = (UniqueConstraint("team_id", "art", name="uq_team_einladung_art"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    art: Mapped[str] = mapped_column(String(6))                 # join|apply
    token: Mapped[str] = mapped_column(Verschluesselt)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    erzeugt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    genutzt: Mapped[int] = mapped_column(Integer, default=0)


class TeamSpot(Base):
    __tablename__ = "team_spots"
    __table_args__ = (UniqueConstraint("team_id", "spot_id", name="uq_team_spot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id"))


class TeamTafel(Base):
    """Eine Bestenliste des Teams: Kennzahl + Filter."""

    __tablename__ = "team_tafeln"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    kennzahl: Mapped[str] = mapped_column(String(30))
    sportart: Mapped[str] = mapped_column(String(30), default="pumpfoil")
    accel_only: Mapped[bool] = mapped_column(Boolean, default=False)   # Standard: auch GPS-only (Jan, 31.10.2026)
    nur_brett: Mapped[bool] = mapped_column(Boolean, default=False)
    foil_band: Mapped[str] = mapped_column(String(30), default="all")
    nur_teamspots: Mapped[bool] = mapped_column(Boolean, default=False)
    reihenfolge: Mapped[int] = mapped_column(Integer, default=0)


class TeamSlugAlt(Base):
    """Fruehere Adressen: leiten weiter und werden nie neu vergeben (auch nach dem Loeschen des Teams,
    dann mit team_id NULL)."""

    __tablename__ = "team_slugs_alt"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)


class TeamRekord(Base):
    """Aktueller Rekordstand je Team und Bestenlisten-Art (Schluessel aus Kennzahl + Filtern, NICHT die
    Tafel-ID: eine Tafel wird beim Speichern neu angelegt, der Rekord soll das ueberstehen)."""

    __tablename__ = "team_rekorde"
    __table_args__ = (UniqueConstraint("team_id", "schluessel", name="uq_team_rekord"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    schluessel: Mapped[str] = mapped_column(String(120))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"), nullable=True)
    wert: Mapped[float] = mapped_column(Float)
    stand: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TeamLogbuch(Base):
    """Team-Logbuch (Jan, 31.10.2026): wer wann welchen Teamrekord gebrochen hat. Eintraege entstehen im
    naechtlichen Snapshot (record_snapshot.py), erster Eintrag je Art = Stand beim ersten Lauf."""

    __tablename__ = "team_logbuch"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    kennzahl: Mapped[str] = mapped_column(String(30))
    sportart: Mapped[str] = mapped_column(String(30))
    schluessel: Mapped[str] = mapped_column(String(120))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"), nullable=True)
    wert: Mapped[float] = mapped_column(Float)
    vorher_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    vorher_wert: Mapped[float | None] = mapped_column(Float)
    gefahren_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erfasst_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TeamEventTeam(Base):
    """Event unter mehreren Teams (16.11.2026, Jan): das ausrichtende Team laedt andere Teams ein; Leitung/Moderation des
    eingeladenen Teams nimmt an oder lehnt ab. Angenommen = dessen Mitglieder zaehlen, es gibt eine Team-Wertung wie bei
    globalen Events, und sichtbar ist das Event nur den beteiligten Teams. Referees bleiben beim ausrichtenden Team."""
    __tablename__ = "team_event_teams"
    __table_args__ = (UniqueConstraint("event_id", "team_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("team_events.id"), index=True)
    team_id: Mapped[int] = mapped_column(Integer, ForeignKey("teams.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="eingeladen")   # eingeladen | angenommen | abgelehnt
    eingeladen_von: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    eingeladen_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    beantwortet_von: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"))
    beantwortet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EventKorrektur(Base):
    """Referee Board (16.11.2026, Jan): einen Lauf aus der Wertung eines Events nehmen — in kontrollierten Schritten.

    Status: entwurf (nur Referees, keine Wirkung) -> offen (zur Pruefung, interne Diskussion) -> veroeffentlicht (mit
    ausdruecklicher Bestaetigung, ein Referee reicht; erst jetzt wirkt sie auf die Wertung, steht oeffentlich am Event und der Fahrer
    wird benachrichtigt) | abgelehnt; veroeffentlicht -> aufgehoben (bleibt im Protokoll). Der Lauf ist ueber seine
    Startzeit (Session-ms) verankert, nicht ueber den Index — eine Neuauswertung verschiebt Indizes. app/referee.py."""
    __tablename__ = "event_korrekturen"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("team_events.id"), index=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))        # Fahrer (Besitzer der Session)
    lauf_start_ms: Mapped[int] = mapped_column(Integer)                          # Laufstart in Session-ms
    grund: Mapped[str] = mapped_column(String(30))                                # Vorauswahl, s. referee.GRUENDE
    kommentar_oeffentlich: Mapped[str | None] = mapped_column(Text)
    notiz_intern: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="entwurf")
    erstellt_von: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    geaendert_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bestaetigt_von: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"))
    veroeffentlicht_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    abgeschlossen_von: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"))   # abgelehnt/aufgehoben von
    abgeschlossen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    wirkung_json: Mapped[str | None] = mapped_column(Text)    # Werte des Fahrers vorher/nachher je Bestenliste (beim Veroeffentlichen)
    bearbeitet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # oeffentl. Kommentar nach Veroeffentlichung geaendert
    # Von einem Teilnehmer zur Pruefung gemeldet (16.11.2026): erstellt_von ist dann der Melder, nicht ein Referee.
    von_teilnehmer: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class EventKorrekturKommentar(Base):
    """Interne Diskussion zu einer Korrektur (nur Referees)."""
    __tablename__ = "event_korrektur_kommentare"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    korrektur_id: Mapped[int] = mapped_column(Integer, ForeignKey("event_korrekturen.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class TeamEvent(Base):
    """Team-Event (Stufe 3, docs/TEAMS.md): Zeitfenster [start, ende) mit eigenen Bestenlisten, optional
    auf Spots begrenzt. Gewertet werden Sessions, die im Fenster GESTARTET sind. 24 h nach dem Ende wird
    das Ergebnis eingefroren (`ergebnis_json`), damit nachtraegliches Zuschneiden nichts mehr verschiebt."""

    __tablename__ = "team_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    titel: Mapped[str] = mapped_column(String(80))
    beschreibung: Mapped[str | None] = mapped_column(Text)
    start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ende: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    zeitzone: Mapped[str | None] = mapped_column(String(64))
    tafeln_json: Mapped[str] = mapped_column(Text)            # [{kennzahl, sportart, accel_only, nur_brett, foil_band}]
    spots_json: Mapped[str | None] = mapped_column(Text)      # [spot_id, ...] oder NULL = alle Spots
    vorlage: Mapped[str | None] = mapped_column(String(40))
    ergebnis_json: Mapped[str | None] = mapped_column(Text)
    eingefroren_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Geloescht wird nur weich (Jan, 01.11.2026: „nur soft-delete, ggf. spaeter dann papierkorb-funktion"):
    # ausgeblendet ueberall (Liste, Abzeichen, Einfrieren), aber noch da. Erst das Loeschen des Teams entfernt es.
    geloescht_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geloescht_von: Mapped[int | None] = mapped_column(Integer)
    angelegt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Eventbild wie das Teambild (01.11.2026): nie zugeschnitten, Fokus "x,y" in Prozent. Anders als das Teambild
    # ohne Freigabe, auch fuer Gaeste sichtbar (Jan nimmt das Risiko in Kauf, s. teams.event_out).
    banner_url: Mapped[str | None] = mapped_column(String(300))
    banner_fokus: Mapped[str | None] = mapped_column(String(12))
    # Keine von Hand hochgeladenen Dateien werten (teams.DATEI_PRAEFIXE); Uhr, App und Kontoverknuepfungen zaehlen.
    ohne_dateien: Mapped[bool] = mapped_column(Boolean, default=False)
    # Ohne eigenes Eventbild das Teambild zeigen (Jan, 01.11.2026) — beim Anlegen an, abschaltbar.
    teambild_zeigen: Mapped[bool] = mapped_column(Boolean, default=True)
    # Gesamtsummen ueber alle Teilnehmer (Jan, 01.11.2026), je Event einzeln anklickbar: Schluessel aus
    # teams.EVENT_SUMMEN, und beim Einfrieren das Ergebnis dazu (ergebnis_json bleibt die Liste der Bestenlisten).
    summen_json: Mapped[str | None] = mapped_column(Text)
    summen_ergebnis_json: Mapped[str | None] = mapped_column(Text)
    # Nur fuer Events ohne Bestenliste (01.11.2026): Sportart/Bewegungsdaten der Gesamtsummen.
    summen_sportart: Mapped[str | None] = mapped_column(String(40))
    summen_accel_only: Mapped[bool | None] = mapped_column(Boolean)
    # Teilnehmer, festgehalten bei der ersten Mitgliederaenderung nach dem Ende (Jan, 01.11.2026: Austritte nach dem
    # Event duerfen die Bestenlisten nicht mehr aendern) — gilt dann statt der aktuellen Mitgliederliste.
    teilnehmer_json: Mapped[str | None] = mapped_column(Text)
    # Globales Event (06.11.2026, teams.ist_global): jeder mit passenden Sessions zaehlt, dazu die Team-Rangliste aus den
    # besten `team_wertung_n` Mitgliedern (NULL = teams.WERTUNG_N_STANDARD, 0 = alle). Nur im offiziellen Team setzbar.
    global_event: Mapped[bool] = mapped_column(Boolean, default=False)
    team_wertung_n: Mapped[int | None] = mapped_column(Integer)
    # Endstand festhalten (Jan, 08.11.2026: „der snapshot muss alles snapshotten"): wer fuer welches Team angetreten
    # ist, samt Team-Auftritt (globale Events, teams.team_zuordnung — zum Ende, spaetestens beim Einfrieren) und die
    # Spots des Events mit Namen (beim Einfrieren).
    team_zuordnung_json: Mapped[str | None] = mapped_column(Text)
    spots_fest_json: Mapped[str | None] = mapped_column(Text)
    # Regel- und Auswertungsstand beim Festschreiben (16.11.2026, Jan: „nachvollziehen, auch noch 3 Jahre spaeter"):
    # Regel-Fassung, Wertungsregel, Erkennungs-/Sprint-Versionen der gewerteten Sessions, Server-Commit. teams.event_stand.
    stand_json: Mapped[str | None] = mapped_column(Text)
    # Als globales Event vorschlagen (Jan, 16.11.2026): Team schlaegt vor, Admin nimmt an (Event wird global, bleibt beim
    # Team = „promoted by") oder lehnt mit Begruendung ab. vorschlag_gesehen: Team hat die Entscheidung gesehen (Marker).
    vorschlag_status: Mapped[str | None] = mapped_column(String(14))    # vorgeschlagen | angenommen | abgelehnt
    vorschlag_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vorschlag_von: Mapped[int | None] = mapped_column(Integer)
    vorschlag_entschieden_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vorschlag_entschieden_von: Mapped[int | None] = mapped_column(Integer)
    vorschlag_notiz: Mapped[str | None] = mapped_column(Text)
    vorschlag_gesehen: Mapped[bool | None] = mapped_column(Boolean)
    # GPS-Kunst-Event (Vorlage „gpskunst", 18.11.2026, app/kunst.py): {"runden_tage": N, "abstimmen_tage": M}.
    kunst_json: Mapped[str | None] = mapped_column(Text)


class KunstBild(Base):
    """GPS-Kunst (Jan 10./18.11.2026, docs/TEAMS.md „GPS-Kunst"): ein eingereichtes Bild je Fahrer und Runde. Gespeichert
    wird nur die normierte Linie (0..1000, gedreht, OHNE Koordinaten) — die Galerie verraet keinen Spot. Die Session und
    das gewaehlte Stueck (von/bis in GPS-ms) bleiben fuer die Aufloesung und zum Nachrechnen."""
    __tablename__ = "kunst_bilder"
    __table_args__ = (UniqueConstraint("event_id", "runde", "user_id", name="uq_kunst_bild_runde"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("team_events.id"), index=True)
    runde: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sessions.id"))
    von_ms: Mapped[int] = mapped_column(BigInteger)
    bis_ms: Mapped[int] = mapped_column(BigInteger)
    drehung: Mapped[int] = mapped_column(Integer, default=0)          # Grad, im Uhrzeigersinn
    linie_json: Mapped[str] = mapped_column(Text)                     # [[x, y], ...] in 0..1000
    entfernt_grund: Mapped[str | None] = mapped_column(Text)          # Moderation: fuer den Fahrer sichtbar
    entfernt_von: Mapped[int | None] = mapped_column(Integer)
    angelegt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class KunstHerz(Base):
    """Eine Stimme („Herz") fuer ein Bild; hoechstens kunst.HERZEN_JE_RUNDE je Nutzer und Runde, nie fuers eigene."""
    __tablename__ = "kunst_herzen"
    __table_args__ = (UniqueConstraint("bild_id", "user_id", name="uq_kunst_herz"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bild_id: Mapped[int] = mapped_column(Integer, ForeignKey("kunst_bilder.id"), index=True)
    event_id: Mapped[int] = mapped_column(Integer, index=True)
    runde: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True)
    am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class KunstMeldung(Base):
    """Melde-Knopf an einem Bild (nur wirklich Verbotenes fliegt raus, Jan 10.11.2026); Verwalter sehen die Zahl."""
    __tablename__ = "kunst_meldungen"
    __table_args__ = (UniqueConstraint("bild_id", "user_id", name="uq_kunst_meldung"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bild_id: Mapped[int] = mapped_column(Integer, ForeignKey("kunst_bilder.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    grund: Mapped[str | None] = mapped_column(Text)
    am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def _ort_bei_training(mapper, connection, s) -> None:
    """Trockentraining (training.TRAINING, z. B. Seilspringen) findet meist zu Hause statt: beim Anlegen und beim Umstellen auf
    so eine Sportart ist der Ort verborgen, solange der Besitzer sich fuer die Session nicht festgelegt hat (Jans OK
    26.12.2026). Danach gilt, was er einstellt. Hier und nicht an den einzelnen Stellen, weil die Sportart auf vielen Wegen
    gesetzt wird (Uhr, Profil, Details, Admin, Trennen, Zusammenfuehren)."""
    from sqlalchemy import inspect

    from .training import TRAINING
    if s.sport_class in TRAINING and s.ort_sichtbarkeit is None:
        st = inspect(s)
        if not st.persistent or st.attrs.sport_class.history.has_changes():
            s.ort_sichtbarkeit = "hide"


event.listen(Session, "before_insert", _ort_bei_training)
event.listen(Session, "before_update", _ort_bei_training)
