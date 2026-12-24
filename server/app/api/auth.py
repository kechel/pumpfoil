"""Registrierung + Login (JWT)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import kontensync, models, tanz
from ..config import get_settings
from ..accounts import ist_store_roboter_adresse
from .. import loeschung, sitzungen
import logging

from ..db import get_db
from ..media import delete_media
from ..mailer import send_email
from .admin import _purge_session
from ..schemas import AgeRangeIn, ForgotIn, LoginIn, PasswordChangeIn, ProfileIn, ProfileOut, RegisterIn, ResetIn, TokenOut
from ..protokoll import AnmeldeRoute
from ..ratelimit import fehlversuch_merken, fehlversuche_pruefen, rate_limit
from ..security import (create_access_token, hash_password, needs_rehash, new_token, token_hash,
                        token_kandidaten, verify_password)

# Fester Vergleichs-Hash fuer unbekannte E-Mails (s. login). Einmal beim Import gerechnet.
_DUMMY_HASH = hash_password("kein-konto-" + new_token(8))
from .deps import current_user

log = logging.getLogger(__name__)

RESET_TTL_MIN = 60

# Unterstützte UI-Sprachen (inkl. Dialekte). Quelle der Wahrheit auch im Frontend (i18n).
# MUSS mit den Sprachlisten der Clients uebereinstimmen: web/src/i18n (locales/*.ts),
# `I18n.LANGS` (Android) und `Loc.langs` (iOS/Apple Watch). Was hier fehlt, faellt in
# `_clean_lang` still auf Englisch zurueck — der Nutzer stellt seine Sprache um, die App zeigt
# sie sofort, und beim naechsten Profil-Abruf springt alles auf Englisch zurueck.
# Genau das ist mit "pl" passiert (gemeldet 01.09. von einem polnischen Nutzer): Polnisch war
# seit dem 25.08. in allen drei Clients, hier aber nie ergaenzt. Belegt: KEIN einziges der 393
# Konten hatte `language = "pl"`, obwohl die Sprache angeboten wurde.
SUPPORTED_LANGS = {"de", "gsw", "de-AT", "en", "fr", "it", "es", "fi", "nl", "cs",
                   "pt", "pt-PT", "ja", "zh", "ru", "id", "nb", "pl", "hr", "da", "sv", "hu"}


def _clean_lang(raw: str | None, fallback: str = "en") -> str:
    """Normalisiert einen Sprachcode auf eine unterstützte Sprache, sonst Fallback."""
    code = (raw or "").strip()
    return code if code in SUPPORTED_LANGS else fallback


router = APIRouter(prefix="/api/auth", tags=["auth"])


def _clean_display_name(db: Session, raw: str | None, exclude_id: int | None = None) -> str | None:
    """Trimmt + validiert den Anzeigenamen und prüft Eindeutigkeit (case-insensitiv).
    Leer -> None (kein Name). Bereits vergeben -> 409. (Für Profil-EDIT: bewusste Wahl.)"""
    name = (raw or "").strip()
    if not name:
        return None
    if len(name) < 2 or len(name) > 40:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anzeigename muss 2–40 Zeichen lang sein")
    q = db.query(models.User).filter(func.lower(models.User.display_name) == name.lower())
    if exclude_id is not None:
        q = q.filter(models.User.id != exclude_id)
    if q.first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Anzeigename ist bereits vergeben")
    try:  # Federation: auch bei verbundenen Instanzen vergeben?
        from ..federation.namen import bei_partnern
        if bei_partnern(db, name):
            raise HTTPException(status.HTTP_409_CONFLICT, "Anzeigename ist bereits vergeben")
    except ImportError:
        pass
    return name


def _name_taken(db: Session, name: str) -> bool:
    if db.query(models.User).filter(func.lower(models.User.display_name) == name.lower()).first() is not None:
        return True
    try:  # Federation: auch bei verbundenen Instanzen vergeben?
        from ..federation.namen import bei_partnern
        return bei_partnern(db, name)
    except ImportError:
        return False


def next_free_display_name(db: Session, base: str) -> str:
    """Freien Anzeigenamen ableiten: `base` nehmen; ist er vergeben, die nächste freie
    Zahl ab 2 anhängen (Jan -> Jan2 -> Jan3 …). Case-insensitiv, max. 40 Zeichen."""
    base = base.strip()[:40]
    if not _name_taken(db, base):
        return base
    i = 2
    while True:
        suffix = str(i)
        cand = base[:40 - len(suffix)] + suffix
        if not _name_taken(db, cand):
            return cand
        i += 1


def _create_display_name(db: Session, raw: str | None) -> str | None:
    """Anzeigename beim ANLEGEN eines Kontos: Länge prüfen, dann bei Kollision automatisch
    durchnummerieren (kein 409). Leer -> None."""
    name = (raw or "").strip()
    if not name:
        return None
    if len(name) < 2 or len(name) > 40:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anzeigename muss 2–40 Zeichen lang sein")
    return next_free_display_name(db, name)


def _needs_classification_id(db: Session, user_id: int) -> int | None:
    """Neueste eigene Session, die auf Zuordnung wartet — Ziel des Startseiten-Hinweises."""
    try:
        row = (db.query(models.Session.id)
               .filter(models.Session.user_id == user_id,
                       models.Session.deleted.isnot(True),
                       models.Session.needs_classification.is_(True))
               .order_by(models.Session.id.desc()).first())
        return int(row[0]) if row else None
    except Exception:  # noqa: BLE001
        return None


def _needs_classification(db: Session, user_id: int) -> int:
    """Eigene Sessions, die auf eine Zuordnung warten. Wird in jedes Profil-Payload gehängt, weil die
    Startseite den Hinweis daraus baut (Jan: „der andere sollte schon eine meldung sehen in seinem
    homebereich … oder einen marker an seiner session")."""
    try:
        return int(db.query(func.count(models.Session.id)).filter(
            models.Session.user_id == user_id,
            models.Session.deleted.isnot(True),
            models.Session.needs_classification.is_(True)).scalar() or 0)
    except Exception:  # noqa: BLE001 – darf das Profil nie brechen
        return 0


SORTED_OUT_NEU_TAGE = 7   # so lange gilt eine aussortierte Aufnahme als „frisch" (Hervorhebung)


def _sorted_out(db: Session, user_id: int) -> tuple[int, int]:
    """Aussortierte eigene Aufnahmen, die noch niemandem zugeordnet sind: (Anzahl, davon frisch).

    „Frisch" = in den letzten `SORTED_OUT_NEU_TAGE` Tagen aufgenommen. Nur diese heben den Tab
    hervor (Jans Vorgabe 05.08.): zehn Aussortierte von vor drei Monaten sind kein Anlass mehr,
    jemanden anzustupsen — die Hervorhebung verfaellt dadurch von selbst und braucht kein
    Wegklicken.

    Dieselbe Bedingung wie der „Aussortiert"-Tab (`sessions.py:_apply_pump_filter`, filter=other):
    `is_pumpfoil` NICHT true. Bewusst ausgenommen, damit der Hinweis nur zeigt, wo Zuordnen noch
    etwas AENDERT:
      • `is_pumpfoil IS NULL` -> noch nicht analysiert, da steht das Urteil gar nicht fest.
      • `needs_classification` -> hat schon seinen eigenen, deutlicheren Hinweis (kein Doppel-Nerven).
      • `sport_source` owner/admin -> ein Mensch hat die Frage bereits beantwortet.
      • `data_quality` != ok -> als Test/Datenmuell/Duplikat abgehakt, das ist gewollt aussortiert.
      • laufende Aufnahmen (recording/live).
    Die persoenliche Empfindlichkeit bleibt hier aussen vor: sie kann Laeufe nur ZUSAETZLICH finden,
    und dann steht die Aufnahme ohnehin nicht mehr im Tab.
    """
    try:
        q = (db.query(models.Session.started_at)
             .filter(models.Session.user_id == user_id,
                     models.Session.deleted.isnot(True),
                     models.Session.is_pumpfoil.is_(False),
                     models.Session.needs_classification.isnot(True),
                     or_(models.Session.sport_source.is_(None),
                         models.Session.sport_source.in_(("default", "auto"))),
                     or_(models.Session.data_quality.is_(None),
                         models.Session.data_quality == "ok"),
                     models.Session.status.notin_(("recording", "live"))))
        grenze = datetime.now(timezone.utc) - timedelta(days=SORTED_OUT_NEU_TAGE)
        alle = [r[0] for r in q.all()]
        neu = 0
        for ts in alle:
            if ts is None:
                continue
            # Naive Zeitstempel als UTC lesen, sonst schlaegt der Vergleich fehl.
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= grenze:
                neu += 1
        return len(alle), neu
    except Exception:  # noqa: BLE001 – darf das Profil nie brechen
        return 0, 0


def _profile_hinweise(db: Session, user_id: int, user: models.User | None = None) -> dict:
    """Die Hinweis-Zahlen fuer die Startseite, an EINER Stelle gebuendelt — vier Endpunkte geben
    ProfileOut zurueck, und die Felder sollen nie zwischen ihnen auseinanderlaufen.

    `user` optional, nur fuer `onboarding_due`: die Regel braucht `created_at` und den Merker,
    also das Objekt und nicht bloss die Id. Fehlt es, bleibt das Feld false — lieber kein
    Assistent als einer fuer jemanden, der schon fahrt."""
    from .settings import onboarding_faellig
    anzahl, neu = _sorted_out(db, user_id)
    return {"needs_classification": _needs_classification(db, user_id),
            "needs_classification_id": _needs_classification_id(db, user_id),
            "sorted_out": anzahl, "sorted_out_new": neu,
            "onboarding_due": onboarding_faellig(user) if user is not None else False}


REGISTER_VERGEBEN_MAX = 30


@router.post("/register", response_model=TokenOut)
def register(
    body: RegisterIn, db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(5, 3600, "register")),
) -> TokenOut:
    from ..federation.auftritt import registrierung_offen   # Federation: Betreiber kann neue Konten abschalten
    if not registrierung_offen(db):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is closed on this server")
    existing = db.query(models.User).filter_by(email=body.email.lower()).first()
    if existing:
        # „Schon vergeben" verraet, dass es ein Konto gibt (S-017). Die Meldung bleibt (Jan, 29.10.2026:
        # gute Bedienung), aber gebremst: je IP ohnehin 5/h (oben), und ueber ALLE IPs zusammen
        # hoechstens REGISTER_VERGEBEN_MAX solcher Antworten je Stunde — gegen Durchprobieren von
        # Adresslisten ueber viele IPs. Im Alltag kommt das ein paar Mal am Tag vor.
        fehlversuche_pruefen(db, "register-vergeben", REGISTER_VERGEBEN_MAX, 3600,
                             "Zu viele Versuche. Bitte spaeter erneut versuchen.")
        fehlversuch_merken(db, "register-vergeben")
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    name = _create_display_name(db, body.display_name)   # bei Kollision automatisch durchnummerieren
    user = models.User(
        email=body.email.lower(), password_hash=hash_password(body.password), display_name=name,
        language=_clean_lang(body.language),
        # Automatische Store-Pruefkonten gar nicht erst sichtbar werden lassen.
        hidden=ist_store_roboter_adresse(body.email) or None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/me", response_model=ProfileOut)
def me(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> ProfileOut:
    return ProfileOut(id=user.id, email=user.email, display_name=user.display_name, avatar_url=user.avatar_url, is_admin=user.is_admin, language=user.language or "en", beta=True, foil_sensitivity=(user.foil_sensitivity or "normal"), pump_unit=(user.pump_unit or "hz"), show_online=(user.show_online is not False), social_allowed=(user.social_allowed is not False),
                      **_profile_hinweise(db, user.id, user))


@router.patch("/me", response_model=ProfileOut)
@router.put("/me", response_model=ProfileOut)  # PUT-Alias: Android-HttpURLConnection kann kein PATCH
def update_me(
    body: ProfileIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    # display_name nur ändern, wenn mitgeschickt (reiner Sprachwechsel lässt ihn unangetastet).
    if body.display_name is not None:
        name = _clean_display_name(db, body.display_name, exclude_id=user.id)
        if name is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anzeigename darf nicht leer sein")
        user.display_name = name
    if body.language is not None:
        user.language = _clean_lang(body.language, fallback=user.language or "en")
    # Persönliche Erkennungs-Empfindlichkeit: bei Änderung im HINTERGRUND die EIGENEN Sessions
    # (nur die noch nicht für dieses Preset gecachten) reanalysieren — Request kommt sofort zurück,
    # PWA pollt /me/reanalysis für die Fortschrittsanzeige. Die Reanalyse schreibt die KANONISCHEN
    # Spalten um, das gewählte Preset gilt also auch in Community und Rekorden (s. models.User
    # .foil_sensitivity und analysis/gps.py) — hier stand bis 11.09.2026 "bleiben Standard".
    # Anzeige-Einheit der Kadenz: reine Darstellung -> KEINE Reanalyse, kein Einfluss auf Rekorde.
    if body.pump_unit is not None:
        user.pump_unit = body.pump_unit if body.pump_unit in ("hz", "ppm") else "hz"
    if body.show_online is not None:
        user.show_online = bool(body.show_online)
    if body.foil_sensitivity is not None:
        from ..analysis.gps import SENSITIVITY_PRESETS
        from ..reanalysis import start_reanalysis
        new_sens = body.foil_sensitivity if body.foil_sensitivity in SENSITIVITY_PRESETS else "normal"
        if new_sens != (user.foil_sensitivity or "normal"):
            user.foil_sensitivity = new_sens
            db.commit()
            # Kanonische Spalten aller eigenen Sessions auf das neue Preset umschreiben (auch
            # ->normal, um auf die Standardlimits zurückzugehen). Läuft im Hintergrund.
            start_reanalysis(user.id, new_sens)
    db.commit()
    db.refresh(user)
    return ProfileOut(id=user.id, email=user.email, display_name=user.display_name, avatar_url=user.avatar_url, is_admin=user.is_admin, language=user.language or "en", beta=True, foil_sensitivity=(user.foil_sensitivity or "normal"), pump_unit=(user.pump_unit or "hz"), show_online=(user.show_online is not False), social_allowed=(user.social_allowed is not False),
                      **_profile_hinweise(db, user.id, user))


@router.put("/me/age-range", response_model=ProfileOut)
@router.post("/me/age-range", response_model=ProfileOut)
def set_age_range(
    body: AgeRangeIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    """Ergebnis der iOS Declared Age Range API übernehmen: sperrt Social-Features (UGC/Feed/Chat)
    für unter-13 (Apple-Vorgabe). Gilt plattformweit über das social_allowed-Flag."""
    user.social_allowed = bool(body.social_allowed)
    user.age_bracket = (body.age_bracket or None)
    db.commit()
    db.refresh(user)
    return ProfileOut(id=user.id, email=user.email, display_name=user.display_name, avatar_url=user.avatar_url,
                      is_admin=user.is_admin, language=user.language or "en",
                      beta=True,
                      foil_sensitivity=(user.foil_sensitivity or "normal"), pump_unit=(user.pump_unit or "hz"), show_online=(user.show_online is not False),
                      social_allowed=(user.social_allowed is not False),
                      **_profile_hinweise(db, user.id, user))


@router.get("/me/reanalysis")
def reanalysis_progress(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Fortschritt der Hintergrund-Reanalyse nach Empfindlichkeits-Wechsel (für die PWA-Anzeige)."""
    from ..reanalysis import progress_for
    return progress_for(db, user.id)


@router.get("/me/export")
def export_me(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """DSGVO-Datenexport: alle personenbezogenen Daten des Nutzers als JSON."""
    def _j(s):
        try:
            return json.loads(s) if s else None
        except ValueError:
            return None
    sessions = []
    for s in db.query(models.Session).filter_by(user_id=user.id).order_by(models.Session.started_at.asc()).all():
        ar = db.query(models.AnalysisResult).filter_by(session_id=s.id).first()
        sessions.append({
            "id": s.id,
            "uuid": s.session_uuid,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "ended_at": getattr(s, "ended_at", None).isoformat() if getattr(s, "ended_at", None) else None,
            "sport": s.sport,
            "place": s.place_name,
            "caption": s.caption,
            "youtube_url": s.youtube_url,
            "metrics": _j(ar.metrics_json) if ar else None,
            "segments": _j(ar.segments_json) if ar else None,
            "track_geojson": _j(ar.track_geojson) if ar else None,
            "labels": [
                {"label": l.label, "t_start_ms": l.t_start_ms, "t_end_ms": l.t_end_ms}
                for l in db.query(models.Label).filter_by(session_id=s.id).all()
            ],
            "photos": [p.url for p in db.query(models.SessionPhoto).filter_by(session_id=s.id).all()],
            "videos": [v.youtube_url for v in db.query(models.SessionVideo).filter_by(session_id=s.id).all()],
            # „Rate this analysis" (eigene Bewertung der Auswertung), s. api/bewertung.py
            "rating": next(({"answers": _j(b.antworten_json), "comment": b.kommentar}
                            for b in db.query(models.SessionBewertung).filter_by(session_id=s.id, user_id=user.id).all()), None),
            # Tanz-App: Abschnitte, Uhr-Original, Rhythmus-Werte, GPS-Fixe (app/tanz.py), nur bei Tanz-Sessions
            "dance": tanz.laden(db, s.id),
        })
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "email": user.email,
            "display_name": user.display_name,
            "language": user.language,
            "avatar_url": user.avatar_url,
            "created_at": getattr(user, "created_at", None).isoformat() if getattr(user, "created_at", None) else None,
        },
        "sessions": sessions,
        # Spot-Beschreibungen sind eigene Texte + eigene Fotos -> gehoeren in den Export
        # (die Liste hier ist explizit; neue Tabellen fallen sonst stumm durch).
        "spot_notes": [
            {
                "spot_id": n.spot_id,
                "spot": (db.get(models.Spot, n.spot_id).name if db.get(models.Spot, n.spot_id) else None),
                "text": n.text,
                "updated_at": n.updated_at.isoformat() if n.updated_at else None,
                "photos": [f.url for f in db.query(models.SpotNotePhoto).filter_by(note_id=n.id).all()],
            }
            for n in db.query(models.SpotNote).filter_by(user_id=user.id).all()
        ],
        # Vom Admin fuer eine Saison aus dem Performance-Board genommen (app/perf_sperre.py)
        "performance_board_bans": [
            {"season": z.jahr, "reason": z.grund, "at": z.created_at.isoformat() if z.created_at else None}
            for z in db.query(models.PerfSperre).filter_by(user_id=user.id).order_by(models.PerfSperre.jahr).all()
        ],
        # Technisches Protokoll der HUAWEI-Verbindung (models.AppProtokoll); bei fast allen leer
        "diagnostic_log": [
            {"at": z.at.isoformat(), "source": z.quelle, "app_version": z.app_version, "text": z.text}
            for z in db.query(models.AppProtokoll).filter_by(user_id=user.id).order_by(models.AppProtokoll.id).all()
        ],
    }


@router.delete("/me")
def delete_me(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """DSGVO: eigenes Konto + ALLE Daten unwiderruflich löschen.

    Die Arbeit macht `app.loeschung.konto_loeschen` — hier stand bis zum 19.09.2026 eine von
    Hand gefuehrte Liste von acht Tabellen, waehrend 44 Fremdschluessel auf `users` zeigen.
    Jede Loeschung eines Kontos mit Chat-Verlauf endete deshalb in HTTP 500, und weil die
    Rohdaten schon VOR dem Commit von der Platte flogen, blieb ein halb geloeschtes Konto
    zurueck. Begruendung und die beiden Regeln stehen im Kopf von `loeschung.py`.
    """
    bilanz = loeschung.konto_loeschen(db, user)
    log.info("Konto geloescht: u%s — %s", user.id, bilanz)
    return {"ok": True}


@router.post("/forgot-password")
def forgot_password(
    body: ForgotIn, db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(5, 900, "forgot")),
) -> dict:
    """Reset-Link per E-Mail anfordern. Antwortet IMMER ok (kein Konto-Enumeration)."""
    user = db.query(models.User).filter_by(email=body.email.lower()).first()
    if user and not user.blocked:
        token = new_token(32)
        db.add(models.PasswordReset(
            user_id=user.id, token=token_hash(token),   # nur der Hash in der DB (S-016)
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=RESET_TTL_MIN)))
        db.commit()
        link = f"{get_settings().base_url}/reset?token={token}"
        send_email(
            user.email, "Passwort zurücksetzen — Pumpfoil",
            f"Hallo,\n\nsetze dein Passwort über diesen Link (gültig {RESET_TTL_MIN} min):\n\n{link}\n\n"
            "Wenn du das nicht warst, ignoriere diese E-Mail.\n")
    return {"ok": True}


@router.post("/reset-password", response_model=TokenOut)
def reset_password(
    body: ResetIn, db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 900, "reset")),
) -> TokenOut:
    """Passwort per gültigem Token setzen. Token wird verbraucht; direkt eingeloggt."""
    pr = (db.query(models.PasswordReset)
          .filter(models.PasswordReset.token.in_(token_kandidaten(body.token))).first())
    now = datetime.now(timezone.utc)
    exp = pr.expires_at.replace(tzinfo=timezone.utc) if pr and pr.expires_at.tzinfo is None else (pr.expires_at if pr else None)
    if pr is None or pr.used_at is not None or exp < now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Link ungültig oder abgelaufen")
    user = db.get(models.User, pr.user_id)
    if user is None or user.blocked:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Konto nicht verfügbar")
    user.password_hash = hash_password(body.new_password)
    pr.used_at = now
    try:  # Federation: Einladungs-Link eines REST-Fahrers macht ihn zum eigenen Konto
        from ..federation.rest_konto import beim_passwort_setzen
        beim_passwort_setzen(db, user, pr)
    except ImportError:
        pass
    # Wer sein Passwort zuruecksetzt, vermutet oft einen Fremden im Konto: alle Sitzungen, die
    # uebrigen Reset-Links und Agenten-Zugaenge beenden (Security-Review 29.10.2026, app/sitzungen.py).
    frisch = sitzungen.alle_beenden(db, user)
    db.commit()
    return TokenOut(access_token=frisch)


@router.patch("/me/password")
@router.put("/me/password")  # PUT-Alias: native Clients (HttpURLConnection) koennen kein PATCH
def change_password(
    body: PasswordChangeIn, response: Response, user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Self-Service: eigenes Passwort ändern (aktuelles Passwort zur Bestätigung).

    Beendet alle ANDEREN Anmeldungen (Security-Review 29.10.2026). Dieses Geraet bleibt angemeldet:
    das frische Token kommt in `X-Refresh-Token`, das alle Clients (PWA, Android, iOS) schon bei jeder
    Antwort uebernehmen — auch die bereits veroeffentlichten Apps, ohne neue Version."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Aktuelles Passwort falsch")
    user.password_hash = hash_password(body.new_password)
    response.headers["X-Refresh-Token"] = sitzungen.alle_beenden(db, user)
    db.commit()
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)) -> dict:
    """„Ueberall abmelden": alle anderen Geraete und Agenten-Zugaenge (MCP) melden sich ab, dieses
    bleibt angemeldet (frisches Token in `X-Refresh-Token` und im Body). Gekoppelte Uhren bleiben."""
    frisch = sitzungen.alle_beenden(db, user)
    db.commit()
    response.headers["X-Refresh-Token"] = frisch
    return {"ok": True, "access_token": frisch}


@router.post("/me/avatar", response_model=ProfileOut)
async def upload_avatar(
    file: UploadFile = File(...), user: models.User = Depends(current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    from ..media import ImageError, delete_media, save_image

    from ..media import MAX_UPLOAD_BYTES
    raw = await file.read(MAX_UPLOAD_BYTES + 1)  # nie mehr als die Grenze + 1 Byte in den Speicher (Security-Review 29.10.2026)
    try:
        url = save_image(raw, subdir="avatars", max_dim=256, square=True)
    except ImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    delete_media(user.avatar_url)  # altes Bild aufräumen
    user.avatar_url = url
    db.commit()
    db.refresh(user)
    return ProfileOut(id=user.id, email=user.email, display_name=user.display_name, avatar_url=user.avatar_url, is_admin=user.is_admin, language=user.language or "en", beta=True, foil_sensitivity=(user.foil_sensitivity or "normal"), pump_unit=(user.pump_unit or "hz"), show_online=(user.show_online is not False), social_allowed=(user.social_allowed is not False),
                      **_profile_hinweise(db, user.id, user))


@router.delete("/me/avatar", response_model=ProfileOut)
def delete_avatar(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> ProfileOut:
    """Eigenes Profilbild entfernen (06.12.2026, Jan: „profilbilder muss man loeschen koennen" — bisher nur ersetzen).
    Wie beim Ersetzen wird die alte Datei aufgeraeumt; danach zeigen alle Clients die Initialen. Wiederholbar."""
    from ..media import delete_media
    if user.avatar_url:
        delete_media(user.avatar_url)
        user.avatar_url = None
        db.commit()
        db.refresh(user)
    return ProfileOut(id=user.id, email=user.email, display_name=user.display_name, avatar_url=user.avatar_url, is_admin=user.is_admin, language=user.language or "en", beta=True, foil_sensitivity=(user.foil_sensitivity or "normal"), pump_unit=(user.pump_unit or "hz"), show_online=(user.show_online is not False), social_allowed=(user.social_allowed is not False),
                      **_profile_hinweise(db, user.id, user))


# Eigener Router nur wegen der Route-Klasse: sie haelt die Anmeldeversuche der Store-Testkonten fest (app/protokoll.py).
_anmelde_router = APIRouter(route_class=AnmeldeRoute)


@_anmelde_router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn, background: BackgroundTasks, db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 300, "login")),
) -> TokenOut:
    # Je KONTO hoechstens 30 Fehlversuche in 15 min (Security-Review 29.10.2026): das IP-Limit oben allein
    # liess verteilte Versuche (viele IPs/IPv6) unbegrenzt zu. Gezaehlt werden nur Fehlschlaege.
    mail = body.email.lower()
    fehlversuche_pruefen(db, f"login-mail:{mail}", 30, 900,
                         "Zu viele Versuche. Bitte kurz warten und erneut versuchen.")
    user = db.query(models.User).filter_by(email=mail).first()
    # Unbekannte E-Mail: trotzdem einen Hash rechnen, sonst verraet die Antwortzeit, ob es das Konto gibt.
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
    if user is None or not verify_password(body.password, user.password_hash):
        fehlversuch_merken(db, f"login-mail:{mail}")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    if needs_rehash(user.password_hash):     # alte Hashes mit weniger Runden beim Anmelden auffrischen
        user.password_hash = hash_password(body.password)
        db.commit()
    if user.blocked:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Konto gesperrt")
    from .. import nurlesen
    if nurlesen.AKTIV:                       # lesende Kopie: nur Admins, und nichts nebenher abrufen
        if not user.is_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Read-only copy: only admins can sign in here.")
        return TokenOut(access_token=create_access_token(user.id))
    # Verknuepfte Konten beim Anmelden mitnehmen (Jan, 06.09.). Im Hintergrund: die Anmeldung
    # darf davon weder zeitlich noch bei einer Stoerung des Anbieters etwas merken. `fuer_nutzer`
    # ueberspringt alles, was in den letzten 20 Stunden schon lief, und wirft nie.
    background.add_task(kontensync.fuer_nutzer, user.id)
    return TokenOut(access_token=create_access_token(user.id))


router.include_router(_anmelde_router)
