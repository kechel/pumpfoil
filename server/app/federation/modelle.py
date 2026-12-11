"""Eigene Tabellen der Federation (fed_*). create_all legt sie beim Start an; vorhandene Tabellen bleiben unberuehrt.

Fremde Nutzer, die sich hier ueber ihre Heimat anmelden, bekommen eine normale Zeile in `users` (sonst gingen Chat,
Teams und Token nicht), ohne Passwort und mit Platzhalter-Mail. Die Verbindung zur Heimat steht in `fed_fremd_nutzer`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Float, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


def avv_sperre_aus() -> bool:
    """Testnetz-Schalter (AUFTRAG-5 E9): FED_AVV_SPERRE_AUS=1 hebt die AVV-Sperre fuer Stufe 3/4 auf."""
    import os
    return os.environ.get("FED_AVV_SPERRE_AUS") == "1"


def avv_ok(p) -> bool:
    """Stufe 3/4 an Partner p erlaubt: AVV eingetragen, eigener Betreiber (Stufe 5) oder Zwilling — Jan 14.11.2026, E9."""
    return bool(avv_sperre_aus() or getattr(p, "avv_am", None) or getattr(p, "eigener_betreiber", False)
                or getattr(p, "vertritt_id", None))


def wirksame_stufe(p) -> int:
    """Hoechste Stufe, die zwischen uns und Partner p wirklich gilt: was wir geben UND er annimmt (Lauf 4), ohne AVV
    hoechstens 2 (AUFTRAG-5 E9 — auch fuer Einstellungen von vor der Sperre)."""
    eigen = int(p.stufe_max or 1)
    n = eigen if p.stufe_gegen is None else min(eigen, int(p.stufe_gegen))
    return n if n < 3 or avv_ok(p) else 2


def nimmt_an(p, n: int) -> bool:
    """EMPFAENGER-Seite: nehmen wir von Partner p Daten der Stufe n an? Eigene stufe_max, ab Stufe 3 nur mit AVV (bzw.
    eigenem Betreiber/Zwilling, s. avv_ok). 01.12.2026 (Review A21): vorher pruefte nur der Sender den AVV — ein
    Empfaenger mit stufe_max 3/4 ohne AVV nahm Backups/Spiegel trotzdem an. FED_AVV_SPERRE_AUS gilt auch hier."""
    eigen = int(getattr(p, "stufe_max", None) or 1)
    return eigen >= n and (n < 3 or avv_ok(p))


def stufe_mindestens(n: int):
    """SQL-Bedingung fuer FedPartner: wirksame Stufe >= n (ab 3 nur mit AVV, eigenem Betreiber oder Zwilling)."""
    from sqlalchemy import or_
    bed = (FedPartner.stufe_max >= n) & or_(FedPartner.stufe_gegen.is_(None), FedPartner.stufe_gegen >= n)
    if n >= 3 and not avv_sperre_aus():
        bed = bed & or_(FedPartner.avv_am.isnot(None), FedPartner.eigener_betreiber.is_(True), FedPartner.vertritt_id.isnot(None))
    return bed


def gegen_setzen(db, p, n: int | None) -> None:
    """stufe_gegen setzen; aendert sich die WIRKSAME Stufe, die betroffenen Nutzer (Freigabe >= 2 fuer p) zur
    Neuberechnung vormerken — sonst schickt die inkrementelle Stufe-2-Ausgabe nach dem Wieder-Heben nichts neu
    (Lauf 5: Details kamen bei node4 nicht zurueck). Aufwand ~ betroffene Nutzer, kein Vollabgleich."""
    from datetime import datetime, timezone
    vorher = wirksame_stufe(p)
    p.stufe_gegen, p.stufe_gegen_at = n, datetime.now(timezone.utc)
    if wirksame_stufe(p) != vorher:
        from .geaendert import nutzer_markieren
        nutzer_markieren(db, [u for (u,) in db.query(FedFreigabe.user_id).filter(FedFreigabe.partner_id == p.id,
                                                                                  FedFreigabe.stufe >= 2)])


def gegen_lernen(db, p, r, stufe: int) -> None:
    """Partner lehnt Stufe `stufe` ab (403 „… nicht freigeschaltet“): sofort merken, nicht jeden Takt erneut versuchen."""
    if getattr(r, "status_code", None) == 403 and "nicht freigeschaltet" in (getattr(r, "text", "") or ""):
        gegen_setzen(db, p, stufe - 1)
        db.commit()


def _ab_standard(ctx):
    """Stichtag-Standard beim Anlegen: Beitritt = heute; Relay-Herkunft (nur_relay) keiner. Als Funktion, weil ein
    explizites None sonst vom Spalten-Standard ueberschrieben wuerde."""
    if ctx.get_current_parameters().get("nur_relay"):
        return None
    return datetime.now(timezone.utc).date()


class FedPartner(Base):
    """Eine Partner-Instanz. Fuer den Probelauf von Hand eingetragen (fed.py partner), spaeter aus der signierten
    Serverliste. `stufe_max` = hoechste Stufe, die WIR diesem Partner geben (1 = nur Grundaustausch)."""
    __tablename__ = "fed_partner"
    id: Mapped[int] = mapped_column(primary_key=True)
    instanz: Mapped[str] = mapped_column(String(253), unique=True, index=True)
    basis_url: Mapped[str] = mapped_column(String(255))          # oeffentlich: dahin schickt die Anmeldung den Browser
    # Fuer Anfragen Server zu Server, wenn die oeffentliche Adresse von innen nicht erreichbar ist (Probelauf: der
    # Proxy kann kein Hairpin, die Knoten sprechen sich ueber interne Adressen an). Leer -> basis_url.
    abruf_url: Mapped[str | None] = mapped_column(String(255))
    schluessel: Mapped[str] = mapped_column(String(64))          # Ed25519 oeffentlich, Base64
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    stufe_max: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    cursor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")   # bis hierher von IHM geholt
    letzter_abgleich_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    letzter_fehler: Mapped[str | None] = mapped_column(Text)
    live_anzahl: Mapped[int | None] = mapped_column(Integer)                 # „gerade am Pumpen" dort
    foiler_anzahl: Mapped[int | None] = mapped_column(Integer)               # eigene Konten dort (Banner), nur die Zahl
    # Lage der gerade gruenen Spots des Partners ([[lat, lon], …], nur ja/nein wie lokal; /fed/v1/live, 11.11.2026)
    live_gruen_json: Mapped[str | None] = mapped_column(Text)
    protokoll: Mapped[int | None] = mapped_column(Integer)       # aus /fed/v1/info; >= 2: versteht Fed-Nonce
    auswertung: Mapped[str | None] = mapped_column(String(32))   # Fingerabdruck der Auswertung aus /fed/v1/info (netzprofil)
    # HEIMAT-Seite: bis zu welchem Log-Eintrag (fed_aenderung.id) dieser Partner alles abgeholt hat — sein naechster
    # /changes?since=X bestaetigt alles <= X. Nachweis, dass eine Loeschung angekommen ist (11.11.2026).
    abgeholt_bis: Mapped[int | None] = mapped_column(BigInteger)
    geliefert_bis: Mapped[int | None] = mapped_column(BigInteger, nullable=True)   # R2-F16: hoechstes ausgeliefertes `bis`
    # Endgueltigkeit je Knoten (21.11.2026): bis wann der Partner alle seine Aenderungen im Log hat (aus seinem Feed,
    # gesetzt, wenn wir sein Log bis zum Ende gelesen haben). Performance-Tage und federationsweite Events warten darauf.
    stand_bis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Likes und Kommentare ueber Instanzen (sozial.py): Schalter je Partner, Vorgabe an (Jan 11.11.2026)
    interaktionen: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    # Gast-Anmeldung mit diesem Partner (20.11.2026): None = Vorgabe des Knotens, True/False = fuer diesen Partner fest
    gast_anmeldung: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Gleicher Betreiber (eigener Backup-/Redundanz-Server, Jan 10.11.2026): kein fremder Verantwortlicher, also kein
    # AVV und keine Einzelwahl noetig — die Heimat spiegelt ALLE eigenen Nutzer in Stufe 4 dorthin.
    eigener_betreiber: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Stufe 5 neu (zwilling.py, 12.11.2026): Zwilling eines Partners, von diesem signiert angekuendigt -> gleiche
    # Einstellungen und Freigaben wie das Original. Bzw. vom eigenen Zwilling gelernter Partner (Herkunft fuer den Admin).
    vertritt_id: Mapped[int | None] = mapped_column(Integer, index=True)
    ueber_zwilling: Mapped[str | None] = mapped_column(String(253))
    # AUFTRAG-1 S1 (Sweep 13.11.2026, Befund 8): ein angekuendigter Zwilling wartet auf die Bestaetigung eines Admins —
    # bis dahin aktiv=False, kein Abgleich, keine Freigaben. Gesetzt = Zeitpunkt der (letzten) Ankuendigung.
    zwilling_wartet_seit: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # AUFTRAG-5 E9: Auftragsverarbeitungsvertrag (Datum YYYY-MM-DD, Fassung/Bezeichnung, welcher Admin vermerkte)
    avv_am: Mapped[str | None] = mapped_column(String(10), nullable=True)
    avv_fassung: Mapped[str | None] = mapped_column(String(120), nullable=True)
    avv_von: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Relay-Stufe 2 (relay2.py): Herkunft, deren Fahrer (mit Zustimmung) nur WEITERGEREICHT bei uns ankommen — KEIN
    # Partner: wir sprechen sie nie direkt an (ausser ihren Schluessel ueber https holen) und nehmen von ihr nichts an.
    nur_relay: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Plattform-Kennung des Partners (plattform.py, 27.11.2026): {bezeichnung, url, logo, icon, stand}, Bilder lokal
    plattform_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    plattform_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Betreiber-Manifest des Partners (manifest.py, Review C1 02.12.2026): {hash, inhalt, sig}, mit seinem Schluessel geprueft
    manifest_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    manifest_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relay_cursor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")   # bis hier /fed/v1/relay geholt
    # Baustein 7: von der signierten Serverliste gesperrt (Zeitpunkt). Dann aktiv=False — getrennt von „vom Admin
    # deaktiviert"; eine Sperre hebt nur ein neuer Eintrag mit neuem Schluessel auf (Konzept, kein Zurueckdrehen).
    gesperrt_liste_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Gegenrichtung (Lauf 4, 12.11.2026): hoechste Stufe, die der PARTNER von uns annimmt (sein stufe_max fuer uns,
    # signiert aus /fed/v1/netz bzw. aus seiner 403). Wirksam ist min(stufe_max, stufe_gegen); None = unbekannt (alt).
    stufe_gegen: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stufe_gegen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Sein Schalter „Interaktionen" fuer uns (aus /fed/v1/netz, 03.12.2026); None = unbekannt (aeltere Fassung)
    interaktionen_gegen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Stichtag (stichtag.py, 30.11.2026): Sessions ab diesem Tag (Start auf dem Wasser) — unser Tag fuer ihn (Standard:
    # Beitritt = Tag des Anlegens; Relay-Herkunft: keiner), sein Tag fuer uns (signiert aus /fed/v1/netz), und was zuletzt
    # beim Empfang galt (fuer Aufraeumen bzw. Abgleich ab Anfang, wenn sich das wirksame spaetere Datum aendert).
    ausliefern_ab: Mapped[date | None] = mapped_column(Date, nullable=True, default=_ab_standard)
    ab_gegen: Mapped[date | None] = mapped_column(Date, nullable=True)
    ab_genutzt: Mapped[date | None] = mapped_column(Date, nullable=True)
    ab_genutzt_erlaubt: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Stufe 5 Hot Swap (hotswap.py, 01.12.2026): unsere Rolle gegenueber dem Partner (original | ersatz) und seine fuer
    # uns (signiert aus /fed/v1/netz). Wirksam nur mit eigener_betreiber und passenden Rollen.
    rolle5: Mapped[str | None] = mapped_column(String(12), nullable=True)
    rolle5_gegen: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # Netzbild (19.11.2026): letzte signierte Antwort des Partners auf /fed/v1/netz (seine Partner + die ihm bekannten
    # Kanten), alle 10 min mit der Gegenstufe geholt — daraus geben wir das weitere Netz an UNSERE Partner weiter.
    netz_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Absichtliche, signierte Absage des Partners an uns (entfernt/blockiert/sperrliste/kein_partner) — getrennt von
    # Netzwerkfehlern sichtbar; solange sie steht, fragen wir nur alle 30 min nach (Jan 13.11.2026).
    absage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    absage_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedAuswertungJeSession(Base):
    """Womit die Auswertung einer eigenen Session gerechnet wurde (Fingerabdruck, app/federation/netzprofil.py).
    Geschrieben beim Flush jeder AnalysisResult-Aenderung; der Netz-Eintrag traegt ihn als `auswertung` (27.11.2026)."""
    __tablename__ = "fed_auswertung_je_session"
    session_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerabdruck: Mapped[str] = mapped_column(String(32))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FedAenderung(Base):
    """Aenderungs-Log dessen, was wir weitergeben. `id` ist der Cursor im Feed. art: nutzer | session |
    loeschung_nutzer | loeschung_session. Loeschungen bleiben stehen (Tombstones), damit ein spaeter
    nachlaufender Partner nichts wieder einspielt."""
    __tablename__ = "fed_aenderung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    art: Mapped[str] = mapped_column(String(24))
    schluessel: Mapped[str] = mapped_column(String(80), index=True)   # session_uuid bzw. lokale Nutzer-ID
    stufe: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    daten_json: Mapped[str | None] = mapped_column(Text)
    # Stufe 2 gilt je Ziel: der Eintrag geht NUR an diesen Partner. NULL = an alle (Stufe 1).
    partner_id: Mapped[int | None] = mapped_column(Integer, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    # Stichtag (stichtag.py, 30.11.2026): Beginn der Session bei `session`/`details` (beim Schreiben gesetzt, s. unten) —
    # der Feed filtert danach je Verbindung. NULL = ohne Datum (aeltere Zeilen, andere Arten): nie gefiltert.
    tag: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FedAusgabe(Base):
    """Letzter weitergegebener Stand je Objekt (Hash der Daten). Der Vergleich damit erzeugt das Aenderungs-Log —
    so braucht der oeffentliche Code keine Haken bei Upload, Analyse, Loeschung oder Privatsphaere-Schaltern."""
    __tablename__ = "fed_ausgabe"
    __table_args__ = (UniqueConstraint("art", "schluessel", "stufe", name="uq_fed_ausgabe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    art: Mapped[str] = mapped_column(String(16))     # nutzer | session
    schluessel: Mapped[str] = mapped_column(String(80))
    stufe: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    # Besitzer (Sync-Architektur Schritt 1, 12.11.2026): damit ein inkrementeller Takt die Eintraege EINES Nutzers findet —
    # auch wenn seine Sessions/sein Konto inzwischen hart geloescht sind (dann -> Loeschmarken).
    nutzer_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)


class FedFremdNutzer(Base):
    """Ein Nutzer einer Partner-Instanz (Schatten-Eintrag). `user_id` ist gesetzt, sobald er sich hier ueber
    seine Heimat angemeldet hat (dann hat er eine Gast-Zeile in users)."""
    __tablename__ = "fed_fremd_nutzer"
    __table_args__ = (UniqueConstraint("partner_id", "remote_id", name="uq_fed_fremd_nutzer"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_id: Mapped[str] = mapped_column(String(40))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    display_name: Mapped[str | None] = mapped_column(String(80))
    land: Mapped[str | None] = mapped_column(String(8))
    avatar_url: Mapped[str | None] = mapped_column(String(400))
    global_aus: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")   # nicht an globalen Events
    supporter: Mapped[int | None] = mapped_column(Integer)      # Supporter-Stufe, wenn sichtbar (S1, 11.11.2026)
    anbieter: Mapped[str | None] = mapped_column(String(120), nullable=True)   # REST-Fahrer: „ueber <Anbieter>" (19.11.)
    aktualisiert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedFremdTeam(Base):
    """Oeffentliches, freigegebenes Team einer Partner-Instanz (Stufe 1, art `team`) mit seinen Mitgliedern (Partner-
    Nutzer-IDs, primaer, seit) — fuer die Team-Rangliste globaler Events beim Gastgeber (Jan 11.11.2026)."""
    __tablename__ = "fed_fremd_team"
    __table_args__ = (UniqueConstraint("partner_id", "remote_id", name="uq_fed_fremd_team"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_id: Mapped[str] = mapped_column(String(40))
    daten_json: Mapped[str] = mapped_column(Text)


class FedFremdName(Base):
    """Anzeigename JEDES Kontos einer Partner-Instanz (Stufe 1, nur der Name) — fuer netzweit eindeutige Namen
    (Jan 11.11.2026). Kein Profil, keine Sessions, nur Name + seit wann es das Konto gibt (wer aelter ist)."""
    __tablename__ = "fed_fremd_name"
    __table_args__ = (UniqueConstraint("partner_id", "remote_id", name="uq_fed_fremd_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    name_klein: Mapped[str] = mapped_column(String(80), index=True)
    seit: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FedFremdSpot(Base):
    """Spot einer Partner-Instanz (Stufe 1): Name, Mittelpunkt, Zahl der Sessions — wie ihn deren Spot-Karte allen
    Angemeldeten zeigt (ohne Sessions mit verborgenem Ort). Die Spot-Karte hier fuehrt nahe Spots zusammen."""
    __tablename__ = "fed_fremd_spot"
    __table_args__ = (UniqueConstraint("partner_id", "remote_id", name="uq_fed_fremd_spot"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    zusatz: Mapped[str | None] = mapped_column(String(120))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    sessions: Mapped[int] = mapped_column(Integer, default=0)


class FedFremdSpotNotiz(Base):
    """Spot-Beschreibung eines Partner-Fahrers (Stufe 1, art `spotnotiz`, Schluessel "<spot>:<nutzer>", seit
    11.11.2026). Lage des Spots steht mit drin — angezeigt wird sie an einem EIGENEN Spot naeher als DUBLETTE_M."""
    __tablename__ = "fed_fremd_spot_notiz"
    __table_args__ = (UniqueConstraint("partner_id", "schluessel", name="uq_fed_fremd_spot_notiz"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    schluessel: Mapped[str] = mapped_column(String(90))
    remote_user: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str | None] = mapped_column(String(80))
    avatar_url: Mapped[str | None] = mapped_column(String(400))
    text: Mapped[str] = mapped_column(Text)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    aktualisiert: Mapped[str | None] = mapped_column(String(40))
    likes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class FedNotizMein(Base):
    """Eigener Nutzer hat eine Spot-Beschreibung eines Partners geliked/gemeldet (art like|melden) — fuer die Anzeige
    hier; gezaehlt und moderiert wird bei der Heimat (sozial.notiz_*). Seit 11.11.2026."""
    __tablename__ = "fed_notiz_mein"
    __table_args__ = (UniqueConstraint("user_id", "notiz_id", "art", name="uq_fed_notiz_mein"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    notiz_id: Mapped[int] = mapped_column(ForeignKey("fed_fremd_spot_notiz.id", ondelete="CASCADE"), index=True)
    art: Mapped[str] = mapped_column(String(8))


class FedFreundAus(Base):
    """Zuletzt gesendeter/empfangener Freundschafts-Stand je Paar ("<partner_id>:<lokale id>:<remote id>") bzw.
    Live-Stand je Partner ("live:<partner_id>") — freunde_netz.py, seit 11.11.2026."""
    __tablename__ = "fed_freund_aus"
    schluessel: Mapped[str] = mapped_column(String(120), primary_key=True)
    stand: Mapped[str] = mapped_column(String(160))


class FedFreundLive(Base):
    """Zustimmung: dieser eigene Nutzer laesst diesen Fremd-Freund (Schatten-Konto) seinen Live-Spot sehen."""
    __tablename__ = "fed_freund_live"
    __table_args__ = (UniqueConstraint("user_id", "freund_id", name="uq_fed_freund_live"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    freund_id: Mapped[int] = mapped_column(Integer, index=True)


class FedFreundLiveEin(Base):
    """Ein Fahrer des Partners pumpt gerade — fuer diesen eigenen Freund (freund_id). Gilt LIVE_GUELTIG."""
    __tablename__ = "fed_freund_live_ein"
    __table_args__ = (UniqueConstraint("partner_id", "remote_user", "freund_id", name="uq_fed_freund_live_ein"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_user: Mapped[str] = mapped_column(String(40))
    freund_id: Mapped[int] = mapped_column(Integer, index=True)
    spot: Mapped[str | None] = mapped_column(String(120))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    gemeldet_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FedFremdTeamEvent(Base):
    """Team-Event eines Teams auf einer Partner-Instanz, in dem EIGENE Nutzer (dort als Gast) Mitglied sind. Diese sehen
    es hier immer (Jan 11.11.2026: „alle team-mitglieder egal auf welchem node sollten die team-events immer sehen") —
    anders als globale Events nicht ausblendbar. `mitglieder_json` = eigene user_ids (Strings), die es sehen."""
    __tablename__ = "fed_fremd_team_event"
    __table_args__ = (UniqueConstraint("partner_id", "event_id", name="uq_fed_fremd_team_event"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[int] = mapped_column(Integer)
    mitglieder_json: Mapped[str] = mapped_column(Text)
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedFremdEvent(Base):
    """Globales Event einer Partner-Instanz (Gastgeber rechnet die Bestenlisten netzweit), zur Anzeige hier."""
    __tablename__ = "fed_fremd_event"
    __table_args__ = (UniqueConstraint("partner_id", "gastgeber", "event_id", name="uq_fed_fremd_event2"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[int] = mapped_column(Integer)
    # Relay (11.11.2026): ausrichtende Instanz (bei direktem Partner = dessen Instanz) und die Knoten dazwischen
    gastgeber: Mapped[str | None] = mapped_column(String(120))
    via_json: Mapped[str | None] = mapped_column(Text)
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedFremdSession(Base):
    """Kennzahlen einer Session einer Partner-Instanz (Stufe 1; ab Stufe 2 mehr in daten_json)."""
    __tablename__ = "fed_fremd_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    session_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    remote_user_id: Mapped[str] = mapped_column(String(40), index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    sport: Mapped[str | None] = mapped_column(String(16))
    stufe: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    daten_json: Mapped[str] = mapped_column(Text)
    details_json: Mapped[str | None] = mapped_column(Text)     # Stufe 2, falls der Fahrer sie uns gibt
    aktualisiert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedFreigabe(Base):
    """Stufe, die ein Nutzer DIESER Instanz einem Partner gibt (fehlt = 1, der Grundaustausch). 2 = Session-Details.
    Hoechstens fed_partner.stufe_max (das legt der Betreiber fest)."""
    __tablename__ = "fed_freigabe"
    __table_args__ = (UniqueConstraint("user_id", "partner_id", name="uq_fed_freigabe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    stufe: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # AUFTRAG-5 E4 (Jan 14.11.2026): Puls (Gesundheitsdatum) nur mit eigenem ausdruecklichem Haken, zusaetzlich zu Stufe 2
    puls: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    geaendert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedChatAus(Base):
    """Direktnachricht, die an die Heimat eines Schatten-Kontos weitergegeben wurde (oder werden soll)."""
    __tablename__ = "fed_chat_aus"
    message_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    partner_id: Mapped[int] = mapped_column(Integer, index=True)
    gesendet_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    versuche: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    fehler: Mapped[str | None] = mapped_column(Text)
    # Hash aus Text + Bildern beim letzten Senden — aendert er sich, geht die Nachricht als Aenderung neu raus (11.11.2026)
    stand: Mapped[str | None] = mapped_column(String(64))


class FedChatEin(Base):
    """Von einem Partner eingespielte Direktnachricht (fed_id = "<instanz>:<id>"). Diese Nachrichten gehen nie
    zurueck (sonst Ping-Pong)."""
    __tablename__ = "fed_chat_ein"
    fed_id: Mapped[str] = mapped_column(String(300), primary_key=True)
    message_id: Mapped[int] = mapped_column(Integer, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedChatLikeAus(Base):
    """Zuletzt gemeldeter Like-Stand einer DM-Nachricht (fed_id kanonisch = "<Ursprungsinstanz>:<id>") an den Partner:
    Hash der eigenen Nutzer, die sie geliked haben. Seit 11.11.2026 (SYNC-MATRIX Punkt 3)."""
    __tablename__ = "fed_chat_like_aus"
    fed_id: Mapped[str] = mapped_column(String(300), primary_key=True)
    partner_id: Mapped[int] = mapped_column(Integer, index=True)
    stand: Mapped[str] = mapped_column(String(64))


class FedGastBei(Base):
    """HEIMAT-Seite: dieser Nutzer hat sich bei diesem Partner als Gast angemeldet. Nur dann darf der Partner uns
    Kopien von Nachrichten schicken, die der Nutzer DORT geschrieben hat."""
    __tablename__ = "fed_gast_bei"
    __table_args__ = (UniqueConstraint("user_id", "partner_id", name="uq_fed_gast_bei"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedNutzerSchluessel(Base):
    """HEIMAT: Schluesselpaar des Nutzers fuer Stufe 3. Oeffentlich als SPKI (Base64), privat NUR passphrase-verpackt
    (im Browser erzeugt und verpackt; der Server kann ihn nicht auspacken)."""
    __tablename__ = "fed_nutzer_schluessel"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    oeffentlich: Mapped[str] = mapped_column(Text)
    privat_verpackt: Mapped[str] = mapped_column(Text)      # JSON {salt, iv, iter, daten} Base64
    # AUFTRAG-1 S5: SHA-256 der Notfall-Kennung (im Browser erzeugt, nur der Fahrer kennt sie im Klartext)
    notfall_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSicherungAus(Base):
    """HEIMAT: welcher Block welchen Nutzers liegt mit welchem Stand bei welchem Partner."""
    __tablename__ = "fed_sicherung_aus"
    __table_args__ = (UniqueConstraint("partner_id", "user_id", "block", name="uq_fed_sicherung_aus"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    block: Mapped[str] = mapped_column(String(80))
    hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSicherungEin(Base):
    """PARTNER: verschluesselte Bloecke, die eine Heimat fuer einen ihrer Nutzer hier ablegt (Datei unter DATA_DIR)."""
    __tablename__ = "fed_sicherung_ein"
    __table_args__ = (UniqueConstraint("partner_id", "remote_user", "block", name="uq_fed_sicherung_ein"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_user: Mapped[str] = mapped_column(String(40), index=True)
    block: Mapped[str] = mapped_column(String(80))
    sha256: Mapped[str] = mapped_column(String(64))
    groesse: Mapped[int] = mapped_column(BigInteger)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSicherungSchluessel(Base):
    """PARTNER: der (passphrase-verpackte) Schluessel des Nutzers, damit ein Umzug ohne die Heimat geht."""
    __tablename__ = "fed_sicherung_schluessel"
    __table_args__ = (UniqueConstraint("partner_id", "remote_user", name="uq_fed_sicherung_schluessel"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_user: Mapped[str] = mapped_column(String(40))
    oeffentlich: Mapped[str] = mapped_column(Text)
    privat_verpackt: Mapped[str] = mapped_column(Text)
    notfall_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)   # S5, s. FedNutzerSchluessel
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedUmzug(Base):
    """PARTNER: aus diesem Gast wurde ein eigenes Konto (Umzug). Merkt Herkunft fuer Import und Nachvollziehbarkeit."""
    __tablename__ = "fed_umzug"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    partner_id: Mapped[int] = mapped_column(Integer)
    remote_id: Mapped[str] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedAntrag(Base):
    """Aufnahmeantrag einer anderen Instanz BEI UNS. Annehmen geht erst, wenn die Vereinbarung (Datenschutz,
    gemeinsame Verantwortung bzw. Auftragsverarbeitung bei Stufe 3) von Hand abgeschlossen und hier vermerkt ist.
    Bleibt als Nachweis stehen, auch nach Ablehnung oder spaeterer Kuendigung."""
    __tablename__ = "fed_antrag"
    id: Mapped[int] = mapped_column(primary_key=True)
    instanz: Mapped[str] = mapped_column(String(253), index=True)
    basis_url: Mapped[str] = mapped_column(String(255))
    abruf_url: Mapped[str | None] = mapped_column(String(255))
    schluessel: Mapped[str] = mapped_column(String(64))
    betreiber: Mapped[str | None] = mapped_column(String(200))
    kontakt: Mapped[str | None] = mapped_column(String(200))
    impressum_url: Mapped[str | None] = mapped_column(String(400))
    datenschutz_url: Mapped[str | None] = mapped_column(String(400))
    stufe_wunsch: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    nachricht: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="offen", server_default="offen")  # offen|angenommen|abgelehnt
    vereinbarung_am: Mapped[str | None] = mapped_column(String(10))       # YYYY-MM-DD
    vereinbarung_art: Mapped[str | None] = mapped_column(String(120))
    vereinbarung_von: Mapped[int | None] = mapped_column(Integer, nullable=True)   # AUFTRAG-3 L6: welcher Admin vermerkte
    notiz: Mapped[str | None] = mapped_column(Text)
    stufe: Mapped[int | None] = mapped_column(Integer)                    # vereinbart
    grund: Mapped[str | None] = mapped_column(Text)
    entschieden_von: Mapped[int | None] = mapped_column(Integer)
    entschieden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    antwort_zugestellt: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    eingegangen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedAntragAus(Base):
    """Unser Aufnahmeantrag bei einer ANDEREN Instanz (und ihre Antwort)."""
    __tablename__ = "fed_antrag_aus"
    id: Mapped[int] = mapped_column(primary_key=True)
    instanz: Mapped[str] = mapped_column(String(253), index=True)
    basis_url: Mapped[str] = mapped_column(String(255))
    abruf_url: Mapped[str | None] = mapped_column(String(255))
    schluessel: Mapped[str] = mapped_column(String(64))
    stufe_wunsch: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    status: Mapped[str] = mapped_column(String(16), default="gestellt", server_default="gestellt")  # gestellt|angenommen|abgelehnt
    stufe: Mapped[int | None] = mapped_column(Integer)
    grund: Mapped[str | None] = mapped_column(Text)
    gestellt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    antwort_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FedZwischenlager(Base):
    """PARTNER: Aufnahme einer fremden Uhr, die ihre Heimat nicht erreicht hat. Nur zwischengelagert (Dateien unter
    DATA_DIR/fed-zwischenlager), nie ausgewertet oder angezeigt; der Abgleich liefert sie an die Heimat ab."""
    __tablename__ = "fed_zwischenlager"
    __table_args__ = (UniqueConstraint("partner_id", "session_uuid", name="uq_fed_zwischenlager"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    session_uuid: Mapped[str] = mapped_column(String(80))
    remote_user: Mapped[str] = mapped_column(String(40))
    remote_device: Mapped[str] = mapped_column(String(40))
    start_json: Mapped[str] = mapped_column(Text)
    complete_json: Mapped[str | None] = mapped_column(Text)
    abgeliefert_bis: Mapped[str | None] = mapped_column(Text)      # JSON-Liste "<kind>:<index>" schon bei der Heimat
    fertig_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # alles + Abschluss abgeliefert
    fehler: Mapped[str | None] = mapped_column(Text)
    angelegt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSpiegelAus(Base):
    """HEIMAT: Stand der Spiegel-Bloecke (Stufe 4) je Partner und Nutzer."""
    __tablename__ = "fed_spiegel_aus"
    __table_args__ = (UniqueConstraint("partner_id", "user_id", "block", name="uq_fed_spiegel_aus"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    block: Mapped[str] = mapped_column(String(80))
    hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSpiegelEin(Base):
    """PARTNER: unverschluesselte Kopie (Stufe 4) — Datei unter DATA_DIR/fed-spiegel."""
    __tablename__ = "fed_spiegel_ein"
    __table_args__ = (UniqueConstraint("partner_id", "remote_user", "block", name="uq_fed_spiegel_ein"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_user: Mapped[str] = mapped_column(String(40), index=True)
    block: Mapped[str] = mapped_column(String(80))
    groesse: Mapped[int] = mapped_column(BigInteger)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedSpiegelKonto(Base):
    """PARTNER: Zugangsdaten des Fahrers aus dem Spiegel (Stufe 4) — fuer die Anmeldung, wenn die Heimat weg ist."""
    __tablename__ = "fed_spiegel_konto"
    __table_args__ = (UniqueConstraint("partner_id", "remote_user", name="uq_fed_spiegel_konto"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    remote_user: Mapped[str] = mapped_column(String(40))
    email: Mapped[str] = mapped_column(String(255), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedAnmeldeNonce(Base):
    """Verbrauchte Anmelde-Bestaetigungen (jti) — jede gilt genau einmal."""
    __tablename__ = "fed_anmelde_nonce"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


# ------------------------------------------------------------------ Federationsweite Events (AUFTRAG-2, 14.11.2026)
class FedEventEinstellung(Base):
    """Einstellungen eines Events des eigenen offiziellen Teams fuer die Federation (eine Zeile je team_events.id).
    `einsprueche`/`echte_spur_top` sind fuer Ausbaustufe 2 angelegt und bleiben in Stufe 1 fest aus."""
    __tablename__ = "fed_event_einstellung"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fed_weit: Mapped[bool] = mapped_column(Boolean, default=False)
    grace_min: Mapped[int] = mapped_column(Integer, default=240)
    name_bleibt: Mapped[bool] = mapped_column(Boolean, default=False)
    zusatz_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    einsprueche: Mapped[bool] = mapped_column(Boolean, default=False)
    echte_spur_top: Mapped[int] = mapped_column(Integer, default=0)
    fassung: Mapped[int] = mapped_column(Integer, default=0)
    paket_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paket_json: Mapped[str | None] = mapped_column(Text, nullable=True)      # zuletzt signiertes Paket (Inhalt + Signatur)
    endgueltig_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Veranstalter schliesst ab, obwohl Knoten mit Teilnehmern noch nicht bis Event-Ende gemeldet haben (Jan 20.11.2026:
    # „keine fixe grenze, darf der veranstalter entscheiden") — mit Vermerk, welche fehlten
    abschluss_erzwungen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ohne_knoten_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    geaendert_von: Mapped[int | None] = mapped_column(Integer, nullable=True)
    geaendert_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedEventTeilnahme(Base):
    """Mitmachen eines EIGENEN Fahrers an einem federationsweiten Event (auch eines anderen Gastgebers). Nur anhaengen;
    es gilt der neueste Eintrag je (user_id, gastgeber, event_id). Geht spaeter im Einwilligungs-Register auf."""
    __tablename__ = "fed_event_teilnahme"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    gastgeber: Mapped[str] = mapped_column(String(253))
    event_id: Mapped[int] = mapped_column(Integer)
    wert: Mapped[str] = mapped_column(String(4))                 # an | ab
    zeit: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    paket_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fassung: Mapped[int | None] = mapped_column(Integer, nullable=True)


class FedFremdTeilnahme(Base):
    """Empfangene Teilnahme (Stufe-1-Art `teilnahme`) eines Fahrers eines anderen Knotens — der Gastgeber zaehlt damit."""
    __tablename__ = "fed_fremd_teilnahme"
    __table_args__ = (UniqueConstraint("partner_id", "schluessel", name="uq_fed_fremd_teilnahme"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), index=True)
    schluessel: Mapped[str] = mapped_column(String(300))
    gastgeber: Mapped[str] = mapped_column(String(253), index=True)
    event_id: Mapped[int] = mapped_column(Integer)
    remote_user: Mapped[str] = mapped_column(String(40))
    seit: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paket_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedFremdEventPaket(Base):
    """Signiertes Event-Paket eines anderen Gastgebers (gegen dessen Schluessel geprueft). Nur eine hoehere Fassung ersetzt."""
    __tablename__ = "fed_fremd_event_paket"
    gastgeber: Mapped[str] = mapped_column(String(253), primary_key=True)
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fassung: Mapped[int] = mapped_column(Integer)
    paket_hash: Mapped[str] = mapped_column(String(64))
    paket_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedTeamBedingung(Base):
    """Team-Teilnahmebedingungen fuer federationsweite Events: der Leiter nimmt sie an (wert an) oder zurueck (ab).
    Nur anhaengen; es gilt der neueste Eintrag je Team."""
    __tablename__ = "fed_team_bedingung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(Integer, index=True)
    angenommen_von: Mapped[int] = mapped_column(Integer)
    wert: Mapped[str] = mapped_column(String(4), default="an")
    zeit: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    fassung: Mapped[int] = mapped_column(Integer, default=1)



class FedPartnerLog(Base):
    """Aenderungslog der Partner-Einstellungen (AUFTRAG-3 L6, Befund 19): wer hat wann was von alt auf neu gesetzt.
    Nur anhaengen (REGELN 5.7 „nachweisbar")."""
    __tablename__ = "fed_partner_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    instanz: Mapped[str] = mapped_column(String(253), index=True)
    admin_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    zeit: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)
    feld: Mapped[str] = mapped_column(String(40))
    alt: Mapped[str | None] = mapped_column(String(300), nullable=True)
    neu: Mapped[str | None] = mapped_column(String(300), nullable=True)


class FedLoeschBeleg(Base):
    """Nachweis je ausgegebener Loeschmarke (11.12.2026, Jan: „datenschutz-relevantes sollte lueckenlos geloggt werden —
    aber datenschutzkonform"). OHNE Personenbezug: kein Schluessel (Session-/Fahrer-Kennung), nur Log-Nummer, Art, Zeit,
    Ziel-Partner (Stufe 2) und bei Kontoloeschungen, ob das Konto zu dem Zeitpunkt noch bestand (Widerruf). Bleibt
    stehen, wenn das Aenderungs-Log verdichtet wird — dort faellt eine Loeschmarke weg, sobald derselbe Schluessel neu
    ausgegeben wird. Nur anhaengen (ausgabe.loeschbelege_nachziehen)."""
    __tablename__ = "fed_loesch_beleg"
    log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)   # = fed_aenderung.id
    art: Mapped[str] = mapped_column(String(32))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    partner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # NULL = an alle
    widerruf: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")   # loeschung_konto, Konto besteht


class FedQuittung(Base):
    """Quittungen der Partner (11.12.2026): ab wann ein Partner alles bis `bis` bestaetigt hat (sein /changes?since=…).
    Nur geschrieben, wenn dabei eine Loeschmarke neu quittiert wird — damit steht je Loeschmarke und Partner der
    Zeitpunkt fest, nicht nur „inzwischen angekommen". Instanz als Text (bleibt, auch wenn der Partner entfernt wird).
    Nur anhaengen."""
    __tablename__ = "fed_quittung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    instanz: Mapped[str] = mapped_column(String(253), index=True)
    bis: Mapped[int] = mapped_column(BigInteger)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt)


class FedLoeschEingang(Base):
    """Empfangene Loeschmarken (11.12.2026), zusammengefasst je Abruf, Partner und Art — ohne Schluessel. Damit kann der
    Empfaenger belegen, wann er wie viele Loeschungen welcher Art von wem umgesetzt hat. Nur anhaengen."""
    __tablename__ = "fed_loesch_eingang"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    instanz: Mapped[str] = mapped_column(String(253), index=True)
    art: Mapped[str] = mapped_column(String(32))
    anzahl: Mapped[int] = mapped_column(Integer)
    weg: Mapped[str] = mapped_column(String(8), default="direkt", server_default="direkt")   # direkt | relay
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_jetzt, index=True)


def partner_log(db, instanz: str, admin_id: int | None, aenderungen: dict) -> None:
    """{feld: (alt, neu)} — nur echte Aenderungen werden geschrieben (Aufrufer committet)."""
    for f, (a, n) in aenderungen.items():
        if a != n:
            db.add(FedPartnerLog(instanz=instanz, admin_id=admin_id, feld=f[:40],
                                 alt=None if a is None else str(a)[:300], neu=None if n is None else str(n)[:300]))


_schema_ok = False


def schema_nachziehen() -> None:
    """Spalten, die nach dem ersten Anlegen dazukamen (create_all ergaenzt keine Spalten). Einmal je Prozess."""
    global _schema_ok
    if _schema_ok:
        return
    from sqlalchemy import text
    from ..db import engine
    with engine.begin() as conn:
        # ADD COLUMN IF NOT EXISTS nimmt die Tabellensperre AUCH, wenn die Spalte schon da ist — nach jedem Deploy liefen
        # die ersten Anfragen so in den Lock-Timeout (12.11.2026, node5: GET /api/fed/global 500). Deshalb vorher
        # nachsehen und nur Fehlendes aendern.
        import re as _re
        da = {(t, c) for t, c in conn.execute(text(
            "select table_name, column_name from information_schema.columns where table_name like 'fed_%'"))}
        indizes = {n for (n,) in conn.execute(text("select indexname from pg_indexes where tablename like 'fed_%'"))}
        constraints = {n for (n,) in conn.execute(text("select conname from pg_constraint"))}
        _roh = conn.execute

        def _exec(stmt, *a, **k):
            t = str(stmt)
            m = _re.match(r"ALTER TABLE IF EXISTS (\w+) ADD COLUMN IF NOT EXISTS (\w+)", t)
            if m and (m.group(1), m.group(2)) in da:
                return None
            m = _re.match(r"CREATE (?:UNIQUE )?INDEX IF NOT EXISTS (\w+)", t)
            if m and m.group(1) in indizes:
                return None
            m = _re.match(r"ALTER TABLE IF EXISTS \w+ DROP CONSTRAINT IF EXISTS (\w+)", t)
            if m and m.group(1) not in constraints:
                return None
            return _roh(stmt, *a, **k)
        conn.execute = _exec
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS abruf_url VARCHAR(255)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_aenderung ADD COLUMN IF NOT EXISTS partner_id INTEGER"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_fed_aenderung_partner_id ON fed_aenderung (partner_id)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_session ADD COLUMN IF NOT EXISTS details_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS live_anzahl INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS live_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS foiler_anzahl INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS interaktionen BOOLEAN DEFAULT true"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS interaktionen_gegen BOOLEAN"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_session_nennung ADD COLUMN IF NOT EXISTS gps BOOLEAN"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS gast_anmeldung BOOLEAN"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_chat_aus ADD COLUMN IF NOT EXISTS stand VARCHAR(64)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_nutzer ADD COLUMN IF NOT EXISTS supporter INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS live_gruen_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS protokoll INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS auswertung VARCHAR(32)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS abgeholt_bis BIGINT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS geliefert_bis BIGINT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS stand_bis TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_event_einstellung ADD COLUMN IF NOT EXISTS abschluss_erzwungen_am TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_event_einstellung ADD COLUMN IF NOT EXISTS ohne_knoten_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_event ADD COLUMN IF NOT EXISTS gastgeber VARCHAR(120)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_event ADD COLUMN IF NOT EXISTS via_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_event DROP CONSTRAINT IF EXISTS uq_fed_fremd_event"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_fed_fremd_event2 ON fed_fremd_event (partner_id, gastgeber, event_id)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_spot_notiz ADD COLUMN IF NOT EXISTS likes INTEGER DEFAULT 0"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS eigener_betreiber BOOLEAN DEFAULT false"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_nutzer ADD COLUMN IF NOT EXISTS global_aus BOOLEAN DEFAULT false"))
        from .zahlen import FedNetzZahl
        FedNetzZahl.__table__.create(bind=conn, checkfirst=True)        # Relay-Stufe 1 (zahlen.py, 12.11.2026)
        from .relay2 import FedRelayLog
        FedRelayLog.__table__.create(bind=conn, checkfirst=True)        # Relay-Stufe 2 (relay2.py, 12.11.2026)
        from .teams_beitritt import FedFremdTeamMitglied, FedTeamBeitritt
        FedTeamBeitritt.__table__.create(bind=conn, checkfirst=True)    # Teams anderer Knoten beitreten (27.11.2026)
        from .wechsel import tabellen_anlegen as _wechsel_tabellen
        _wechsel_tabellen(conn)                                          # Schatten + Event-Ausnahmen (02.12.2026)
        from .ersatzbild import tabelle_anlegen as _ersatz_tabelle
        _ersatz_tabelle(conn)                                            # Ersatzzeichnung je Session (03.12.2026)
        from .nennung import tabelle_anlegen as _nennung_tabelle
        _nennung_tabelle(conn)                                           # Herkunft + Geraet je Session (03.12.2026)
        from .formbild import tabelle_anlegen as _formbild_tabelle
        _formbild_tabelle(conn)                                          # Bild der Fahrtform je Session (03.12.2026)
        from .fremdpumps import tabelle_anlegen as _fremdpumps_tabelle
        _fremdpumps_tabelle(conn)                                        # Pumps laut Plattform je Runde (03.12.2026)
        FedFremdTeamMitglied.__table__.create(bind=conn, checkfirst=True)
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS vertritt_id INTEGER"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_fed_partner_vertritt_id ON fed_partner (vertritt_id)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS ueber_zwilling VARCHAR(253)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS zwilling_wartet_seit TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_nutzer_schluessel ADD COLUMN IF NOT EXISTS notfall_hash VARCHAR(64)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_sicherung_schluessel ADD COLUMN IF NOT EXISTS notfall_hash VARCHAR(64)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_fed_sicherung_schluessel_notfall_hash ON fed_sicherung_schluessel (notfall_hash)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS nur_relay BOOLEAN DEFAULT false"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS plattform_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS plattform_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS manifest_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS manifest_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS relay_cursor BIGINT DEFAULT 0"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS gesperrt_liste_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS stufe_gegen INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS stufe_gegen_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_aenderung ADD COLUMN IF NOT EXISTS tag TIMESTAMPTZ"))
        stichtag_neu = ("fed_partner", "ausliefern_ab") not in da
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS ausliefern_ab DATE"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS ab_gegen DATE"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS ab_genutzt DATE"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS ab_genutzt_erlaubt BOOLEAN DEFAULT false"))
        if stichtag_neu and ("fed_partner", "id") in da:
            # Bestehende Verbindungen (Testnetz) behalten ihren Austausch: beide Seiten „ab 2000", als schon bestaetigt
            # und genutzt — sonst wuerde beim Deploy alles geloescht und neu geholt. Neue Partner: Tag des Anlegens.
            _roh(text("UPDATE fed_partner SET ausliefern_ab = DATE '2000-01-01', ab_gegen = DATE '2000-01-01', "
                      "ab_genutzt = DATE '2000-01-01', ab_genutzt_erlaubt = true WHERE nur_relay IS NOT TRUE"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS netz_json TEXT"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS rolle5 VARCHAR(12)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS rolle5_gegen VARCHAR(12)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_fremd_nutzer ADD COLUMN IF NOT EXISTS anbieter VARCHAR(120)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_rest_anbieter ADD COLUMN IF NOT EXISTS max_anfragen_min INTEGER DEFAULT 600"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_rest_anbieter ADD COLUMN IF NOT EXISTS max_uploads_min INTEGER DEFAULT 60"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_rest_anbieter ADD COLUMN IF NOT EXISTS stufe2 BOOLEAN DEFAULT false"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS absage VARCHAR(20)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS absage_at TIMESTAMPTZ"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_ausgabe ADD COLUMN IF NOT EXISTS nutzer_id INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_antrag ADD COLUMN IF NOT EXISTS vereinbarung_von INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_freigabe ADD COLUMN IF NOT EXISTS puls BOOLEAN DEFAULT false"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS avv_am VARCHAR(10)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS avv_fassung VARCHAR(120)"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_partner ADD COLUMN IF NOT EXISTS avv_von INTEGER"))
        conn.execute(text("ALTER TABLE IF EXISTS fed_beleg_stand ADD COLUMN IF NOT EXISTS gleich_ok BOOLEAN DEFAULT false"))  # R2-F26
        # R2-F22 (22.11.2026): fed_event_daten eindeutig je (partner_id, schluessel) statt je schluessel
        if "uq_fed_event_daten_partner_schluessel" not in constraints and "uq_fed_event_daten_partner_schluessel" not in indizes \
                and ("fed_event_daten", "schluessel") in da:
            conn.execute(text("DROP INDEX IF EXISTS ix_fed_event_daten_schluessel"))
            conn.execute(text("ALTER TABLE fed_event_daten DROP CONSTRAINT IF EXISTS fed_event_daten_schluessel_key"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_fed_event_daten_schluessel ON fed_event_daten (schluessel)"))
            conn.execute(text("ALTER TABLE fed_event_daten ADD CONSTRAINT uq_fed_event_daten_partner_schluessel "
                              "UNIQUE (partner_id, schluessel)"))
        # Sync-Architektur Schritt 1 (12.11.2026): Warteschlange + Trigger — NACH allen Spalten (nutzer_id) anlegen
        from .geaendert import FedGeaendert, anlegen as _trigger_anlegen
        FedGeaendert.__table__.create(bind=conn, checkfirst=True)
        if "ix_fed_ausgabe_nutzer_id" not in indizes:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_fed_ausgabe_nutzer_id ON fed_ausgabe (nutzer_id)"))
        _trigger_anlegen(conn)
    # 01.12.2026 (Review A9 + Jan): Daten-Umstellung „Freigaben je Partner >= 2 -> 1" (idempotent, je Prozessstart)
    try:
        from ..db import SessionLocal
        from .register import freigaben_je_partner_umstellen
        with SessionLocal() as _db:
            freigaben_je_partner_umstellen(_db)
    except Exception:  # noqa: BLE001 — der Start darf daran nicht scheitern; beim naechsten Prozessstart erneut
        import logging
        logging.getLogger(__name__).exception("Federation: Umstellung der Freigaben je Partner fehlgeschlagen")
    _schema_ok = True


# Relay-Stufe 1 (zahlen.py): Modell mit registrieren, damit create_all die Tabelle anlegt
from . import zahlen as _zahlen  # noqa: E402,F401
from . import relay2 as _relay2  # noqa: E402,F401  Relay-Stufe 2 (fed_relay_log)
from . import ki_board as _ki_board  # noqa: E402,F401  KI-Board (fed_ki_nachricht, 04.12.2026)
from . import reihenfolge as _reihenfolge  # noqa: E402,F401  fed_beleg_stand
from . import stichtag as _stichtag  # noqa: E402
_stichtag._einhaengen()   # fed_aenderung.tag beim Schreiben (Stichtag je Verbindung)
from . import geaendert as _geaendert  # noqa: E402,F401  fed_geaendert (Sync-Architektur Schritt 1)
from . import register as _register  # noqa: E402,F401  fed_einwilligung (AUFTRAG-4)
from . import wechsel as _wechsel  # noqa: E402,F401  fed_schatten, fed_event_neu (02.12.2026)
from . import eventrecht as _eventrecht  # noqa: E402,F401  fed_event_recht (02.12.2026)
from . import sozial_netz as _sozial_netz  # noqa: E402,F401  fed_kommentar, fed_like, fed_like_eingang (02.12.2026)
from . import uhr_kopplung as _uhr_kopplung  # noqa: E402,F401  fed_uhr_warten, fed_uhr_abholung (20.11.2026)
from . import stufe2 as _stufe2  # noqa: E402,F401  fed_details_wartend (20.11.2026)
from . import weiterleitung as _weiterleitung  # noqa: E402,F401  fed_weiterleitung_abgelehnt (20.11.2026)
from . import event_daten as _event_daten  # noqa: E402,F401  fed_event_daten (AUFTRAG-2 Abschnitt 9, 20.11.2026)
from . import bestand as _bestand  # noqa: E402,F401  fed_bestand (R2-F26, 22.11.2026)
from . import teams_beitritt as _teams_beitritt  # noqa: E402,F401  fed_team_beitritt, fed_fremd_team_mitglied (27.11.2026)
