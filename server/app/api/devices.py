"""Pairing-Code-Workflow: Website generiert Code, Uhr löst ihn gegen Device-Token ein."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone

from fastapi.responses import PlainTextResponse
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, text as sa_text
from sqlalchemy.orm import Session

from .. import models
from .appmeta import _APP_META
from ..config import get_settings
from ..db import get_db
from ..naming import geraete_label
from ..ratelimit import enforce_user_tiers, rate_limit
from ..schemas import (
    DeviceTokenOut,
    PairClaimIn,
    PairIn,
    PairingCodeOut,
    PairInitOut,
    PairPollOut,
)
from ..security import new_pairing_code, new_token, token_hash, token_kandidaten
from .deps import current_device, current_user

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/devices", tags=["devices"])

PAIRING_TTL_MIN = 15

# Speicherarme Uhren, die bei voller Accel-Rate (25 Hz) die Aufnahme abbrechen/abstürzen
# -> serverseitig auf 'lite' kappen. FR55 belegt (Nutzer-Meldung); Vorgänger der Reihe vermutlich auch.
_LOW_ACCEL_MODEL_HINTS = ("Forerunner® 55", "Forerunner® 45", "Forerunner® 35", "Forerunner® 30", "Forerunner® 25")

# Gezielt per PART-NUMMER (nicht Namens-Substring, der würde Plus/5S/5X mitfangen): die
# Basis-fēnix 5 / quatix 5 (128-KB-Klasse wie FR55) — B2697 + B2796. Absturz belegt: Nutzer-Meldung
# (fēnix 5, IQ!-Logo bei 25 Hz, 2026-07-19). Die fēnix 5 PLUS (B3089/B3110) ist leistungsfähiger
# und läuft mit 25 Hz sauber (Session A) -> bewusst NICHT gekappt. 5S/5X: bis Beleg offen. (Fall 2026-07-19-e)
_LOW_ACCEL_PARTS = frozenset({"006-B2697-00", "006-B2796-00"})


def _is_low_accel_model(part_number: str | None) -> bool:
    if not part_number:
        return False
    if part_number in _LOW_ACCEL_PARTS:
        return True
    m = _partmap().get(part_number)
    name = (m or {}).get("name", "")
    return any(h in name for h in _LOW_ACCEL_MODEL_HINTS)


def _norm_modell(text: str | None) -> str:
    """Modellnamen vergleichbar machen: ohne ®/™, ohne Mehrfach-Leerzeichen, klein."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.replace("\u00ae", "").replace("\u2122", "")).strip().lower()


_LOW_ACCEL_LABELS = frozenset(_norm_modell(h) for h in _LOW_ACCEL_MODEL_HINTS)


def _is_low_accel_label(label: str | None) -> bool:
    """Speicherarme Uhr schon am LABEL erkennen — beim Pairing gibt es noch keine Part-Number."""
    n = _norm_modell(label)
    return bool(n) and any(h in n for h in _LOW_ACCEL_LABELS)


def _gps_only_wenn_speicherarm(db: Session, device: models.DeviceToken) -> bool:
    """Frisch verknuepfte speicherarme Uhr (FR55 & Co.) startet auf GPS-only. -> geaendert?

    WARUM NICHT NUR 'lite' (Jan, 22.09.2026): die Kappung `full -> lite` in
    `_effective_record_mode` halbiert die Rate, aber die Uhr haelt auch 10 Hz nicht durch. An
    Fahrer A (Forerunner 55) nachgemessen: getaggt 10 Hz, GEMESSEN 1,6-2,5 Hz. Damit faellt (Fall 2026-09-22-g)
    jede Aufnahme unter das 15-Hz-Tor und wird ohnehin als `gps_only` ausgewertet — die Uhr
    sammelt also Daten, die niemand benutzt, und bezahlt sie mit vollem Puffer (viermal
    gemeldet) und einem Absturz mitten in der Aufnahme. GPS-only kostet nichts und rettet die
    Aufnahme.

    NUR BEIM VERKNUEPFEN, nicht rueckwirkend: eine Uhr, die schon aufgenommen hat, gehoert dem
    Nutzer — wer 'full' bewusst eingestellt hat, behaelt es. Deshalb die drei Bedingungen unten.
    Aendern kann es jeder hinterher selbst (`PUT /api/devices/<id>/record-mode`).
    """
    if device.record_mode is not None:
        return False
    if not (_is_low_accel_model(device.part_number) or _is_low_accel_label(device.label)):
        return False
    schon_gefahren = (db.query(models.Session.id)
                      .filter(models.Session.device_id == device.id).first() is not None)
    if schon_gefahren:
        return False
    device.record_mode = "gps"
    return True


def _hide_replaced_siblings(db: Session, device: models.DeviceToken) -> int:
    """Beim Pairing ersetzte Eintraege DESSELBEN Geraets ausblenden (nicht loeschen).

    Warum es das braucht: das Einloesen eines Pairing-Codes legt immer eine NEUE Zeile an — die
    Part-Number kennt der Server dort noch nicht (`PairIn` hat nur Code + Label). Wer seine Uhr
    mehrfach neu koppelt, sammelt also Zeilen, und loeschen darf man sie nicht: an ihnen haengen
    Sessions, die ihre Geraete-Zuordnung behalten muessen (Plattform-Statistiken). Gemeldet von
    zwei Nutzern (07.08. und 11.08.), einer hatte 5 Eintraege fuer EINE Instinct 2.

    Ausgeblendet wird nur der EINDEUTIGE Fall: gleicher Nutzer, gleiche Part-Number, und der alte
    Eintrag wurde seit dem Pairing DIESES Eintrags nicht mehr gesehen. Damit kann der alte Token
    ohnehin nicht mehr benutzt werden (eine Uhr haelt genau einen), waehrend zwei baugleiche Uhren
    im Wechselbetrieb geschuetzt bleiben: die zweite meldet sich nach dem Pairing der ersten weiter
    und faellt aus der Bedingung. Im Bestand am 12.08. betraf das 21 Zeilen bei 9 Nutzern — und
    genau ein aktiv genutzter Eintrag blieb dadurch korrekt stehen.

    Ausblenden ist reversibel (POST /hide?hidden=false) und aendert nichts an der Funktion.
    """
    if not device.part_number or device.created_at is None:
        return 0
    res = db.execute(sa_text(
        "UPDATE device_tokens SET hidden_at = now()"
        " WHERE user_id = :u AND part_number = :pn AND id <> :id"
        "   AND hidden_at IS NULL"
        "   AND (last_seen_at IS NULL OR last_seen_at <= :seit)"),
        {"u": device.user_id, "pn": device.part_number, "id": device.id, "seit": device.created_at})
    if res.rowcount:
        db.commit()
    return int(res.rowcount or 0)


# Ab dieser Uhr-Version gilt die 25-Hz-Kappung NICHT mehr (Jan, 09.10.2026: „mach es das es halt
# funktioniert mit der Profileinstellung"). Zwei Gruende: (1) die Kappung war kaputt — die FR55 kennt
# 10 Hz nicht und lieferte bei angeforderten 10 nur ~2,5 Hz (jede FR55-Session seit Juli ohne Pumps;
# bei 25 angefordert: echte 25,0 Hz, 7 von 7 mit Pumps). 1.0.92 laesst den Sensor immer mit 25 Hz
# laufen und duennt fuer „Sparsam" selbst auf 10 aus. (2) Die Abstuerze, gegen die gekappt wurde, waren
# der VOLLE OBJECT STORE, nicht der RAM — so steht es seit dem FR55-Debugging vom 27.06.2026 fest
# („IQ!"-Crash beim Aufnahme-Start = voller CIQ-Object-Store); die fenix 5 (19.07.) laeuft bei 180 KB nach
# ~14 min mit 25 Hz voll, und vor 1.0.74 beendete ein voller Store die App. 1.0.92 schaltet unter 100 KB
# frei selbst auf nur GPS um. Fuer die fenix 5 belegt das erst ein langer Testlauf.
KAPPUNG_BIS_VERSION = "1.0.92"


def _kappung(device: models.DeviceToken) -> bool:
    """Wird 'full' fuer diese Uhr auf 'lite' gekappt? Nur noch fuer alte Uhr-Versionen."""
    if not _is_low_accel_model(device.part_number):
        return False
    v = getattr(device, "app_version", None)
    return not v or _version_lt(v, KAPPUNG_BIS_VERSION)


UHRBILD_VERSION = 2   # hochzaehlen, wenn Bilder ersetzt werden (/media wird 90 Tage immutable gecacht)


def _uhrbild_url(model_id: str | None) -> str | None:
    if not model_id or not re.fullmatch(r"[a-z0-9]+", model_id):
        return None
    from ..config import get_settings
    if not (get_settings().media_dir / "uhrbilder" / f"{model_id}.webp").is_file():
        return None
    return f"/media/uhrbilder/{model_id}.webp?v={UHRBILD_VERSION}"


def _effective_record_mode(device: models.DeviceToken, settings: dict) -> str:
    """Wirksamer Aufzeichnungsmodus einer Uhr: Geräte-Override (device.record_mode)
    vor User-Default; danach FR55-Kappung full->lite (nur alte Uhr-Versionen, s. _kappung)."""
    dev = device.record_mode if device.record_mode in ("full", "lite", "gps") else None
    base = dev or settings.get("record_mode", "full")
    if base == "full" and _kappung(device):
        return "lite"
    return base


GNSS_MODES = ("best", "l1", "two", "gps")


def _effective_gnss_mode(device: models.DeviceToken, settings: dict) -> str:
    """Wirksame GNSS-Stufe einer Uhr: Geräte-Override vor User-Default, sonst "best".

    "best" ist das Verhalten seit 1.0.75 (beste vom Gerät unterstützte Stufe). Die Abstufungen
    darunter sparen Akku, indem sie weniger Satellitensysteme/Bänder anfordern — was das kostet,
    entscheidet der Besitzer je Uhr, nicht wir für alle. Uhren vor 1.0.77 ignorieren den Wert.
    """
    dev = device.gnss_mode if device.gnss_mode in GNSS_MODES else None
    base = dev or settings.get("gnss_mode", "best")
    return base if base in GNSS_MODES else "best"


WATER_LOCK_MODES = ("auto", "on", "off")

# --- Wake-up-Beschleunigungssensor auf Wear OS ------------------------------------------------
#
# "on"  = die Uhr fordert die WAKE-UP-Variante an (`getDefaultSensor(type, wakeUp = true)`).
# "off" = wie bisher, also die Non-wake-up-Variante.
#
# WARUM ES DEN SCHALTER GIBT (Jan, 24.09.2026): „dann aber ein/ausschaltbar, damit wir das vom
# server aus steuern koennen falls dann lauter meldungen kommen das die batterie zu schnell leer
# geht." Ein Wake-up-Sensor weckt den Prozessor, um seine Werte loszuwerden — das kostet Strom,
# und wie viel, weiss man erst im Feld.
#
# WARUM ES DAS PROBLEM UEBERHAUPT GIBT: die Non-wake-up-Variante legt ihre Werte waehrend des
# Suspend in einen Hardware-FIFO, und der ist laut Android-Sensor-Spezifikation ein RINGPUFFER —
# „the older events are lost; the oldest data is dropped to accommodate the latest data". Die
# Aufnahme laeuft also weiter und verliert trotzdem Samples, phasenweise. Belegt an 7 von 121
# Wear-Sessions (24.09.), die schlimmste mit 4,9 statt 25 Hz. Die Wake-up-Variante weckt den
# Prozessor stattdessen: „no event shall be dropped or lost".
# Quellen: source.android.com/docs/core/interaction/sensors/suspend-mode und /batching.
#
# DREI EBENEN wie bei der Wassersperre: Geraete-Override (`device_tokens.accel_wakeup`, im Profil
# je Uhr umschaltbar) vor Konto-Einstellung (`settings_json.accel_wakeup`) vor dem STANDARD unten.
# Der Standard ist der globale Hebel — umstellen, Server neu starten, gilt fuer alle, die nichts
# eigenes gesetzt haben. Kein Uhr-Update noetig.
# Je Uhr einstellbar (Jan, 25.09.2026), damit Fahrer es zu Hause selbst ausprobieren und
# zurueckstellen koennen — die Einfuehrung lebt von Freiwilligen.
ACCEL_WAKEUP_MODES = ("on", "off")
# STUFENWEISE EINFUEHRUNG (Jan, 25.09.2026, vor Wear 1.2.33): der Standard steht erst auf "off",
# eingeschaltet wird nur fuer eine kleine Testgruppe ueber die Konto-Einstellung
# (`settings_json.accel_wakeup = "on"`). Niemand weiss vorher, was der Sensor auf welcher Uhr an
# Akku kostet, und ob eine Uhr eine fehlerhafte Wake-up-Variante hat. Sieht die gemessene Rate der
# Gruppe gut aus und meldet keiner einen leeren Akku: Standard auf "on", Server neu starten.
# Die Uhr nimmt die Wake-up-Variante NUR auf ausdrueckliches "on" (RecorderService.accelSensor);
# ohne Abgleich bleibt sie bei der alten Variante.
ACCEL_WAKEUP_DEFAULT = "off"

# Messweg nach Doku ab Wear 1.2.40 (07.10.2026): Wake-up-Beschleunigung MIT Hardware-Batching und GPS
# aus der Health-Services-Uebung. Beides ist der von Android/Google vorgesehene Weg, also Standard
# "on"; die Schalter sind NOTBREMSEN, falls eine Uhr damit Aerger macht. Der alte `accelWakeup` gilt
# fuer 1.2.40 nicht mehr (Wake-up OHNE Batching wuergte das GPS ab, Fahrer A/Fahrer B) und bleibt nur fuer (Fall 2026-10-07-g)
# aeltere Apps stehen.
# Zepp: Chunks je Upload-Anfrage ueber den Sammel-Endpunkt (/ingest/session/{uuid}/chunks, max 30). Befund 24.11.2026
# (Active 2): die App starb nach ~330 Einzel-Anfragen (Leck je BLE-Anfrage in Zepp/zml vermutet), 26 min Aufnahme
# = 1330 Anfragen bei ~1/s. 1 = alter Weg (ein Chunk je Anfrage). Nur Zepp bekommt den Schluessel.
# STANDARD 5, NICHT 25 (25.11.2026, T-Rex 3 Pro, 1.0.18): mit 25er-Gruppen (~25 KB Base64 je Anfrage) brach der
# Upload auf der echten Uhr mit „Error: out of memory" ab, bei jedem App-Start an derselben Gruppe, einmal mit
# Uhr-Neustart. Mit 5 liefen alle drei wartenden Aufnahmen in 18 s durch. Der Simulator hatte 25 klaglos geschafft.
ZEPP_UPLOAD_SAMMEL = max(1, min(30, int(os.environ.get("ZEPP_UPLOAD_SAMMEL", "5") or 5)))
ACCEL_BATCH_DEFAULT = os.environ.get("WEAR_ACCEL_BATCH", "on")
GPS_HS_DEFAULT = os.environ.get("WEAR_GPS_HS", "on")
# Display waehrend der Aufnahme anlassen (Wear ab 1.2.54, 15.12.2026): "auto" = erst, wenn der Accel-Waechter
# einmal eingreifen musste (Uhren mit Zweit-Prozessor pausieren den Sensor bei Display aus; alle anderen nie),
# "on" = von Anfang an, "off" = nie (Notbremse), "wecken" (ab 1.2.55) = wie auto, und geht die Uhr ins Ambient, wird der
# Bildschirm sofort wieder geweckt (Rueckfall fuer OPPO Watch X2, Feldtest 18.12.). Aeltere Fassungen ignorieren Unbekanntes.
DISPLAY_AN_DEFAULT = os.environ.get("WEAR_DISPLAY_AN", "auto")
# Uhren, die bei "auto" gleich "wecken" bekommen (23.12.2026): OPPO Watch X2 (OWWE251) und OnePlus Watch 3 (OPWWE251) halten den
# Accel im Ambient an. 1.2.55 mit "auto": 34 % / 23 % Accel; in der ersten Aufnahme 246 s Ambient bei 244 s Sensor-Stille.
# Mit 1.2.49 kam dieselbe Uhr auf ueber 80 %, als der Fahrer das Display von Hand wach hielt. Kostet dort Akku, sonst niemanden.
DISPLAY_WECKEN_MODELLE = ("OWWE251", "OPWWE251")


def _display_an(device: models.DeviceToken | None) -> str:
    """Bildschirm-Verhalten waehrend der Aufnahme (nur Wear): Server-Standard, bei "auto" je Modell."""
    modus = DISPLAY_AN_DEFAULT if DISPLAY_AN_DEFAULT in ("auto", "on", "off", "wecken") else "auto"
    modell = (getattr(device, "label", None) or "").upper()
    return "wecken" if modus == "auto" and modell.startswith(DISPLAY_WECKEN_MODELLE) else modus


def _accel_wakeup_standard(settings: dict) -> str:
    """Was ohne Geraete-Override gilt: Konto-Einstellung, sonst der globale Standard."""
    base = settings.get("accel_wakeup", ACCEL_WAKEUP_DEFAULT)
    return base if base in ACCEL_WAKEUP_MODES else ACCEL_WAKEUP_DEFAULT


def _effective_accel_wakeup(device: models.DeviceToken | None, settings: dict) -> str:
    """Wake-up-Sensor fuer diese Uhr: Geraete-Override, sonst Konto-Einstellung, sonst Standard."""
    dev = getattr(device, "accel_wakeup", None)
    return dev if dev in ACCEL_WAKEUP_MODES else _accel_wakeup_standard(settings)



def _effective_water_lock(device: models.DeviceToken, settings: dict) -> str:
    """Wassersperre dieser Uhr: Geraete-Override vor Nutzer-Default, sonst "auto".

    Beim Pumpen schlaegt dauernd Wasser aufs Display und loest Aktionen aus (gemeldet 27.07. und
    04.09.). Wie eine Uhr das loest, ist Sache der Uhr: die Apple Watch kann Apples eigene
    Wassersperre anfordern (systemweit, Krone gibt frei), auf Wear OS und Zepp legen wir ein
    eigenes Schild ueber unsere Oberflaeche. Garmin braucht nichts — unser Aufnahme-Bildschirm
    hat dort gar keine Tipp-Behandlung.

    DIE DREI WERTE, und was sie fuer den Nutzer bedeuten (Jan, 15.09.: „mach per Default das
    Verhalten unveraendert fuer alle Nutzer"):

      "off"   gar keine Sperre, auch kein Knopf.
      "auto"  SO WIE BISHER AUF DIESER PLATTFORM — der Default, und er aendert fuer niemanden
              etwas. Auf Zepp heisst das: automatisch sperren, aber nur ab drei Tasten (auf
              einer Uhr mit zweien kaeme man nicht mehr heraus) — das laeuft dort seit Juli.
              Auf Apple Watch und Wear OS heisst es: die Uhr BIETET die Sperre an, schaltet sie
              aber NICHT von selbst ein. Niemand bekommt seine Uhr ungefragt gesperrt.
      "on"    beim Start der Aufnahme automatisch sperren.

    Wer es anders will, findet es im Profil oder fragt im Chat. Je GERAET, nicht je Nutzer: es
    ist eine Eigenschaft der Uhr, keine Bediengewohnheit des Menschen (anders als `stop_mode`).
    """
    dev = device.water_lock if device.water_lock in WATER_LOCK_MODES else None
    base = dev or settings.get("water_lock", "auto")
    return base if base in WATER_LOCK_MODES else "auto"


def _plat_fuer_hinweis(p: str | None, device: models.DeviceToken) -> str:
    """Plattform, deren Store-Version der Uhr als Update-Hinweis vorgehalten wird.

    BEWUSST STRENGER als `plat` weiter unten: `plat` faellt auf "garmin" zurueck, damit die
    Layout-/Speicher-Gates einen definierten Zustand haben. Fuer den Update-Hinweis waere derselbe
    Rueckfall falsch — eine Uhr ohne hinterlegte Plattform bekaeme die Garmin-Version vorgehalten
    und wuerde bei einem Garmin-Release zum Update aufgefordert, obwohl fuer sie gar keins vorliegt.
    Vorgabe Jan (18.08.): "ein garmin update darf nicht auf zepp oder apple die Meldung ausloesen".

    Warum es den Rueckfall trotzdem braucht: **nur die Garmin-App schickt kein `p=`** (geprueft
    18.08. — Wear, Apple und Zepp senden alle drei ihre Plattform mit). Garmin ist aber eindeutig an
    der PART-NUMBER erkennbar, die ausschliesslich Connect IQ liefert. Damit bleibt der Hinweis fuer
    alte Garmin-Tokens ohne `platform` erhalten, ohne je eine fremde Plattform zu treffen.
    (Zepp schickt seinen Modellnamen ebenfalls in `pn`, sendet aber `p=zepp` — `p` gewinnt.)

    Bleibt alles unbekannt: LEERER String -> kein Hinweis. Das ist der dokumentierte sichere
    Standard, kein Notbehelf.
    """
    plat = p or device.platform
    if plat:
        return _HINWEIS_SCHLUESSEL.get(plat, plat)
    return "garmin" if device.part_number else ""


# Plattform der Uhr -> Schluessel in `appmeta._APP_META`, wo beide verschieden heissen. Die
# HUAWEI WATCH 5 meldet sich als `p=huawei` (so steckt es in der eingereichten 1.0.2), ihre
# Store-Version steht seit 13.10.2026 unter "huawei-watch5" (drei Huawei-Linien, je eigene Nummer).
_HINWEIS_SCHLUESSEL = {"huawei": "huawei-watch5"}


def sportarten_fuer_uhr(db: Session, user_id: int, settings: dict) -> list[dict]:
    """Auswahlliste fuer die Uhr: Standard-Sportart zuerst, dann die im Profil gewaehlten
    („my_sports"), ohne Auswahl die im letzten Jahr gefahrenen (haeufigste zuerst), hoechstens 6 — eine lange Liste ist auf der Uhr muehsam. Englische
    Namen; uebersetzt wird auf der Uhr nicht (Platz), die Namen sind kurz."""
    from datetime import timedelta
    from sqlalchemy import func as _f
    from .sessions import SPORTS
    from ..sportarten import UHR_NAMEN as namen   # seit 25.10.2026 aus der EINEN Liste (data/sportarten.json, `uhr`)
    std = settings.get("default_sport_class") or "pumpfoil"
    eigene = [x for x in (settings.get("my_sports") or []) if isinstance(x, str)]
    if eigene:
        # Im Profil gewaehlt („Meine Sportarten"): Standard zuerst, dann die gewaehlten.
        # Alphabetisch nach Namen, Standard zuerst (Jan, 25.10.2026: „sportartenliste immer alphabetisch").
        ids = [std] + sorted((x for x in eigene if x != std and x in namen), key=lambda x: namen[x].lower())
        return [{"id": i, "name": namen.get(i, i)} for i in ids[:6] if i in SPORTS]
    seit = datetime.now(timezone.utc) - timedelta(days=365)
    rows = (db.query(models.Session.sport_class, _f.count())
            .filter(models.Session.user_id == user_id, models.Session.deleted.isnot(True),
                    models.Session.started_at >= seit)
            .group_by(models.Session.sport_class).order_by(_f.count().desc()).all())
    # die 5 haeufigsten des letzten Jahres (Auswahl nach Haeufigkeit), angezeigt alphabetisch hinter dem Standard
    haeufig = [sc for sc, _n in rows if sc and sc != std and sc in namen and sc in SPORTS][:5]
    ids = [std] + sorted(haeufig, key=lambda x: namen[x].lower())
    return [{"id": i, "name": namen.get(i, i)} for i in ids[:6] if i in SPORTS]


@router.get("/config")
def device_config(
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
    v: str | None = Query(None),   # gemeldete App-Version der Uhr
    p: str | None = Query(None),   # Plattform: garmin | wear | apple
    pn: str | None = Query(None),  # Geräte-Part-Number (Garmin) -> später Modell-Zuordnung
    canary: int | None = Query(None),  # 1 = letzte Session mit dynamischem Layout ist abgestürzt
    lay: int | None = Query(None),  # 1 = der Nutzer hat eigene Layouts AUF DER UHR eingeschaltet
    sf: int | None = Query(None),   # 1 = ein Storage-Write der Uhr ist gescheitert (Store voll)
    kb: int | None = Query(None),   # dabei gepuffertes Volumen in KB (Schaetzung der Uhr)
    crash: int | None = Query(None),  # Lauf-Canary: Phase, in der der letzte App-Lauf starb (1-4)
    mem: int | None = Query(None, ge=0),      # Spitzen-Speicherverbrauch der App in KB
    memtot: int | None = Query(None, ge=0),   # Systemspeicher der Uhr in KB (Modell-Konstante)
    sp: int | None = Query(None),   # 1 = die Uhr kann eine Sportart waehlen -> Liste mitliefern; 2 = dazu Sensoren je Sportart
    minimal: int | None = Query(None, alias="min"),   # 1 = Garmin-Minimal-Recorder (96 KB), s. MINIMAL_KEYS
    fb: int | None = Query(None),   # 1 = die Uhr kann Ersatz-Server (nur Federation-Fork: federation/ausweich.config_feld)
) -> dict:
    """Konfiguration für die Uhr-App (per Device-Token). Liefert die auf der Website
    konfigurierten Ansichten + die Farb-Option. Die Uhr lädt das beim App-Start und
    meldet dabei ihre Version (v) + Plattform (p) + Part-Number (pn) -> Update-Hinweis."""
    dirty = False
    if v is not None and v != "":
        device.app_version = v[:20]; dirty = True
    if p is not None and p != "":
        device.platform = p[:16]; dirty = True
    if pn is not None and pn != "":
        device.part_number = pn[:32]; dirty = True
        # Label aus der PART-NUMBER setzen, sobald sie auf ein Modell auflöst — sie kommt von der
        # HARDWARE und sticht damit jedes Label, das beim Pairing gesetzt wurde.
        #
        # Bis 20.09.2026 wurde nur ein GENERISCHES Label ersetzt („Garmin", „Wear", …); ein echter
        # Modellname blieb stehen, auch wenn die Part-Number widersprach. Gesetzt wird das Label in
        # `pair_claim` aus `p.label or body.label or "Garmin"`, also aus einer ANGABE beim Pairing,
        # nicht aus der Uhr. Gefunden an Jans Token 1062: Label „fēnix® 7X Pro", Part-Number
        # `006-B3888-00` = Instinct 2 — zehn Instinct-Aufnahmen standen dadurch unter fenix, und das
        # geht in die Uhren-Statistik und jede Modell-Auswertung ein.
        #
        # Es gibt KEINEN Weg, eine Uhr umzubenennen, und es soll auch keinen geben (Jan,
        # 20.09.2026) — hier wird also nie etwas überschrieben, was jemand selbst gesetzt hat.
        # Bestehende falsche Etiketten heilen sich beim nächsten Config-Abruf der Uhr selbst.
        model = _partmap().get(pn)
        if model:
            if device.label != model["name"][:120]:
                device.label = model["name"][:120]
        elif not device.label or device.label.lower() in ("garmin", "wear", "apple", "watch", "amazfit", "zepp"):
            if p == "zepp":
                # Zepp liefert keine Part-Number, deshalb schickt die Uhr ab 1.0.5 ihren MODELLNAMEN
                # in `pn` (getDeviceInfo). Ohne das stand bei jedem Amazfit-Gerät nur „Amazfit" —
                # bei einer Fehlermeldung war nicht erkennbar, um welche Uhr es ging. Nur hier als
                # Rückfall: für Garmin bleibt der Partmap-Name die einzige Quelle, damit ein
                # unbekannter Wert nicht als Modellname durchrutscht.
                device.label = pn[:120]
        # Jetzt erst steht fest, WELCHE Uhr das ist: die Part-Number kommt von der Hardware, das
        # Label beim Pairing war nur eine Angabe. Deshalb hier noch einmal — eine frisch
        # verknuepfte speicherarme Uhr bekommt GPS-only, bevor sie das erste Mal aufnimmt.
        if _gps_only_wenn_speicherarm(db, device):
            dirty = True
        _hide_replaced_siblings(db, device)
    # Gattungs-Label auf die GEMELDETE Plattform ziehen. Greift dort, wo es keine Part-Number gibt
    # (Apple, Wear): das Label kommt vom pairenden Client und war bei Apple fest "Garmin".
    # Ein echter Modellname bleibt unberuehrt — `geraete_label` ersetzt nur eine Gattung.
    if p is not None and p != "":
        neu_label = geraete_label(device.label, device.platform)
        if neu_label != device.label:
            device.label = neu_label; dirty = True
    # Canary-Meldung der Uhr: die letzte Aufnahme mit dynamischem Layout ist nicht sauber
    # beendet worden. Zählen (nicht überschreiben) — daraus lernt der Modell-Kill-Switch.
    # Zaehler ATOMAR in SQL hochsetzen, nicht in Python. Mit 4 uvicorn-Workern gehen sonst
    # Meldungen verloren: die Uhr schickt beim Start zwei Abrufe in derselben Sekunde (der
    # Sofortversuch und der regulaere, der das Flag noch mittraegt), beide lesen denselben
    # Ausgangswert und schreiben +1 — gemessen am 10.08. im Emulator: zwei Abrufe, Zaehler 1.
    if canary:
        db.execute(sa_text(
            "UPDATE device_tokens SET layout_canary_count = COALESCE(layout_canary_count,0) + 1,"
            " layout_canary_at = now() WHERE id = :i"), {"i": device.id})
        _absturz_loggen(db, device, "layout")
        db.commit()
        db.refresh(device)
    # Voller Object Store der Uhr. Zaehlen und das GROESSTE gemeldete Volumen behalten: daraus
    # lernen wir, wieviel eine Uhr dieses Modells wirklich puffern kann, statt eine Warnschwelle
    # zu raten. Die Uhr faengt den Fehlschlag seit 1.0.74 ab (vorher starb sie mit „IQ!").
    #
    # ENTPRELLT auf SF_DEBOUNCE_S: ein App-Start schickt zwei Abrufe mit `sf=1` (den Sofortversuch
    # aus _noteStorageFull und den regulaeren, der das Flag noch mittraegt, weil die erste Antwort
    # noch nicht da war). Gezaehlt werden soll das EREIGNIS „Store war voll", nicht der Abruf.
    # Das Volumen wird trotzdem immer mitgenommen — es kostet nichts und kann nur wachsen.
    if sf:
        zaehlt = _neues_ereignis(db, device, "storage_full_at")
        db.execute(sa_text(
            "UPDATE device_tokens SET"
            "   storage_full_count = COALESCE(storage_full_count,0)"
            "     + CASE WHEN storage_full_at IS NULL OR storage_full_at < now() - make_interval(secs => :deb)"
            "            THEN 1 ELSE 0 END,"
            "   storage_full_kb = GREATEST(COALESCE(storage_full_kb,0), :kb),"
            "   storage_full_at = now()"
            " WHERE id = :i"),
            {"i": device.id, "kb": int(kb or 0), "deb": SF_DEBOUNCE_S})
        if zaehlt:
            _absturz_loggen(db, device, "speicher", kb=int(kb or 0))
        db.commit()
        db.refresh(device)
    # Lauf-Canary (Uhr ab 1.0.77): der letzte App-Lauf ist nicht durch `onStop` gegangen. Anders
    # als die beiden Marken oben deckt das JEDEN Absturz ab und gibt es auch im Lite-Build.
    # Gleiche Entprellung wie bei `sf` und aus demselben Grund: ein App-Start schickt zwei
    # Config-Abrufe, die beide dasselbe Flag tragen — gezaehlt werden soll das EREIGNIS.
    # Rein diagnostisch, es haengt keine Abschaltung daran (s. models.py).
    if crash:
        zaehlt = _neues_ereignis(db, device, "crash_at")
        db.execute(sa_text(
            "UPDATE device_tokens SET"
            "   crash_count = COALESCE(crash_count,0)"
            "     + CASE WHEN crash_at IS NULL OR crash_at < now() - make_interval(secs => :deb)"
            "            THEN 1 ELSE 0 END,"
            "   crash_phase = :ph,"
            "   crash_at = now()"
            " WHERE id = :i"),
            {"i": device.id, "ph": max(0, min(int(crash), 9)), "deb": SF_DEBOUNCE_S})
        if zaehlt:
            _absturz_loggen(db, device, "lauf", phase=max(0, min(int(crash), 9)))
        db.commit()
        db.refresh(device)
    # Speicherverbrauch der App (Amazfit ab 1.0.12, s. models.DeviceToken). Der SPITZENWERT
    # waechst nur — wir wollen wissen, wie nah die App je am Limit stand, nicht wie es gerade
    # aussieht. Der Systemspeicher ist eine Modell-Konstante, dort gewinnt der letzte Wert.
    # Nicht entprellt: ein doppelter Abruf meldet denselben Wert und aendert das Maximum nicht.
    if mem or memtot:
        db.execute(sa_text(
            "UPDATE device_tokens SET"
            "   mem_peak_kb = GREATEST(COALESCE(mem_peak_kb,0), :mp),"
            "   mem_total_kb = CASE WHEN :mt > 0 THEN :mt ELSE COALESCE(mem_total_kb,0) END"
            " WHERE id = :i"),
            {"i": device.id, "mp": max(0, min(int(mem or 0), 1_000_000)),
             "mt": max(0, min(int(memtot or 0), 1_000_000))})
        db.commit()
        db.refresh(device)
    if dirty:
        db.commit()
    user = db.get(models.User, device.user_id)
    settings = json.loads(user.settings_json) if user and user.settings_json else {}

    # Foil-Auswahl für die Uhr: je hinterlegtem Foil die aus Foil+Gewicht abgeleiteten
    # Auto-Alarm-Schwellen (Min = Min-Viable, Max = Optimal-Speed). Der Nutzer wählt
    # beim Start das heutige Foil; ein manuell gesetzter Alarm hat Vorrang (s. Uhr-Logik).
    foils_out = _foil_alarm_list(db, settings)

    # Dynamische Layouts: nur wenn Gerät stark genug UND Modell unauffällig UND Nutzer es
    # nicht abgeschaltet hat. Sonst kommt der Block gar nicht mit (alte Clients ignorieren
    # ihn ohnehin, aber so bleibt die Payload klein und der Object Store der Uhr frei).
    cat = _catalog_entry(pn or device.part_number)
    # Plattform der anfragenden Uhr. Das Speicher-Gate unten stammt aus der Connect-IQ-Welt
    # (96-512 KB RAM, Katalog nach Part-Number) und ergibt NUR dort Sinn. Für wear/apple/zepp gibt es
    # keine Part-Number, also war `cat` None, `mem` 0 und damit `layout_capable` immer False: der
    # Layout-Block wurde an diese Uhren NIE ausgeliefert, egal was der Client kann. Solange nur
    # Garmin einen Renderer hatte, fiel das nicht auf.
    plat = (p or device.platform or "garmin")
    is_garmin = plat == "garmin"
    # „Hat der Nutzer den Schalter selbst angefasst?" — steht der Key im GESPEICHERTEN JSON
    # (nicht bloß im DEFAULTS-Merge), war es eine bewusste Entscheidung und sticht eine
    # Modell-Voreinstellung auf „aus".
    stored = json.loads(user.settings_json) if (user and user.settings_json) else {}
    user_opted_in = "layouts_enabled" in stored and bool(stored.get("layouts_enabled"))
    layouts_on = (
        bool(settings.get("layouts_enabled", True))
        # Speicher-/Modell-/Canary-Gates sind Garmin-spezifisch (s. Kommentar an `plat`): auf den
        # anderen Plattformen entscheidet allein der Profil-Schalter.
        and ((cat or {}).get("mem", 0) >= LAYOUT_MIN_MEMORY or not is_garmin)
        # Selbstheilung PRO UHR — aber erst bei WIEDERHOLUNG (s. CANARY_BLOCK_AT). Ein einzelner
        # Absturz ist auf der Uhr selbst schon abgefangen (sie fährt die betroffene Sitzung
        # statisch); ihn hier dauerhaft zu sperren, machte aus der Selbstheilung ein Standverbot,
        # das nur ein manueller Reset im Profil aufhebt. Genau darin lief Jan fest: Uhr meldet den
        # Absturz -> Zähler zurück auf 1 -> Server liefert nie wieder Layouts.
        and (int(device.layout_canary_count or 0) < CANARY_BLOCK_AT or user_opted_in or not is_garmin)
        # ... aber ab CANARY_HARD_BLOCK_AT ist Schluss, auch fuer Opt-in-Nutzer: haeufen sich die
        # Meldungen, ist die App womoeglich schon beim Start unbedienbar und der Schalter an der
        # Uhr unerreichbar. Zuruecksetzen geht dann nur noch im Profil.
        and (int(device.layout_canary_count or 0) < CANARY_HARD_BLOCK_AT or not is_garmin)
        and (_model_layouts_allowed(db, _model_id(pn or device.part_number), user_opted_in) or not is_garmin)
    )
    # Ausgeliefert wird das Layout-Paket, sobald die Uhr GENUG SPEICHER hat — unabhängig davon, ob
    # unsere Empfehlung „an" lautet. Denn `layoutsOn` ist nur noch eine VOREINSTELLUNG: die Uhr
    # initialisiert ihren eigenen Schalter beim App-Start damit, danach entscheidet der Nutzer am
    # Handgelenk (ausdrücklich Jan: „egal was der server sagt, an der uhr will ich es umstellen
    # koennen, nur bei app-start soll es auf den wert des servers einmal vorinitialisiert werden").
    # Ohne mitgeschickte Seiten hätte der Schalter nichts zum Anzeigen.
    # Speicher: ab 512 KB liefern wir ungefragt. Zwischen 128 und 512 KB nur, wenn die Uhr es
    # ausdrücklich ANFORDERT (`lay=1`, gesetzt wenn der Nutzer den Schalter am Handgelenk auf „an"
    # gestellt hat) — Jans fēnix 5 (128 KB) zeigte sonst trotz Umschalten nichts, weil das Paket nie
    # ankam. So bleibt die Voreinstellung für diese Klasse sicher (sie ist die Absturz-anfällige,
    # s. fēnix-5-/FR55-Meldungen), aber wer testen will, darf. Unter 128 KB ist es unmöglich: der Lite-Build hat
    # den Renderer gar nicht drin.
    _mem = (cat or {}).get("mem", 0)
    # HINWEIS: die dritte Zeile ist derzeit WIRKUNGSLOS — seit dem 17.08. ist
    # LAYOUT_MIN_ON_REQUEST == LAYOUT_MIN_MEMORY (beide 512 KB), also deckt die zweite Zeile sie
    # vollstaendig ab. Das ist so gewollt (s. Kommentar an LAYOUT_MIN_ON_REQUEST): die
    # Anforderungs-Stufe ist benannt, aber leer, weil die 128-KB-Klasse den Renderer gar nicht mehr
    # im Build hat. Sie steht hier, damit eine kuenftige mittlere Geraeteklasse nur die Konstante
    # senken muss. Wer hier "toter Code" liest: nicht loeschen, sondern erst die Konstante pruefen.
    layout_capable = (
        not is_garmin   # Wear/watchOS/Zepp: kein 96-KB-Problem, Renderer immer bedienbar
        or _mem >= LAYOUT_MIN_MEMORY
        or (_mem >= LAYOUT_MIN_ON_REQUEST and lay == 1)
    )
    layout_block = _layouts_for_watch(db, device.user_id, settings) if layout_capable else {}
    # GARMIN OHNE LAYOUT-PAKET (128-KB-Klasse, z. B. Instinct 3 Solar): die Seiten-SAETZE und
    # „alle Seiten" kamen bis 25.09.2026 gar nicht an, weil sie nur im Layout-Paket standen. Die
    # Uhr zeigte dann zwischen den Laeufen nur die erste Seite und blaetterte immer durch alle
    # Zustaende — die Meldung des Nutzers: „still same old datascreens", auch nach 1.0.89. Jetzt (Fall 2026-09-25-e)
    # bekommen diese Uhren die KLASSISCHEN Seiten (`[0,a,b,c]`) der Saetze und den Schalter; eigene
    # Layouts bleiben draussen, die kann ihr Build nicht zeichnen. Lesen tut das erst die
    # Uhr-Version mit `(:klassik)` (SessionRecorder.mc); aeltere ignorieren die Schluessel.
    #
    # EIGENE LAYOUTS werden fuer diese Uhren in KLASSISCHE Seiten UMGERECHNET (Jan, 26.09.2026: „ja
    # so finde ich es genau richtig") — die ersten drei Wertfelder von oben nach unten. Vorher
    # fielen sie ersatzlos weg, und die Uhr zeigte die alte klassische Ersatzliste (`views`,
    # `off_foil_view`, `pause_view`): die wird nur nachgefuehrt, wenn man klassische Seiten waehlt,
    # und ist im Editor unsichtbar. Wer nur Layouts nahm, sah also Werte, die er nirgends einstellen
    # konnte (Jans Instinct 3 Solar im Emulator). Umgerechnet gilt fuer ALLE drei Wege: die Saetze
    # (Mittelklasse ab 1.0.90), und `views`/`offFoilView`/`pauseView` (Lite und aeltere Versionen).
    views_out = settings.get("views", [[1, 2, 0]])
    off_view_out = settings.get("off_foil_view") or [12, 17, 16]
    pause_view_out = settings.get("pause_view") or [12, 20, 2]
    if is_garmin and not layout_capable:
        voll = _layouts_for_watch(db, device.user_id, settings)
        def klassisch(saetze: list) -> list:
            return [_als_klassik(e) for e in (saetze or []) if isinstance(e, list) and e]
        seiten = klassisch(voll.get("pages"))
        off_saetze = klassisch(voll.get("offFoilPages"))
        pause_saetze = klassisch(voll.get("pausePages"))
        if seiten:
            views_out = [e[1:4] for e in seiten]
        if off_saetze:
            off_view_out = off_saetze[0][1:4]
        if pause_saetze:
            pause_view_out = pause_saetze[0][1:4]
        layout_block = {
            "offFoilPages": off_saetze,
            "pausePages": pause_saetze,
            "browseAll": bool(voll.get("browseAll", True)),
        }

    # SCHWARZ-WEISS-DISPLAY (SDK `bitsPerPixel` 1, im Katalog als `bpp`): „Werte einfaerben" immer
    # aus. Die Zonenfarben (Blau, Gruen, Orange, Rot) rundet das Geraet auf Schwarz — der Wert stuende
    # schwarz auf schwarz, also gar nicht da (Jan, 26.09.2026). Wirkt sofort, ohne Uhr-Update; die
    # fest verdrahteten Akzente deckt die Uhr-Seite ab (watch/source/Farbe.mc).
    einfaerben = bool(settings.get("colorByValue", False))
    if is_garmin and (cat or {}).get("bpp") == 1:
        einfaerben = False

    cfg = {
        # Laeuft der Handy-Recorder desselben Kontos? Garmin 1.0.93 zeigt dann eine Zeile auf der
        # Startseite (nur dann, Jan 14.10.2026); aeltere Uhren ignorieren das Feld.
        "phone_rec": handy_rec_fuer_config(db, device),
        "views": views_out,
        "colorByValue": einfaerben,
        # Auto-Start: Aufnahme automatisch starten, wenn man losfährt (GPS). Default an.
        "autoStart": bool(settings.get("auto_start", True)),
        # Aufzeichnungsmodus: full (25 Hz) | lite (10 Hz) | gps (nur GPS). Quelle: Geräte-
        # Override (device.record_mode), sonst User-Default (settings_json). Für speicherarme
        # Uhren (FR55 & Vorgänger) serverseitig PRO GERÄT auf 'lite' gekappt (nur runter;
        # explizites 'gps' bleibt) — verhindert den Absturz. Kein Uhr-Update nötig.
        "recordMode": _effective_record_mode(device, settings),
        # GNSS-Stufe je Uhr (best|l1|two|gps) — Uhren vor 1.0.77 ignorieren den Schluessel.
        "gnssMode": _effective_gnss_mode(device, settings),
        # GPS nur um bewegte Abschnitte speichern (alle Garmin ab 1.0.92): je Uhr in „Meine Uhren",
        # sonst Voreinstellung nach gemessener Ablage bzw. Speicherklasse (_gps_sparen_standard).
        "gpsSparen": _gps_sparen(db, device, (_partmap().get(device.part_number) or {}).get("id") if device.part_number else None),
        # Wassersperre: "auto" (Uhr entscheidet) | "on" | "off". Aeltere Uhr-Versionen
        # ignorieren den Schluessel und verhalten sich wie bisher.
        "waterLock": _effective_water_lock(device, settings),
        # Halten oder Druecken fuer die Uhr-Aktionen, die heute 2 s Halten verlangen
        # (Beenden, Verwerfen): "hold" (Default) | "press". Gilt fuer alle Uhren des Nutzers;
        # bewusst KEIN Geraete-Override — anders als recordMode/gnssMode ist das eine
        # Bediengewohnheit des Menschen, nicht eine Eigenschaft des Geraets.
        # Aeltere Uhr-Versionen ignorieren den Schluessel und halten wie bisher.
        # Wake-up-Beschleunigungssensor (nur Wear OS): "on" | "off". Aeltere Uhr-Versionen
        # ignorieren den Schluessel und registrieren wie bisher die Non-wake-up-Variante.
        "accelWakeup": _effective_accel_wakeup(device, settings),
        "accelBatch": ACCEL_BATCH_DEFAULT if ACCEL_BATCH_DEFAULT in ("on", "off") else "on",
        "gpsHs": GPS_HS_DEFAULT if GPS_HS_DEFAULT in ("on", "off") else "on",
        "displayAn": _display_an(device),
        "stopMode": settings.get("stop_mode", "hold"),
        # Aktivitätstyp der FIT-Session (Garmin-Connect-Kategorie): surfing | openwater.
        "activityType": settings.get("activity_type", "pumpfoil"),   # Rückfall wie DEFAULTS in settings.py
        # Profil-Sprache — die Uhr lokalisiert ihre On-Device-Texte danach. Der Code geht
        # unveraendert raus; welche davon eine Uhr KANN, entscheidet sie selbst:
        # Garmin 15 (kein ja/zh, den Built-in-Fonts fehlen die CJK-Glyphen), Zepp 17,
        # Wear OS und Apple Watch seit 31.08. ebenfalls 17. Was eine Uhr nicht kennt, faellt
        # dort auf die Geraetesprache und dann auf Englisch zurueck.
        # Ist KEINE Profil-Sprache gesetzt, "" senden (nicht hart "de") → die Uhr weicht auf ihre
        # GERÄTE-Systemsprache aus (Strings.setLang("")→_systemIdx, Fallback EN). Wunsch: engl. Uhr = engl. App.
        "language": (user.language if user and user.language else ""),
        # Vibrationsalarm (per Website konfiguriert).
        "alarmEnabled": bool(settings.get("alarm_enabled", False)),
        "speedHigh": int(settings.get("speed_high", 0) or 0),
        "speedLow": int(settings.get("speed_low", 0) or 0),
        "alarmPatternHigh": settings.get("alarm_pattern_high", "short2"),
        "alarmPatternLow": settings.get("alarm_pattern_low", "long2"),
        "alarmRepeat": settings.get("alarm_repeat", "once"),
        # Nur bei alarmRepeat == "continuous" relevant (Wiederholabstand in Sekunden).
        "alarmRepeatS": settings.get("alarm_repeat_s", 5),
        # Dritte Schwelle: Puls (bpm, 0 = aus) mit eigenem Vibrationsmuster.
        "hrHigh": settings.get("hr_high", 0),
        "alarmPatternHr": settings.get("alarm_pattern_hr", "short1"),
        # Marken-Alarme waehrend eines Laufs: Strecke (m) und Zeit (s), je 0 = aus.
        # Modus "once" = NUR BEI dieser Marke, "every" = bei jedem Vielfachen. Zaehlung beginnt
        # mit jedem neuen Lauf von vorn; ausserhalb eines Laufs passiert nichts.
        #
        # `alarmRepeat`/`alarmRepeatS` gelten hier NICHT (Jan, 19.09.2026): „der macht nur sinn
        # bei einer grenze die man auch wieder unterschreiten kann, strecke und zeit kann aber
        # nicht mehr weniger werden." Eine Marke faellt genau einmal — „dauerhaft, solange
        # ueberschritten" waere ein Dauerton bis zum Ende des Laufs.
        "runDistM": int(settings.get("run_dist_m", 0) or 0),
        "runDistMode": settings.get("run_dist_mode", "once"),
        "alarmPatternDist": settings.get("alarm_pattern_dist", "short1"),
        "runTimeS": int(settings.get("run_time_s", 0) or 0),
        "runTimeMode": settings.get("run_time_mode", "once"),
        "alarmPatternTime": settings.get("alarm_pattern_time", "short2"),
        # Vorwahl für den Uhr-Start: "foil" = Standard-Foil | "fixed" = feste Werte.
        "alarmDefault": settings.get("alarm_default", "foil"),
        "foils": foils_out,
        # Off-Foil-Screen (Auto-Umschaltung, wenn gerade nicht gefoilt wird):
        # Default Uhrzeit + letzter-Lauf-Distanz + letzter-Lauf-Dauer (Feld-IDs).
        "offFoilView": off_view_out,
        # Pausen-Ansicht: Dümpeln ZWISCHEN den Läufen (nach dem Off-Foil-Screen). War auf allen
        # vier Uhr-Plattformen hartcodiert [Uhrzeit, Läufe, Puls] -> jetzt konfigurierbar.
        # Alte Clients ignorieren den Key und nutzen weiter ihren eigenen Default.
        "pauseView": pause_view_out,
        # Wert-Skalen fuer die Grafik-Elemente der freien Layouts (Rand-Grafik / Balken) UND fuer
        # die Wert-Farbe: Puls-Zonen aus dem Profil, Geschwindigkeit aus derselben Spanne, die auch
        # Alarm und Farbskala benutzen. Puls-Zonen kann NUR Garmin (UserProfile) und Zepp (4.2)
        # selbst lesen — Wear OS und watchOS haben keine API dafuer. Also ist das Profil hier die
        # EINZIGE Quelle fuer alle vier Plattformen: sonst faerbte dieselbe Grafik je Uhr anders.
        "hrZones": _hr_zones_fuer_uhr(db, user, settings),
        # Puffer-Budget fuer die Restzeit-Anzeige/Vorwarnung auf der Uhr. NUR Garmin: Wear,
        # watchOS und Zepp schreiben in echten Dateispeicher (Gigabytes) und koennen ihn selbst
        # abfragen — dort ist die Zahl sinnlos.
        "storageBudgetKb": _storage_budget_kb(db, device) if is_garmin else 0,
        "speedZones": _speed_zones_fuer_uhr(db, user, settings),
        "speedScale": _speed_scale(db, user, settings),
        # Neueste im Connect-IQ-Store freigegebene Version (nur Garmin) -> die Uhr zeigt kurz
        # einen Update-Hinweis, wenn ihre eigene Version älter ist. Leer = kein Hinweis.
        # Gepflegt in appmeta._APP_META["garmin"]["latest"] (nur bei bestätigter Freigabe setzen).
        # War hart auf Garmin verdrahtet; jetzt plattform-generisch, damit auch Zepp/Wear/Apple einen
        # Hinweis bekommen, SOBALD in appmeta ein Eintrag für sie steht. Ohne Eintrag bleibt es leer
        # (kein Hinweis) — die Store-Freigaben pflegt Jan dort ein, nicht dieser Code.
        # Plattform-getrennt, s. _plat_fuer_hinweis(): ein Garmin-Release darf auf Apple/Zepp/
        # Wear KEINEN Hinweis ausloesen.
        "latestVersion": (_APP_META.get(_plat_fuer_hinweis(p, device)) or {}).get("latest", ""),
        # Dynamische Layouts (F2 P2). `layoutsOn` ist die VOREINSTELLUNG für den Schalter auf der
        # Uhr (Speicher + Absturz-Statistik + Modell-Voreinstellung + Profil-Schalter), NICHT ein
        # Veto: hat der Nutzer den Schalter am Handgelenk angefasst, gilt seiner. `pages`/`offFoil`/
        # `pause` kommen mit, sobald die Uhr genug Speicher hat:
        #   [0,a,b,c]        = klassische 3-Feld-Seite (Feld-IDs)
        #   [1,bg,[elements]] = freies Layout (Element = [typ,x,y,size,color,flags,extra…])
        # Koordinaten relativ 0…1000, Größe = Font-Stufe, Farbe = Palette-Index.
        "layoutsOn": layouts_on,
        **layout_block,
        **_suunto_standard(device, p, settings),
        # Zwei Datenwege der Garmin-App, getrennt schaltbar (Jan, 05.11.2026), s. `_datenwege`.
        **(_datenwege(db, device, memtot, minimal, _effective_record_mode(device, settings)) if is_garmin else {}),
    }
    # Sportart-Wahl an der Uhr (19.10.2026, Stand-Buch: sport_auf_uhr): NUR fuer Uhren, die mit
    # `sp=1` fragen — ausgelieferte Apps (Garmin mit wenig Speicher!) bekommen kein Byte mehr.
    if sp:
        cfg["sports"] = sportarten_fuer_uhr(db, device.user_id, settings)
        if isinstance(sp, int) and sp >= 2:   # (direkter Aufruf aus device_config_kompakt: sp ist dort kein Wert)
            # Sensoren je Sportart und Zusatz-Sportarten (27.12.2026, app/uhrsensoren.py)
            from .. import uhrsensoren
            cfg["sports"] = uhrsensoren.ergaenzen(cfg["sports"], db.get(models.User, device.user_id), settings)
    if device.platform == "zepp":   # Sammel-Upload (s. ZEPP_UPLOAD_SAMMEL); aeltere Zepp-Apps ignorieren den Schluessel
        cfg["uploadBatch"] = ZEPP_UPLOAD_SAMMEL
    if minimal == 1:
        return {k: cfg[k] for k in MINIMAL_KEYS if k in cfg}
    # Ersatz-Server (Federation, 01.12.2026): NUR fuer Uhren, die mit `fb=1` fragen — aeltere Apps bekommen nichts Neues.
    if fb == 1:
        try:
            from ..federation import ausweich as _ausweich
            f = _ausweich.config_feld(db, device)
            if f:
                cfg["fb"] = f
        except Exception:  # noqa: BLE001 — die Konfiguration der Uhr darf daran nie scheitern
            logging.getLogger(__name__).exception("Ersatz-Server fuer die Uhr nicht ermittelt")
    return cfg


# Garmin-MINIMAL-RECORDER (Lite-Build der 96-KB-Uhren, ab der Version nach 1.0.97, Jan 27.10.2026): die
# Uhr fragt mit `min=1` und liest nur noch diese Schluessel (SessionRecorder.mc, `(:lite) onConfig`).
# Die volle Antwort (~40 Schluessel: Alarme, Foils, Seiten, Zonen) lag beim Parsen komplett im Heap —
# auf Uhren mit ~7 KB Luft, die genau auf dem Startbildschirm abstuerzten. Die Auswertung oben laeuft
# trotzdem ganz (Version, Part-Number, Absturz-/Speichermeldung werden gespeichert).
MINIMAL_KEYS = ("autoStart", "gpsSparen", "gnssMode", "stopMode", "activityType",
                "storageBudgetKb", "latestVersion", "gc", "rohGps", "rohAccel", "fitAccel")


# --- Datenwege der Garmin-App (Jan, 05.11.2026) ----------------------------------------------------------------
# Weg 1 „roh": unsere eigenen Roh-Bloecke im Object Store der Uhr -> direkter Upload (frueh sichtbar, schon waehrend der
#   Fahrt). Weg 2 „fit": der SensorLogger schreibt die Beschleunigung in die FIT-Datei, die ueber Garmin Connect kommt
#   (bis 100 Hz). Mit Garmin-Verknuepfung ist Weg 2 vollstaendig — auf speicherarmen Uhren (Puffer 160-430 KB, nach ein
#   paar Fahrten voll) schalten wir dann Weg 1 ab und Weg 2 ein (dort lief der SensorLogger bisher gar nicht).
# Global ueber server/.env schaltbar, spaeter auch je Nutzer denkbar — die Uhr befolgt nur die Schalter (Wege.mc).
#   rohGps aus  = die Uhr speichert nur einen GPS-Punkt alle 10 min (Ort/Spot), rohAccel aus = keine eigene Accel.
#   Meta (Sportart, Foil, Start, Ende) geht immer, mit `duenn` -> die Garmin-FIT wird Datenquelle der Fahrt.
#   UHR_WEG_ROH_GPS=0      eigene GPS-Bloecke ueberall ausduennen
#   UHR_WEG_ROH_ACCEL=0    eigene Accel-Bloecke ueberall aus
#   UHR_WEG_FIT=0          SensorLogger (Beschleunigung in der FIT) ueberall aus
#   UHR_LOWMEM_GC_NUR_FIT=0  speicherarme Uhren mit Garmin-Verknuepfung behalten Weg 1 und bekommen Weg 2 nicht dazu
#   UHR_WEGE_NUTZER={"2": {"rohGps": false}}  je Konto und je Schalter ueberschreiben (Tests) — NIE global testen
# Speicherarm wie auf der Uhr (`_isLowMem`: totalMemory <= 100000 Byte) bzw. der Minimal-Recorder (min=1).
LOWMEM_KB = 97


def _schalter(name: str, standard: bool = True) -> bool:
    w = os.environ.get(name)
    return standard if w is None or w.strip() == "" else w.strip() not in ("0", "false", "aus", "no")


def garmin_connect_aktiv(db: Session, user_id: int) -> bool:
    """Garmin Connect verknuepft und das Teilen von Aktivitaeten nicht ausdruecklich aus ("" = keine Freigabe)."""
    # Nur die Freigaben lesen — die Zugangsdaten sind verschluesselt und werden hier nicht gebraucht.
    zeile = db.query(models.GarminLink.permissions).filter_by(user_id=user_id).first()
    if zeile is None:
        return False
    perm = zeile[0]
    return perm != "" and (perm is None or "ACTIVITY_EXPORT" in perm)


def _fit_accel_auto_ohne_gc(record_mode: str | None, lowmem: bool) -> bool:
    """Was die Uhr OHNE Schalter selbst taete (SessionRecorder: `Wege.fitAccel(!gpsOnly)`, gpsOnly = Modus gps oder
    speicherarm) — damit „Auto" nach einem An/Aus wieder genau das alte Verhalten ergibt."""
    return not (record_mode == "gps" or lowmem)


def _datenwege(db: Session, device: models.DeviceToken, memtot: int | None, minimal: int | None,
               record_mode: str | None = None) -> dict:
    gc = garmin_connect_aktiv(db, device.user_id)
    lowmem = minimal == 1 or (memtot is not None and memtot <= LOWMEM_KB)
    # Bewegungsdaten in Garmins Datei je Uhr (Profil › Uhren, 21.11.2026; Anlass: eine Uhr startet nach jeder Session
    # neu, Verdacht auf die FIT mit Roh-Beschleunigung). Wirkt auch OHNE Garmin-Verknuepfung — die Uhr befolgt den
    # Schalter immer (Wege.fitAccel). Die Uhr merkt sich einen Schalter dauerhaft; deshalb bekommt „auto" nach einem
    # An/Aus den Auto-Wert ausdruecklich, und nur nie angefasste Uhren (NULL) bekommen weiter nichts.
    wahl = device.fit_accel if device.fit_accel in ("auto", "on", "off") else None
    if not gc:
        # Ohne Garmin-Verknuepfung aendert sich sonst NICHTS (Jan, 05.11.2026): kein Schluessel, die Uhr bleibt beim alten
        # Verhalten — auch kein zusaetzliches Byte fuer die Minimal-Recorder.
        if wahl is None:
            return {}
        return {"fitAccel": (wahl == "on") if wahl != "auto" else _fit_accel_auto_ohne_gc(record_mode, lowmem)}
    nur_fit = gc and lowmem and _schalter("UHR_LOWMEM_GC_NUR_FIT")
    wege = {
        "gc": gc,
        "rohGps": _schalter("UHR_WEG_ROH_GPS") and not nur_fit,
        "rohAccel": _schalter("UHR_WEG_ROH_ACCEL") and not nur_fit,
        # Ohne Verknuepfung wie bisher: SensorLogger nur auf Uhren mit genug Speicher.
        "fitAccel": _schalter("UHR_WEG_FIT") and (not lowmem or nur_fit),
    }
    if wahl in ("on", "off"):
        wege["fitAccel"] = wahl == "on"
    # Je Nutzer und je Schalter ueberschreiben (Jan, 05.11.2026: Tests „immer nur genau fuer meinen account … es sind
    # einige live am pumpen"): UHR_WEGE_NUTZER={"2": {"rohGps": false, "rohAccel": false}}. Nicht genannte Schalter folgen
    # der Regel oben. Spaeter kann dieselbe Ueberschreibung aus dem Profil kommen.
    try:
        eigene = (json.loads(os.environ.get("UHR_WEGE_NUTZER") or "{}") or {}).get(str(device.user_id)) or {}
    except ValueError:
        log.warning("UHR_WEGE_NUTZER ist kein gueltiges JSON")
        eigene = {}
    for k in ("rohGps", "rohAccel", "fitAccel"):
        if isinstance(eigene, dict) and isinstance(eigene.get(k), bool):
            wege[k] = eigene[k]
    return wege


@router.get("/config-kompakt", response_class=PlainTextResponse)
def device_config_kompakt(
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
    v: str | None = Query(None),
    p: str | None = Query(None),
    std: int | None = Query(None),   # Pruefsumme der Standard-Layouts, die die Uhr mitbringt
    foils: int = Query(1, ge=0, le=50),   # wie viele Foils (Suunto: nur das Standard-Foil)
) -> str:
    """Dieselbe Konfiguration wie /config, klein fuer Uhren mit wenig Speicher (zuerst Suunto,
    ~2 KB): kurze Codes, ohne Standardwerte, Standard-Layouts als "s" (app/kompakt_config.py)."""
    from .. import kompakt_config
    cfg = device_config(device=device, db=db, v=v, p=p, pn=None, canary=None, lay=None, sf=None, kb=None,
                        crash=None, mem=None, memtot=None)
    if "standardHash" not in cfg:
        cfg = {**cfg, **_suunto_standard(device, "suunto", _einstellungen(db, device))}
    return kompakt_config.kompakt(cfg, std, foils)


def _einstellungen(db: Session, device: models.DeviceToken) -> dict:
    user = db.get(models.User, device.user_id)
    return json.loads(user.settings_json) if user and user.settings_json else {}


def _suunto_standard(device: models.DeviceToken, p: str | None, settings: dict) -> dict:
    """Nur fuer die Suunto-App (docs/SUUNTO.md): welche Seitensaetze die Standard-Layouts sind, und
    deren Pruefsumme. Die App hat sie fest an Bord; ihr Speicher fasst die Layouts nicht."""
    if (p or device.platform or "") != "suunto":
        return {}
    from .. import standard_layouts as SL
    schl = {"on_foil": "pages", "off_foil": "offFoilPages", "pause": "pausePages"}
    return {"standardSeiten": [schl[k] for k in SL.KATEGORIEN if SL.ist_standard(settings, k)],
            "standardHash": SL.pruefsumme()}


def _hr_zones_fuer_uhr(db: Session, user, settings: dict) -> list:
    """Sechs Puls-Grenzen fuer die Uhr. Nicht gesetzt -> derselbe Vorschlag, den auch das Profil
    anzeigt (aus dem eigenen gemessenen Hoechstpuls). Nie leer liefern: die Uhr soll die Grafik
    zeichnen koennen, ohne selbst eine Formel zu kennen."""
    from .settings import _clean_hr_zones, hr_zones_default
    z = _clean_hr_zones(settings.get("hr_zones"))
    if z:
        return z
    if user is None:
        return []
    return hr_zones_default(db, user)


def _speed_zones_fuer_uhr(db: Session, user, settings: dict) -> list:
    """Sechs Geschwindigkeits-Grenzen fuer die Uhr — dieselbe Quelle wie im Profil.

    Sie faerben auf der Uhr BEIDES: die Zahl (Schalter „Werte farbig") und die Wert-Grafiken.
    Vorher waren das zwei verschiedene Skalen — fest verdrahtete Stufen 12/16/20 fuer die Zahl,
    die Alarmspanne fuer die Grafik —, dieselbe Geschwindigkeit konnte also gruene Zahl und
    gelben Ring bedeuten.
    """
    from .settings import _clean_speed_zones, speed_zones_default, SPEED_ZONES_FALLBACK
    z = _clean_speed_zones(settings.get("speed_zones"))
    if z:
        return z
    if user is None:
        return list(SPEED_ZONES_FALLBACK)
    return speed_zones_default(db, user)


def _speed_scale(db: Session, user, settings: dict) -> list:
    """Untere/obere Grenze der Geschwindigkeits-Skala (km/h).

    NUR noch fuer aeltere Uhr-Versionen da (Garmin bis 1.0.80 liest `speedScale`, nicht
    `speedZones`): die Spanne ist jetzt die der Zonen, damit alte und neue Fassung gleich fuellen.
    """
    z = _speed_zones_fuer_uhr(db, user, settings)
    if len(z) == 6:
        return [z[0], z[5]]
    lo, hi = _manuell_standard()
    return [lo, hi]


# Wie viel unser Object Store auf einer Garmin-Uhr fasst — GEMESSEN, nicht dokumentiert:
# Connect IQ hat keine Auskunft ueber den freien Object Store (`System.getSystemStats()` ist RAM),
# und die Grenze folgt NICHT dem RAM des Geraets. Belegt durch die Meldungen der Flotte (die Uhr
# schickt beim Fehlschlag ihr Puffervolumen mit, s. `sf`/`kb` oben): 148…431 KB, quer ueber alle
# Klassen — die fenix 5X mit 1,25 MB RAM lief bei 180 KB voll, die Venu Sq mit 128 KB erst bei 431.
# Also kein Modell-Schema, sondern: was die Uhr SELBST gemessen hat, sonst was andere Uhren
# desselben Modells gemeldet haben — und sonst GAR NICHTS.
#
# Bis 31.08. stand hier ein pauschaler Sammelwert von 200 KB. Der war als „vorsichtig" gedacht,
# war fuer eine WARNUNG aber die falsche Richtung: ein zu kleines Budget erfindet einen Countdown
# auf jeder Uhr, die mehr fasst. Jan hat es am 31.08. am See gemeldet — seine fenix 7X Pro zeigte
# nach zehn Minuten „noch 2 Minuten, noch 1, noch 0", obwohl sie stundenlang aufzeichnet. Die
# Rechnung war korrekt, das Budget war es nicht: 200 KB × 0,9 / 11,5 KB/min = 16 min Reichweite,
# also stand die Warnung fast sofort. Belegt daneben, dass dieselbe Uhr in einer Session schon
# ~279 KB gepuffert hat, ohne je „voll" zu melden.
#
# Der Uhr-Code sagt es selbst: „-1 = unbekannt (kein Budget) — dann zeigt die Uhr NICHTS an,
# statt eine Zahl zu erfinden" (SessionRecorder.storageMinutesLeft). Genau das unterlief der
# Sammelwert. Jetzt gilt: **keine Messung -> keine Zahl.** Gewarnt wird nur, wo wir die Grenze
# dieser Uhr oder dieses Modells wirklich kennen — und das sind genau die Uhren, bei denen die
# Warnung berechtigt ist.
#
# Die Meldung bei ECHTEM Speichermangel bleibt davon unberuehrt: die kommt aus einem
# fehlgeschlagenen Schreibvorgang (Uploader) und nicht aus dieser Schaetzung.
# Doku: docs/WATCH-STORAGE.md.
STORAGE_BUDGET_UNBEKANNT = 0


def _storage_budget_kb(db: Session, device) -> int:
    """Puffer-Budget dieser Uhr in KB (0 = unbekannt/nicht zutreffend).

    Reihenfolge: eigene Messung > Messung desselben Modells (MEDIAN) > 0 = unbekannt. Die eigene
    Messung ist fuer dieses Geraet die Wahrheit und sticht deshalb; ohne jede Messung wird NICHT
    geraten (s. den Kommentar oben).

    Bis 09.10.2026 stand hier das MINIMUM („die vorsichtigste"). Eine einzige zu niedrige Meldung
    drueckte damit das Budget ALLER Uhren dieses Modells — und zu niedrige Meldungen gab es: die Uhr
    hielt bis 1.0.91 jeden Schreibfehler fuer „voll" (nicht nur `StorageFullException`) und
    schaetzte ihren Puffer ohne die schon hochgeladenen Teile. Belegt ist die Streuung an der
    Instinct 2X (105 gegen 178 KB) und 006-B3888 (116 gegen 148–189 KB). Der Median haelt eine
    einzelne Ausreisser-Meldung aus; bei zwei Meldungen ist er der Mittelwert.
    """
    eigen = int(getattr(device, "storage_full_kb", 0) or 0)
    if eigen > 0:
        return eigen
    pn = getattr(device, "part_number", None)
    if pn:
        modell = db.execute(sa_text(
            "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY storage_full_kb) FROM device_tokens"
            " WHERE part_number = :pn AND COALESCE(storage_full_kb,0) > 0"),
            {"pn": pn}).scalar()
        if modell:
            return int(modell)
    return STORAGE_BUDGET_UNBEKANNT


def _manuell_standard() -> tuple[int, int]:
    """Rueckfall fuer die Alarmgrenzen, wenn die Foil-Geometrie unvollstaendig ist UND der Nutzer
    keine eigenen Werte gesetzt hat. Aus EINER Quelle gelesen (settings.DEFAULTS), damit hier nicht
    eine zweite Voreinstellung entsteht, die auseinanderlaeuft."""
    from .settings import DEFAULTS
    return int(DEFAULTS["speed_min"]), int(DEFAULTS["speed_max"])


def foil_kurzname(marke: str | None, modell: str | None, groesse: str | None, max_len: int = 24) -> str:
    """Foil-Name fuer die Uhren (max. 24 Zeichen). Die GROESSE hat immer Vorrang (Jan, 08.10.2026): bis dahin
    wurde „Marke Modell Groesse" hinten abgeschnitten, und bei 76 Foils fiel genau die Groesse weg — zwei
    Gong TRAIL V3 standen gleich lautend in der Liste. Erst faellt die Marke weg, dann wird das Modell
    gekuerzt; die Groesse bleibt immer ganz."""
    teile = lambda *xs: " ".join(x.strip() for x in xs if x and x.strip())
    for name in (teile(marke, modell, groesse), teile(modell, groesse)):
        if len(name) <= max_len:
            return name
    g = (groesse or "").strip()
    platz = max_len - len(g) - 1
    if platz <= 0:
        return g[:max_len]
    m = (modell or marke or "").strip()[:platz].rstrip(" /-·,")
    return teile(m, g)


def _foil_alarm_list(db: Session, settings: dict) -> list[dict]:
    from ..foil_physics import alarm_speeds

    my = settings.get("my_foils") or []
    if not isinstance(my, list) or not my:
        return []
    try:
        weight = float(settings.get("weight_kg") or 0)
    except (TypeError, ValueError):
        weight = 0.0
    if weight <= 0:
        weight = 95.0  # Default-Reitergewicht wie im Web-Rechner
    default_id = settings.get("foil_id")
    out: list[dict] = []
    for fid in my:
        f = db.get(models.Foil, fid)
        if f is None:
            continue
        lo, hi = alarm_speeds(f.span_cm or 0, f.area_cm2 or 0, f.thickness_mm or 0, weight)
        if lo <= 0 or hi <= 0:
            # Foil ohne vollstaendige Geometrie (die Profildicke darf leer sein, s. models.Foil):
            # dann KEINE erfundenen Grenzen. Die Uhr nimmt fuer diesen Eintrag die manuellen
            # Werte des Nutzers — sonst stuende dort „0–0 km/h" und der Alarm waere sinnlos
            # (`SessionRecorder.effThresholds` liest die Zahlen aus der Liste, ohne sie zu pruefen).
            try:
                lo = int(round(float(settings.get("speed_min") or 0)))
                hi = int(round(float(settings.get("speed_max") or 0)))
            except (TypeError, ValueError):
                lo = hi = 0
            if lo <= 0 or hi <= 0:
                lo, hi = _manuell_standard()
        label = foil_kurzname(f.brand, f.model, f.size) or f"Foil {fid}"
        out.append({"id": f.id, "label": label, "min": lo, "max": hi})
    # Standard-Foil nach vorne.
    out.sort(key=lambda x: x["id"] != default_id)
    return out


@router.get("/list")
def list_devices(
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
    include_hidden: bool = False,
) -> list[dict]:
    """Mit dem Account verknüpfte Uhren/Geräte (ohne Token-Geheimnis).

    Ausgeblendete Eintraege (`hidden_at`, s. /hide) fehlen standardmaessig. Jeder gelieferte
    Eintrag traegt `hidden_total` — die Zahl der ausgeblendeten desselben Nutzers, damit die
    Oberflaeche „N ausgeblendete anzeigen" anbieten kann, ohne einen zweiten Aufruf.
    """
    q = db.query(models.DeviceToken).filter(models.DeviceToken.user_id == user.id)
    hidden_total = int(q.filter(models.DeviceToken.hidden_at.isnot(None)).count())
    if not include_hidden:
        q = q.filter(models.DeviceToken.hidden_at.is_(None))
    rows = (
        q.order_by(models.DeviceToken.last_seen_at.desc().nullslast(),
                   models.DeviceToken.created_at.desc())
        .all()
    )
    latest_garmin = _latest_garmin_version()
    pm = _partmap()
    cat = _catalog_by_id()
    udefault = "full"
    # MUSS hier stehen, nicht erst im try: Konten OHNE settings_json (jedes frisch registrierte)
    # liefen sonst unten in `d.gnss_mode or gdefault` in einen UnboundLocalError -> HTTP 500 auf
    # /api/devices/list, also kaputte Uhren-Seite und kaputter App-Start. Belegt am 25.08. im Log,
    # eingeschleppt am 16.08. mit der GNSS-Stufe (ff05b63b).
    gdefault = "best"
    ustored: dict = {}
    if user and user.settings_json:
        try:
            ustored = json.loads(user.settings_json)
            udefault = ustored.get("record_mode", "full")
            gdefault = ustored.get("gnss_mode", "best")
        except Exception:  # noqa: BLE001
            ustored = {}
    out = []
    sess_n = {i: n for i, n in db.query(models.Session.device_id, func.count(models.Session.id))
             .filter(models.Session.device_id.isnot(None)).group_by(models.Session.device_id).all()}
    for d in rows:
        # Update-Hinweis nur für Garmin (Sideload). Wear/Apple aktualisieren über ihre Stores.
        latest = latest_garmin if (d.platform == "garmin") else None
        update = bool(latest and d.app_version and _version_lt(d.app_version, latest))
        # Modell aus der gemeldeten Part-Number auflösen -> Name + Download-ID (.prg).
        model = pm.get(d.part_number) if d.part_number else None
        out.append({
            "id": d.id,
            # Wie viele Sessions haengen dran? Entscheidet, ob die Oberflaeche „entfernen" anbieten
            # darf (0 = fehlgeschlagener Pairing-Versuch, s. /forget) oder nur „widerrufen".
            "sessions": int(sess_n.get(d.id, 0)),
            # Gattungs-Label ("Garmin") durch die gemeldete Plattform ersetzen — s. naming.geraete_label.
            "label": geraete_label(d.label, d.platform),
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            "revoked_at": d.revoked_at.isoformat() if d.revoked_at else None,
            "hidden_at": d.hidden_at.isoformat() if d.hidden_at else None,
            "hidden_total": hidden_total,
            "app_version": d.app_version,
            "platform": d.platform,
            "latest_version": latest,
            "update_available": update,
            "model": model["name"] if model else None,
            "model_id": model["id"] if model else None,   # für /api/app/download/<id>
            # Displaymaße/Form (nur Garmin, aus dem Build-Katalog) — die PWA nutzt sie, um
            # Uhr-Layouts in der echten Größe dieser Uhr vorzuschauen.
            "screen_w": (cat.get(model["id"]) or {}).get("w") if model else None,
            "screen_h": (cat.get(model["id"]) or {}).get("h") if model else None,
            "shape": _shape_from_family((cat.get(model["id"]) or {}).get("family")) if model else None,
            # Aufzeichnungsmodus pro Uhr: gesetzter Override, sonst User-Default (zur Anzeige).
            "record_mode": d.record_mode or udefault,
            "gnss_mode": d.gnss_mode or gdefault,
            # GPS-Sparen: nur bei Garmin-Uhren mit wenig Speicher (lite/klassik) einstellbar.
            "gps_sparen": _gps_sparen(db, d, model["id"] if model else None),
            "gps_sparen_standard": _gps_sparen_standard(db, d, model["id"] if model else None),
            "gps_sparen_moeglich": d.platform == "garmin",
            # Bewegungsdaten in Garmins Aktivitaetsdatei (auto|on|off), Uhr ab 1.0.100; `fit_accel_jetzt` = was gerade gilt.
            "fit_accel": d.fit_accel if d.fit_accel in ("on", "off") else "auto",
            "fit_accel_moeglich": d.platform == "garmin",
            "fit_accel_alt": d.platform == "garmin" and bool(d.app_version) and _version_lt(d.app_version, "1.0.100"),
            "fit_accel_jetzt": _fit_accel_jetzt(db, d, d.record_mode or udefault) if d.platform == "garmin" else None,
            # Geraetebild der verknuepften Uhr (nur im eigenen Profil gezeigt). Die Bilder liegen NICHT im
            # Repo, sondern unter server/media/uhrbilder/<model_id>.webp (Rahmen = Garmin-SDK-Bild, darf nicht
            # ins oeffentliche Repo; Jan, 09.10.2026). Fehlt die Datei: None, die Seite zeigt das Symbol.
            "bild_url": _uhrbild_url(model["id"] if model else None) if d.platform == "garmin" else None,
            # Gemessene Speichergrenze (dieselbe Zahl, die die Uhr als storageBudgetKb bekommt) — fuer
            # den Hinweis „so lange nimmt diese Uhr auf". 0 = nicht gemessen, dann keine Zahl.
            "speicher_kb": _storage_budget_kb(db, d) if d.platform == "garmin" else 0,
            # Wassersperre: fehlte hier bis 25.09. — gespeichert wurde richtig, aber das Profil
            # zeigte nach dem Neuladen immer „Automatisch". Wie `/config`: Uhr vor Konto vor "auto".
            "water_lock": _effective_water_lock(d, ustored),
            # Wake-up-Sensor (Wear): gesetzter Override (None = Standard) und was ohne ihn gilt —
            # die UI zeigt „Standard (an/aus)" und kann den Override wieder entfernen.
            "accel_wakeup": d.accel_wakeup if d.accel_wakeup in ACCEL_WAKEUP_MODES else None,
            "accel_wakeup_standard": _accel_wakeup_standard(ustored),
            # FR55 & Co. werden bei 'full' automatisch auf 'lite' gekappt -> UI-Hinweis.
            "low_accel": _kappung(d),
            # Eigene Layouts: kann diese Uhr sie überhaupt (Speicher) und hat sie einen Absturz
            # gemeldet? Die UI zeigt das je Uhr und bietet das Zurücksetzen an.
            "layout_capable": bool(((cat.get(model["id"]) or {}).get("mem") or 0) >= LAYOUT_MIN_MEMORY) if model else False,
            # Was diese Uhr von den Datenseiten zeigen kann — fuer den Hinweis im Editor (Jan,
            # 26.09.2026). "layouts" = alles; "klassik" = keine eigenen Layouts (werden in drei
            # Werte umgerechnet), aber alle Seiten je Zustand (ab 1.0.90); "lite" = dazu je
            # Zustand nur EINE Seite zwischen den Laeufen/in der Pause und immer „alle Seiten".
            # Nur Garmin mit bekanntem Modell; sonst None (andere Plattformen koennen alles).
            "seiten_klasse": _seiten_klasse(cat.get(model["id"]) if model else None) if d.platform == "garmin" else None,
            "layout_canary_count": int(d.layout_canary_count or 0),
            "layout_canary_at": d.layout_canary_at.isoformat() if d.layout_canary_at else None,
            # Voller Uhr-Speicher: wie oft gemeldet und bei welchem gepufferten Volumen. Das ist
            # die Datengrundlage fuer eine spaetere Warnschwelle je Modell (statt geraten).
            "storage_full_count": int(d.storage_full_count or 0),
            "storage_full_kb": int(d.storage_full_kb or 0),
            "storage_full_at": d.storage_full_at.isoformat() if d.storage_full_at else None,
            # Lauf-Canary: unsauber beendete App-Laeufe samt letzter Phase (1 Start · 2 Leerlauf ·
            # 3 Aufnahme · 4 Upload). Fuer die Fehlersuche — der Nutzer kann daran nichts drehen.
            "crash_count": int(d.crash_count or 0),
            "crash_phase": int(d.crash_phase) if d.crash_phase else None,
            # Speicher: Spitzenwert der App und Systemspeicher der Uhr, beide in KB. 0 = die Uhr
            # meldet es nicht (kein API_LEVEL 4.0 oder keine Amazfit).
            "mem_peak_kb": int(d.mem_peak_kb or 0),
            "mem_total_kb": int(d.mem_total_kb or 0),
            "crash_at": d.crash_at.isoformat() if d.crash_at else None,
            # WARUM liefert der Server dieser Uhr (keine) Layouts? Ohne das bleibt nur Raten —
            # genau daran hing eine ganze Testrunde („steht auf an, zeigt sie aber nicht").
            # on | off_user | off_memory | off_canary | off_model | off_nolayout
            "layout_state": _layout_state(db, d, ustored, cat.get(model["id"]) if model else None,
                                          model["id"] if model else None),
        })
    return out


def _layout_state(db: Session, d: models.DeviceToken, stored: dict,
                  cat_entry: dict | None, model_id: str | None) -> str:
    """Denselben Gate-Baum wie `/config` auswerten, aber als BEGRÜNDUNG für die UI. Die Reihenfolge
    ist absichtlich dieselbe wie dort — sonst erklärt die Anzeige irgendwann etwas anderes, als der
    Server tut."""
    user_opted_in = "layouts_enabled" in stored and bool(stored.get("layouts_enabled"))
    if "layouts_enabled" in stored and not stored.get("layouts_enabled"):
        return "off_user"
    mem = (cat_entry or {}).get("mem", 0)
    if mem < LAYOUT_MIN_ON_REQUEST:
        return "off_memory"
    # UNERREICHBAR, solange LAYOUT_MIN_ON_REQUEST == LAYOUT_MIN_MEMORY (seit 17.08. beide 512 KB):
    # was die erste Bedingung ueberlebt, ist automatisch auch >= LAYOUT_MIN_MEMORY. Die Begruendung
    # "off_memory_optin" kann die Oberflaeche also derzeit NICHT zeigen. Absichtlich stehen
    # gelassen, damit der Baum weiter dieselbe Reihenfolge hat wie das Gate in `/config` — sonst
    # erklaert die Anzeige irgendwann etwas anderes, als der Server tut. Sobald es wieder eine
    # mittlere Geraeteklasse gibt, lebt der Zweig von selbst auf.
    if mem < LAYOUT_MIN_MEMORY:
        return "off_memory_optin"
    if int(d.layout_canary_count or 0) >= CANARY_BLOCK_AT and not user_opted_in:
        return "off_canary"
    if not _model_layouts_allowed(db, model_id, user_opted_in):
        return "off_model"
    if not (_layouts_for_watch(db, d.user_id, stored) or {}).get("pages"):
        return "off_nolayout"
    return "on"


@router.post("/{device_id}/layout-canary/reset")
def reset_layout_canary(device_id: int, user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    """Absturz-Zähler DIESER Uhr zurücksetzen -> sie bekommt wieder eigene Layouts. Bewusst in
    der Hand des Nutzers: er weiß, ob er das Problem behoben hat oder es nochmal probieren will.
    Die Modell-Statistik bleibt erhalten (sie ist unsere Datenbasis, kein Schalter)."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    d.layout_canary_count = 0
    d.layout_canary_at = None
    db.commit()
    return {"ok": True, "id": device_id}


@router.put("/{device_id}/record-mode")
def set_device_record_mode(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Aufzeichnungsmodus (full|lite|gps) für EINE Uhr getrennt setzen. Greift beim
    nächsten App-Start der Uhr (holt /config). Kein Uhr-Update nötig."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    mode = (body or {}).get("record_mode")
    if mode not in ("full", "lite", "gps"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger Modus")
    d.record_mode = mode
    db.commit()
    return {"ok": True, "record_mode": mode}


@router.put("/{device_id}/gps-sparen")
def set_device_gps_sparen(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """GPS nur um bewegte Abschnitte speichern — an/aus fuer EINE Uhr. Greift ab der naechsten
    Aufnahme nach dem naechsten Config-Abruf der Uhr (App-Start)."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    an = (body or {}).get("gps_sparen")
    if not isinstance(an, bool):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "gps_sparen muss true oder false sein")
    d.gps_sparen = an
    db.commit()
    return {"ok": True, "gps_sparen": an}


def _fit_accel_jetzt(db: Session, d: models.DeviceToken, record_mode: str | None) -> bool:
    """Gilt fuer diese Uhr gerade „Bewegungsdaten in Garmins Datei"? Dieselbe Regel wie im Config-Abruf; speicherarm nach
    dem zuletzt gemeldeten Gesamtspeicher der Uhr."""
    lowmem = d.mem_total_kb is not None and 0 < d.mem_total_kb <= LOWMEM_KB
    wege = _datenwege(db, d, d.mem_total_kb or None, None, record_mode)
    if "fitAccel" in wege:
        return bool(wege["fitAccel"])
    return _fit_accel_auto_ohne_gc(record_mode, lowmem)


@router.put("/{device_id}/fit-accel")
def set_device_fit_accel(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Bewegungsdaten in Garmins Aktivitaetsdatei fuer EINE Uhr: auto | on | off. Greift ab der naechsten Aufnahme nach
    dem naechsten Config-Abruf der Uhr (App-Start); Uhren vor 1.0.100 kennen den Schalter nicht."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    wahl = (body or {}).get("fit_accel")
    if wahl not in ("auto", "on", "off"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "fit_accel muss auto, on oder off sein")
    d.fit_accel = wahl
    db.commit()
    u = db.get(models.User, d.user_id)
    try:
        udef = (json.loads(u.settings_json) if u and u.settings_json else {}).get("record_mode", "full")
    except ValueError:
        udef = "full"
    return {"ok": True, "fit_accel": wahl, "fit_accel_jetzt": _fit_accel_jetzt(db, d, d.record_mode or udef)}


@router.put("/{device_id}/gnss-mode")
def set_device_gnss_mode(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """GNSS-Stufe (best|l1|two|gps) für EINE Uhr setzen — wie der Aufzeichnungsmodus.

    Mehr Satellitensysteme heißt bessere Abdeckung und mehr Akkuverbrauch; welche Seite wichtiger
    ist, weiß nur der Besitzer der Uhr. Greift beim nächsten App-Start (die Uhr holt /config),
    kein Uhr-Update nötig — aber erst ab Uhr-Version 1.0.77, ältere ignorieren den Wert.
    """
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    mode = (body or {}).get("gnss_mode")
    if mode not in GNSS_MODES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültige GNSS-Stufe")
    d.gnss_mode = mode
    db.commit()
    return {"ok": True, "gnss_mode": mode}


@router.put("/{device_id}/water-lock")
def set_device_water_lock(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Wassersperre (auto|on|off) fuer EINE Uhr setzen — wie Aufzeichnungsmodus und GNSS-Stufe.

    Warum abschaltbar: die Sperre nimmt die Bedienung weg, bis man eine Taste drueckt. Wer
    seine Uhr unter dem Neopren traegt oder ohnehin nur Tasten benutzt, will das nicht.
    Greift beim naechsten App-Start (die Uhr holt `/config`), kein Uhr-Update noetig.
    """
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    mode = (body or {}).get("water_lock")
    if mode not in WATER_LOCK_MODES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültige Wassersperre")
    d.water_lock = mode
    db.commit()
    return {"ok": True, "water_lock": mode}


@router.put("/{device_id}/accel-wakeup")
def set_device_accel_wakeup(
    device_id: int, body: dict,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Wake-up-Sensor (on|off|default) fuer EINE Uhr setzen — nur Wear OS, wirkt ab 1.2.33.

    "default" entfernt den Override; dann gilt wieder Konto-Einstellung bzw. globaler Standard.
    Das ist wichtig fuer die Einfuehrung: wer testet und zurueckstellt, soll spaeter automatisch
    mitziehen, wenn der Standard umgestellt wird, statt auf seinem Test-Wert festzusitzen.
    Greift beim naechsten Abgleich der Uhr (sie holt `/config`), kein Uhr-Update noetig.
    """
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gerät ist widerrufen")
    mode = (body or {}).get("accel_wakeup")
    if mode not in ACCEL_WAKEUP_MODES + ("default",):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger Wert")
    d.accel_wakeup = None if mode == "default" else mode
    db.commit()
    return {"ok": True, "accel_wakeup": d.accel_wakeup}


# GPS-Sparen: Voreinstellung an, wenn die Uhr wenig Ablage hat. Die Ablage folgt NICHT dem RAM
# (docs/WATCH-STORAGE.md: fenix 5X mit 1,25 MB RAM lief bei 180 KB voll und verlor jede Session nach
# ~11 min, Befund 09.10.2026) — deshalb zaehlt zuerst die GEMESSENE Ablage (diese Uhr oder ein Geraet
# desselben Modells), dann die Speicherklasse aus dem Katalog (96/128 KB).
GPS_SPAREN_ABLAGE_KB = 1000


def _gps_sparen_standard(db: Session, device: models.DeviceToken, model_id: str | None) -> bool:
    if device.platform != "garmin":
        return False
    if 0 < int(device.storage_full_kb or 0) < GPS_SPAREN_ABLAGE_KB:
        return True
    if device.part_number:
        kleinste = (db.query(func.min(models.DeviceToken.storage_full_kb))
                    .filter(models.DeviceToken.part_number == device.part_number,
                            models.DeviceToken.storage_full_kb > 0).scalar())
        if kleinste is not None and kleinste < GPS_SPAREN_ABLAGE_KB:
            return True
    return _seiten_klasse(_catalog_by_id().get(model_id) if model_id else None) in ("lite", "klassik")


def _gps_sparen(db: Session, device: models.DeviceToken, model_id: str | None) -> bool:
    """Wirksamer Wert: Einstellung der Uhr („Meine Uhren"), sonst die Voreinstellung."""
    if device.gps_sparen is not None:
        return bool(device.gps_sparen)
    return _gps_sparen_standard(db, device, model_id)


def _partmap() -> dict:
    """Geräte-Part-Number -> {id, name} (aus dem Build, watch/bin/partmap.json).
    Frisch gelesen (kleine Datei), damit Rebuilds sofort greifen."""
    try:
        p = get_settings().app_builds_dir / "partmap.json"
        if p.exists():
            return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        pass
    return {}


def _catalog_by_id() -> dict:
    """Geräte-ID -> Katalog-Eintrag (watch/bin/catalog.json, aus dem SDK erzeugt).
    Liefert u. a. `w`/`h`/`family` — damit kann die PWA Layouts in der ECHTEN Displaygröße
    der gepairten Uhr vorschauen. Frisch gelesen, damit Rebuilds sofort greifen."""
    try:
        p = get_settings().app_builds_dir / "catalog.json"
        if p.exists():
            return {d["id"]: d for d in json.loads(p.read_text()) if d.get("id")}
    except Exception:  # noqa: BLE001
        pass
    return {}


def _shape_from_family(family: str | None) -> str | None:
    """Katalog-`family` (z. B. "round-240x240", "semi-octagon-176x176") -> unsere Formen."""
    if not family:
        return None
    f = family.lower()
    if "semi" in f or "octagon" in f:
        return "semioctagon"
    if "rect" in f:
        return "rect"
    if "round" in f:
        return "round"
    return None


# ---------------------------------------------------------------- Dynamische Layouts ----
# Auslieferung der frei gestalteten Uhr-Layouts (F2 P2).
#
# WICHTIG (Entscheidung Jan, 2026-07-26): ein Absturz wirkt **nur für die betroffene Uhr**, NICHT
# global für alle Nutzer desselben Modells. Ein einzelnes Gerät kann aus vielen Gründen abstürzen;
# anderen Nutzern deshalb das Feature wegzunehmen wäre übergriffig. Die Modell-Statistik sammeln
# wir trotzdem — aber als DATENBASIS für eine spätere Entscheidung, was wir je Modell als
# Voreinstellung ausliefern. Und selbst dann darf ein Nutzer es für sich einschalten und testen.
#
# Tore, in dieser Reihenfolge:
#   1. Gerät stark genug — >= 512 KB watchApp-Budget (Katalog-Feld `mem`). Es gibt kein 256-KB-
#      Tier: 96 KB (5 Geräte, Lite-Build) und 128 KB (16, dort crashte 1.0.64 unter Dauerlast)
#      bekommen den Renderer bewusst nicht.
#   2. DIESE Uhr hat nicht WIEDERHOLT Abstürze gemeldet (`DeviceToken.layout_canary_count` <
#      CANARY_BLOCK_AT). Ein einzelner Absturz fängt die Uhr selbst ab (betroffene Sitzung
#      statisch) — er ist Statistik, keine Sperre. Erst der zweite blockt serverseitig, und auch
#      der nur, solange der Nutzer den Schalter nicht selbst auf „an" gestellt hat.
#   3. Nutzer hat es nicht abgeschaltet (`settings.layouts_enabled`, Default an).
#   4. Modell-Voreinstellung (`watch_model_flags.layouts_allowed`): NULL = erlaubt,
#      False = für dieses Modell per Default AUS (datenbasiert von uns gesetzt), True = erzwungen.
#      Ein `False` gilt nur, solange der Nutzer den Schalter nicht selbst angefasst hat — wer
#      bewusst einschaltet, bekommt Layouts trotzdem (Testen erlaubt).
LAYOUT_MIN_MEMORY = 524288      # Bytes watchApp-Budget
# Ab dem WIEVIELTEN gemeldeten Absturz sperrt der Server die Layouts für DIESE Uhr. 1 wäre falsch:
# die Uhr heilt einen Einzelfall selbst (eine Sitzung statisch), und ihre Meldung würde sie dann
# dauerhaft aussperren. Ab 2 (Wiederholung) sieht es nach echtem Problem aus.
CANARY_BLOCK_AT = 2
# HARTES Limit, das auch einen ausdruecklichen Opt-in ueberstimmt. Grund: `user_opted_in` hebt die
# Sperre oben komplett auf ("Testen erlaubt") — bei einem Absturz BEIM APP-START ist das eine Falle,
# denn dann ist die App gar nicht mehr bedienbar, der Schalter an der Uhr also unerreichbar, und
# Loeschen samt Neuinstallation hilft nicht, weil die Konfiguration vom Server kommt. Ab hier
# liefern wir keine Layouts mehr, bis der Nutzer den Zaehler im Profil zuruecksetzt.
CANARY_HARD_BLOCK_AT = 5
# Ein App-Start meldet „Store voll" zweimal (Sofortversuch + regulaerer Abruf). Innerhalb
# dieses Fensters zaehlt das als EIN Ereignis; das Volumen wird trotzdem uebernommen.
SF_DEBOUNCE_S = 60


def _neues_ereignis(db: Session, device: models.DeviceToken, spalte: str) -> bool:
    """Wird diese Meldung als NEUES Ereignis gezaehlt (gleiche Entprellung wie die Zaehler)? Sperrt die Zeile bis zum
    Commit — die zwei Abrufe eines App-Starts landen auf verschiedenen Workern und duerfen nicht beide loggen."""
    assert spalte in ("crash_at", "storage_full_at")
    return bool(db.execute(sa_text(
        f"SELECT ({spalte} IS NULL OR {spalte} < now() - make_interval(secs => :deb))"
        " FROM device_tokens WHERE id = :i FOR UPDATE"), {"i": device.id, "deb": SF_DEBOUNCE_S}).scalar())


def _absturz_loggen(db: Session, device: models.DeviceToken, art: str, phase: int | None = None,
                    kb: int | None = None) -> None:
    """Eine Zeile ins Absturz-Logbuch (models.DeviceCrash); committet der Aufrufer."""
    db.add(models.DeviceCrash(device_id=device.id, user_id=device.user_id, art=art, phase=phase, kb=kb,
                              app_version=device.app_version, part_number=device.part_number,
                              platform=device.platform))
    # Tageszaehlung je Modell, ohne Personenbezug (models.ModellAbsturzTag) — ueberlebt Loeschungen.
    db.execute(sa_text(
        "INSERT INTO modell_absturz_tag (tag, modell, platform, app_version, art, phase, anzahl)"
        " VALUES ((now() AT TIME ZONE 'UTC')::date, :m, :pf, :v, :a, :ph, 1)"
        " ON CONFLICT ON CONSTRAINT uq_modell_absturz_tag DO UPDATE SET anzahl = modell_absturz_tag.anzahl + 1"),
        {"m": (device.part_number or device.label or "?")[:120], "pf": (device.platform or "")[:16],
         "v": (device.app_version or "")[:20], "a": art, "ph": phase if phase is not None else -1})
# Ab diesem Budget darf eine Uhr Layouts ANFORDERN (`lay=1`), auch wenn wir sie nicht von selbst
# ausliefern.
#
# GEAENDERT 17.08.: war 131072. Die 128-KB-Klasse hat den Renderer seit der neuen ENG-Build-Stufe
# NICHT MEHR im Build (`(:nolayouts)`, s. watch/monkey.jungle) — sie war mit dem vollen Build aus
# dem Speicher gewachsen (FR55: 26 020 B frei) und fiel dabei still komplett aus, gemessen in
# docs/TODO.md. Ein Layout-Paket an diese Uhren waere jetzt reine Last ohne Wirkung: die Uhr
# ignoriert es, der Speicher ist trotzdem weg.
# Damit gibt es faktisch keine Anforderungs-Stufe mehr — >= 512 KB bekommt Layouts ohnehin von
# selbst. Die Konstante bleibt stehen, damit die Regel benannt ist und eine kuenftige mittlere
# Geraeteklasse sie wieder senken kann.
# KOSTET: Jans fenix 5 (128 KB) kann Layouts nicht mehr testen — genau die Uhr, deren Meldung die
# Anforderungs-Stufe urspruenglich begruendet hat. Bewusst: dieselbe Uhr steht mit 24 772 B frei
# in der Klasse, die gar nichts mehr aufgezeichnet hat.
LAYOUT_MIN_ON_REQUEST = 524288


def _catalog_entry(part_number: str | None) -> dict | None:
    """Katalog-Eintrag (inkl. `mem`) für eine gemeldete Part-Number."""
    if not part_number:
        return None
    m = _partmap().get(part_number)
    if not m:
        return None
    return _catalog_by_id().get(m["id"])


def _model_id(part_number: str | None) -> str | None:
    m = _partmap().get(part_number) if part_number else None
    return m["id"] if m else None


def _model_layouts_allowed(db: Session, model_id: str | None, user_opted_in: bool = False) -> bool:
    """VOREINSTELLUNG je Modell — kein globaler Kill-Switch.

    NULL/kein Eintrag = erlaubt. `False` heißt „für dieses Modell liefern wir es per Default nicht
    aus" (setzen wir datenbasiert, wenn die Statistik es hergibt) — greift aber NICHT, wenn der
    Nutzer den Schalter selbst angefasst hat: dann darf er testen. `True` = erzwungen.
    """
    if not model_id:
        return False
    flag = db.query(models.WatchModelFlag).filter_by(model_id=model_id).first()
    if flag is None or flag.layouts_allowed is None:
        return True
    if flag.layouts_allowed:
        return True
    return user_opted_in


def _model_canary_devices(db: Session, model_id: str | None) -> int:
    """Wie viele VERSCHIEDENE Uhren dieses Modells haben einen Absturz gemeldet. Rein
    informativ (Admin-Statistik) — daraus entscheiden WIR später über Voreinstellungen,
    es sperrt nichts automatisch."""
    if not model_id:
        return 0
    pns = [pn for pn, m in _partmap().items() if m.get("id") == model_id]
    if not pns:
        return 0
    return (db.query(func.count(models.DeviceToken.id))
            .filter(models.DeviceToken.part_number.in_(pns),
                    models.DeviceToken.layout_canary_count > 0).scalar() or 0)


# Unter dieser Grenze baut die Uhr die LITE-Stufe (monkey.jungle: `full;layouts;i18n` aus) —
# die Instinct-2-Familie und Descent G1 mit 96 KB; die 128-KB-Klasse ist die Mittelklasse.
LITE_MAX_MEMORY = 131072


def _seiten_klasse(cat_entry: dict | None) -> str | None:
    mem = (cat_entry or {}).get("mem") or 0
    if not mem:
        return None
    if mem >= LAYOUT_MIN_MEMORY:
        return "layouts"
    return "lite" if mem < LITE_MAX_MEMORY else "klassik"


def _als_klassik(eintrag: list) -> list:
    """Eine Seite in KLASSISCHE Form `[0,a,b,c]` bringen — fuer Uhren ohne Layout-Renderer.

    Klassisch bleibt klassisch. Ein eigenes Layout `[1, bg, [elemente]]` wird zu den ersten DREI
    Wertfeldern (Element-Typ 1, Feld-ID an Stelle 6), von oben nach unten und bei gleicher Hoehe
    von links nach rechts sortiert, jede ID nur einmal. So zeigt eine kleine Uhr dieselben Zahlen
    wie das Layout, nur in der klassischen Anordnung. Ein Layout ganz ohne Wertfeld (nur Text,
    Linien) wird zu Tempo — eine leere Seite hilft niemandem.
    """
    if not eintrag or eintrag[0] != 1:
        f = [int(x) for x in (eintrag[1:4] if eintrag and eintrag[0] == 0 else eintrag[:3])]
        return [0] + (f + [0, 0, 0])[:3]
    elemente = eintrag[2] if len(eintrag) > 2 and isinstance(eintrag[2], list) else []
    werte = []
    for e in elemente:
        if isinstance(e, list) and len(e) > 6 and int(e[0] or 0) == 1:
            try:
                werte.append((int(e[2] or 0), int(e[1] or 0), int(e[6] or 0)))
            except (TypeError, ValueError):
                continue
    ids: list = []
    for _, _, fid in sorted(werte):
        if fid and fid not in ids:
            ids.append(fid)
    ids = ids[:3] or [1]
    return [0] + (ids + [0, 0, 0])[:3]


def _layout_payload(l: models.WatchLayout) -> list:
    """Ein Layout kompakt: [1, bg_color, [element, …]]. Positionell und ohne String-Keys —
    die Uhr cached das Server-JSON im Object Store, und der läuft schnell voll."""
    try:
        elements = json.loads(l.elements or "[]")
    except ValueError:
        elements = []
    return [1, int(l.bg_color or 0), elements]


def _layouts_for_watch(db: Session, user_id: int, settings: dict) -> dict:
    """Seitenliste + Off-Foil/Pause in Uhr-Form. Klassische 3-Feld-Seite = [0,a,b,c],
    Layout-Seite = [1,bg,[elements]] — ein Tag-Byte vorneweg macht beides unterscheidbar."""
    from .. import standard_layouts as SL
    own = {l.id: l for l in db.query(models.WatchLayout).filter_by(user_id=user_id).all()}

    def aufloesen(ref, cat: str) -> list | None:
        """Layout-ID -> Uhr-Form: eigenes Layout oder (negative ID) Standard-Layout."""
        if not isinstance(ref, (int, float)):
            return None
        l = own.get(int(ref))
        if l is not None and l.category == cat:
            return _layout_payload(l)
        s = SL.nach_id(int(ref))
        if s is not None and s["category"] == cat:
            return SL.payload(s)
        return None

    # Nie selbst eingestellt -> Standard-Seiten aus der Community (standard_layouts.py)
    if SL.ist_standard(settings, "on_foil"):
        settings = {**settings, "pages": SL.ids("on_foil")}
    # Das Einzelfeld (`offFoil`/`pause`, liest z. B. 1.0.66) traegt die erste Seite des Satzes mit.
    if SL.ist_standard(settings, "off_foil"):
        settings = {**settings, "off_foil_pages": SL.ids("off_foil"), "off_foil_layout_id": SL.ids("off_foil")[0]}
    if SL.ist_standard(settings, "pause"):
        settings = {**settings, "pause_pages": SL.ids("pause"), "pause_layout_id": SL.ids("pause")[0]}

    def one(ref, cat: str, fallback: list) -> list:
        p = aufloesen(ref, cat)
        return p if p is not None else [0] + list(fallback)

    pages: list = []
    for item in (settings.get("pages") or settings.get("views") or [[1, 2, 0]]):
        if isinstance(item, list):
            f = [int(x) for x in item[:3]] + [0] * max(0, 3 - len(item))
            pages.append([0] + f)
        else:
            p = aufloesen(item, "on_foil")
            if p is not None:
                pages.append(p)
    if not pages:
        pages = [[0, 1, 2, 0]]
    # F3: je Zustand ein SATZ Seiten. `offFoil`/`pause` (Einzahl) bleiben für 1.0.66 im Store
    # erhalten und tragen den ersten Eintrag; `offFoilPages`/`pausePages` sind die vollen Listen,
    # die neuere Uhren lesen. Fehlt ein Satz, fällt es auf den Einzel-Screen zurück.
    def many(key: str, cat: str, fallback: list) -> list:
        raw = settings.get(key)
        out: list = []
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, list):
                    f = [int(x) for x in item[:3]] + [0] * max(0, 3 - len(item))
                    out.append([0] + f)
                else:
                    p = aufloesen(item, cat)
                    if p is not None:
                        out.append(p)
        return out or [fallback]

    off_one = one(settings.get("off_foil_layout_id"), "off_foil",
                  settings.get("off_foil_view") or [12, 17, 16])
    pause_one = one(settings.get("pause_layout_id"), "pause",
                    settings.get("pause_view") or [12, 20, 2])
    return {
        "pages": pages,
        "offFoilPages": many("off_foil_pages", "off_foil", off_one),
        "pausePages": many("pause_pages", "pause", pause_one),
        # Blättern in off_foil/pause auch durch die übrigen Seiten? Default an (s. settings).
        "browseAll": bool(settings.get("browse_all_pages", True)),
        "offFoil": off_one,
        "pause": pause_one,
    }


def _latest_garmin_version() -> str | None:
    """Version, die als „Update verfügbar" beworben werden darf: die im Connect-IQ-Store
    FREIGEGEBENE (`appmeta.garmin.latest`) — NICHT die zuletzt gebaute aus dem Katalog.

    Warum: `watch/bin` enthält auch Entwicklungsbuilds (wir bauen dort, um im Simulator zu
    testen). Als der Katalog die Quelle war, bewarb die Website prompt eine 1.0.66, die noch
    nicht einmal eingereicht war — Nutzer hätten einen ungetesteten Build installiert
    (von Jan gemeldet, 2026-07-26). Der Download selbst liefert weiterhin, was im Katalog
    liegt; beworben wird aber nur Freigegebenes.
    """
    v = _APP_META.get("garmin", {}).get("latest") or ""
    return v or None


def _version_lt(a: str, b: str) -> bool:
    """a < b für „1.0.28"-artige Versionen (numerischer Vergleich je Segment)."""
    def parts(s):
        return [int(x) for x in str(s).split(".") if x.isdigit()]
    pa, pb = parts(a), parts(b)
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return pa < pb


@router.post("/{device_id}/forget")
def forget_device(
    device_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Geraet WIRKLICH aus der Liste entfernen — nur wenn keine Session daran haengt.

    Warum es beides braucht (Nutzerfeedback 07.08.: „I have multiple watches recorded, one for
    each attempt of pairing, and I can't remove any from the list"): der Widerruf ist absichtlich
    ein Soft-Revoke, damit alte Sessions ihre Geraete-Zuordnung behalten. Fehlgeschlagene
    Pairing-Versuche haben aber NIE eine Session getragen — die duerfen ganz weg, sonst sammelt
    die Liste Karteileichen, die niemand loswird. Haengt eine Session dran, bleibt es beim
    Widerruf (409), damit die Zuordnung nicht verlorengeht.
    """
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    n = db.query(func.count(models.Session.id)).filter(models.Session.device_id == device_id).scalar() or 0
    if n:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{n} Sessions haengen an diesem Geraet")
    db.delete(d)
    db.commit()
    return {"ok": True, "deleted": True}


@router.post("/{device_id}/hide")
def hide_device(
    device_id: int, hidden: bool = True,
    user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Geraet aus der eigenen Liste ausblenden (oder wieder einblenden) — rein kosmetisch.

    Warum das neben `forget` und `revoke` noch gebraucht wird (Nutzerfeedback 07.08. + 11.08.,
    zwei verschiedene Melder): jedes erneute Pairing legt eine NEUE Zeile an, und Zeilen mit
    Sessions duerfen nicht geloescht werden, sonst verlieren die Sessions ihre Geraete-Zuordnung
    (Plattform-Statistiken). Ein Nutzer hatte dadurch 5 Eintraege fuer EINE Instinct 2, drei davon
    unloeschbar. Ausblenden loest genau das, ohne Daten zu verschieben.

    Bewusst KEIN Nebeneffekt auf die Funktion: die Uhr laedt weiter hoch, der Token bleibt gueltig.
    Wer eine Uhr wirklich abkoppeln will, widerruft sie (DELETE) — das ist eine andere Frage.
    """
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    d.hidden_at = datetime.now(timezone.utc) if hidden else None
    db.commit()
    return {"ok": True, "hidden": bool(d.hidden_at)}


@router.delete("/{device_id}")
def revoke_device(
    device_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Geräte-Verknüpfung widerrufen: Soft-Revoke (Zeitstempel). Token wird ungültig,
    der Record bleibt — alte Sessions behalten ihre Geräte-Zuordnung, dieselbe Uhr
    kann später mit neuem Pairing-Code wiederkommen."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    if d.revoked_at is None:
        d.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}


@router.post("/pairing-code", response_model=PairingCodeOut)
def create_pairing_code(
    user: models.User = Depends(current_user), db: Session = Depends(get_db)
) -> PairingCodeOut:
    """Eingeloggter Web-Nutzer erzeugt einen Code zum Eintippen in die Uhr."""
    # Eindeutigen Code finden (Kollision extrem unwahrscheinlich, aber sicher ist sicher).
    for _ in range(10):
        code = new_pairing_code()
        if not db.query(models.PairingCode).filter_by(code=code).first():
            break
    else:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not allocate code")

    expires = datetime.now(timezone.utc) + timedelta(minutes=PAIRING_TTL_MIN)
    pc = models.PairingCode(code=code, user_id=user.id, expires_at=expires)
    db.add(pc)
    db.commit()
    return PairingCodeOut(code=code, expires_at=expires)


@router.post("/pair", response_model=DeviceTokenOut)
def pair(
    body: PairIn, db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 300, "pair")),
) -> DeviceTokenOut:
    """Uhr löst den Code ein und erhält einen dauerhaften Device-Token. Kein JWT nötig."""
    pc = db.query(models.PairingCode).filter_by(code=body.code.upper()).first()
    now = datetime.now(timezone.utc)
    if pc is None or pc.used_at is not None or _aware(pc.expires_at) < now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")

    roh = new_token()
    device = models.DeviceToken(
        token=token_hash(roh), user_id=pc.user_id, label=body.label
    )
    pc.used_at = now
    db.add(device)
    db.flush()
    _gps_only_wenn_speicherarm(db, device)
    db.commit()
    db.refresh(device)
    return DeviceTokenOut(device_token=roh, user_id=device.user_id)


# --- Reverse-Pairing: Uhr zeigt Code, Web löst ihn ein, Uhr pollt auf den Token ---

@router.post("/pair-init", response_model=PairInitOut)
async def pair_init(
    request: Request,
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(20, 300, "pair_init")),
) -> PairInitOut:
    """Uhr (noch ohne Token) erzeugt einen Code zum Eintippen auf der Website +
    ein claim_token zum Pollen. Optionaler Body {label, platform}: die Uhr meldet ihre
    Plattform, damit sie beim Claim korrekt gelabelt wird (sonst Default „Garmin")."""
    # Body tolerant lesen — ältere Uhren (Garmin) schicken einen leeren/nicht-JSON-Body.
    label = platform = old_token = None
    try:
        data = await request.json()
        if isinstance(data, dict):
            label = (str(data["label"])[:120] if data.get("label") else None)
            platform = (str(data["platform"])[:16] if data.get("platform") else None)
            # Bisheriges Token einer schon verbundenen Uhr (Konto-Wechsel) -> s. pair_poll.
            # Nur als Hash ablegen (S-016): es ist ein gueltiges Geraete-Token.
            old_token = (token_hash(str(data["old_token"])[:64]) if data.get("old_token") else None)
    except Exception:  # noqa: BLE001
        pass
    for _ in range(10):
        code = new_pairing_code()
        if not db.query(models.DevicePairing).filter_by(code=code).first():
            break
    else:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not allocate code")
    expires = datetime.now(timezone.utc) + timedelta(minutes=PAIRING_TTL_MIN)
    p = models.DevicePairing(code=code, claim_token=new_token(), expires_at=expires,
                             label=label, platform=platform, old_token=old_token)
    db.add(p)
    db.commit()
    db.refresh(p)
    return PairInitOut(code=p.code, claim_token=p.claim_token, expires_at=expires)


@router.post("/pair-claim")
def pair_claim(
    body: PairClaimIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 900, "pair-claim-ip")),
) -> dict:
    """Eingeloggter Web-Nutzer löst den auf der Uhr angezeigten Code ein -> verknüpft die Uhr.

    Rate-Limit je Konto (Security-Review 29.10.2026): die Codes haben ~30 Bit und gelten 15 min; ohne
    Grenze liessen sie sich durchprobieren, und ein Treffer koppelte eine FREMDE Uhr ans eigene Konto
    (GPS, Puls und Position des Opfers landeten dort). Je IP zusaetzlich ueber `rate_limit` am Router."""
    enforce_user_tiers(db, user.id, [(10, 900), (20, 3600)], "pair-claim",
                       "Zu viele Versuche. Bitte kurz warten und erneut versuchen.")
    p = db.query(models.DevicePairing).filter_by(code=body.code.strip().upper()).first()
    now = datetime.now(timezone.utc)
    if p is None or _aware(p.expires_at) < now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger oder abgelaufener Code")
    if p.device_token is not None and p.user_id is not None and p.user_id != user.id:
        # Frueher {ok: true, already: true} — das Opfer haette „verbunden" gelesen, waehrend seine Uhr
        # an einem fremden Konto hing. Gleiche Meldung wie ein falscher Code: nichts verraten.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ungültiger oder abgelaufener Code")
    if p.device_token is not None:
        vorhanden = (db.query(models.DeviceToken)
                     .filter(models.DeviceToken.token.in_(token_kandidaten(p.device_token))).first())
        return {"ok": True, "already": True, "platform": p.platform,
                "device_id": vorhanden.id if vorhanden and vorhanden.user_id == user.id else None}
    # Label/Plattform bevorzugt von der Uhr (pair-init), sonst vom Web-Body, sonst Default „Garmin"
    # (historisch: einzige Reverse-Pairing-Uhr war Garmin).
    roh = new_token()
    device = models.DeviceToken(
        token=token_hash(roh), user_id=user.id,
        label=p.label or body.label or "Garmin",
        platform=p.platform,
    )
    db.add(device)
    db.flush()
    _gps_only_wenn_speicherarm(db, device)
    # Roh, weil die Uhr es per pair-poll abholen muss; die Zeile gilt PAIRING_TTL_MIN, danach
    # leert pair_poll/aufraeumen das Feld (S-016).
    p.device_token = roh
    p.user_id = user.id
    db.commit()
    # `platform` mitgeben, damit die Weboberflaeche direkt unter der Erfolgsmeldung sagen kann, was
    # sich fuer GENAU DIESE Uhr einstellen laesst (Jan, 17.08.). Die Stellschrauben sind je
    # Plattform verschieden: Satellitensysteme gibt es nur bei Garmin, und Amazfit uebernimmt den
    # Aufzeichnungsmodus (noch) gar nicht — `watch-zepp/app-side/index.js` reicht nur `language`,
    # `latestVersion`, `pauseView`, `layoutsOn`, `layouts` und `pages` durch.
    # `device_id`: damit die Oberflaeche per /pair-confirmed/{id} warten kann, bis die UHR das
    # Token wirklich abgeholt hat — „verbunden" erst dann (Jan, 14.10.2026, s. pair_confirmed).
    return {"ok": True, "label": device.label, "platform": device.platform, "device_id": device.id}


# --- Laeuft gerade eine Aufnahme? (Jan, 14.10.2026) ---
# „Ich hab das Handy schon verpackt / die Uhr unterm Neo — nimmt es auf?" Beantwortet aus den
# Live-Uploads: Status `live` setzt nur /ingest/.../analyze, und das rufen nur Recorder WAEHREND
# der Aufnahme (Handy-Recorder mit Live-Upload, Garmin in der Pause). Ein nachtraeglicher Upload
# einer fertigen Session bleibt `recording` und taucht hier nicht auf.
LIVE_FENSTER_MIN = 30          # aelter -> gilt nicht mehr als laufend (vergessen/abgebrochen)
LIVE_AKTIV_S = 180             # juengster Chunk so frisch -> „nimmt gerade auf"


def _laufende_aufnahmen(db: Session, user_id: int) -> list[dict]:
    jetzt = datetime.now(timezone.utc)
    letzte = (
        db.query(models.IngestChunk.session_id, func.max(models.IngestChunk.received_at))
        .join(models.Session, models.Session.id == models.IngestChunk.session_id)
        .filter(models.Session.user_id == user_id, models.Session.status == "live",
                models.Session.started_at > jetzt - timedelta(hours=14))
        .group_by(models.IngestChunk.session_id)
        .all()
    )
    out = []
    for sid, zuletzt in letzte:
        if zuletzt is None:
            continue
        zuletzt = _aware(zuletzt)
        alter = (jetzt - zuletzt).total_seconds()
        if alter > LIVE_FENSTER_MIN * 60:
            continue
        s = db.get(models.Session, sid)
        d = db.get(models.DeviceToken, s.device_id) if s.device_id else None
        out.append({
            "session_id": s.id,
            "placement": s.placement,
            "device": geraete_label(d.label, d.platform) if d else None,
            "started_at": _aware(s.started_at).isoformat(),
            "last_data_at": zuletzt.isoformat(),
            "last_data_age_s": int(alter),
            # frisch = Daten kommen laufend; sonst pausiert/Netz weg (Garmin sendet nur in der Pause)
            "active": alter <= LIVE_AKTIV_S,
        })
    out.sort(key=lambda r: r["last_data_age_s"])
    return out


UHR_AKTIV_MIN = 60   # so lange nach der letzten Meldung gilt eine Uhr als „vermutlich am Aufnehmen"


def _uhren_status(db: Session, user_id: int) -> list[dict]:
    """Garmin & Co. senden waehrend der Aufnahme nichts. Der Rest laesst sich trotzdem lesen (Jan,
    14.10.2026): die Uhr meldet sich beim App-Start (Config-Abruf), in der Pause und beim Upload.
    Meldung in der letzten Stunde und seitdem KEINE fertig hochgeladene Session -> die App lief
    zuletzt, vermutlich wird aufgenommen. Wurde danach hochgeladen -> fertig, nimmt nicht auf.
    Eine Vermutung, keine Messung — die Oberflaeche sagt das auch so."""
    jetzt = datetime.now(timezone.utc)
    devs = (db.query(models.DeviceToken)
            .filter(models.DeviceToken.user_id == user_id, models.DeviceToken.revoked_at.is_(None),
                    models.DeviceToken.last_seen_at > jetzt - timedelta(minutes=UHR_AKTIV_MIN))
            .all())
    out = []
    for d in devs:
        if (d.label or "") == "Phone":
            continue                     # Handy-Recorder: der laeuft ueber _laufende_aufnahmen
        seen = _aware(d.last_seen_at)
        letzte = (db.query(models.Session)
                  .filter(models.Session.device_id == d.id)
                  .order_by(models.Session.started_at.desc()).first())
        hochgeladen = False
        # Laeuft gerade ein UPLOAD (Session `recording`, angelegt oder beliefert um die letzte
        # Meldung herum)? Dann pumpt niemand — Garmin sperrt das Netz waehrend der Aufnahme, eine
        # Uhr, die hochlaedt, nimmt also nicht auf. Ohne das zaehlte jeder Upload kurz als
        # „gerade am Pumpen" (gesehen 14.10. an einer Instinct 3).
        if letzte is not None and letzte.status == "recording":
            beginn = _aware(letzte.created_at) if getattr(letzte, "created_at", None) else None
            zuletzt_rx = (db.query(func.max(models.IngestChunk.received_at))
                          .filter(models.IngestChunk.session_id == letzte.id).scalar())
            marke = max([t for t in (beginn, _aware(zuletzt_rx) if zuletzt_rx else None) if t is not None],
                        default=None)
            if marke is not None and marke >= seen - timedelta(minutes=2):
                hochgeladen = True
        if letzte is not None and letzte.status not in ("recording", "live"):
            # Abschluss-Zeit ~ juengster Chunk dieser Session
            zuletzt = (db.query(func.max(models.IngestChunk.received_at))
                       .filter(models.IngestChunk.session_id == letzte.id).scalar())
            # die Meldung WAR der Upload (Upload aktualisiert last_seen) -> fertig
            hochgeladen = zuletzt is not None and _aware(zuletzt) >= seen - timedelta(minutes=2)
        live = letzte is not None and letzte.status == "live"
        # App danach ohne Aufnahme verlassen (die Meldung kam als letzte) -> nimmt nicht auf
        if d.app_closed_at is not None and _aware(d.app_closed_at) >= seen - timedelta(seconds=5) and not live:
            continue
        out.append({
            "device_id": d.id,
            "device": geraete_label(d.label, d.platform),
            "last_seen_at": seen.isoformat(),
            "last_seen_age_s": int((jetzt - seen).total_seconds()),
            # uploaded = zuletzt eine fertige Session hochgeladen · paused = Live-Sync aus der Pause ·
            # probably_recording = App lief zuletzt, seitdem nichts hochgeladen
            "state": "uploaded" if hochgeladen else ("paused" if live else "probably_recording"),
        })
    out.sort(key=lambda r: r["last_seen_age_s"])
    return out


ZAEHLER_FENSTER_MIN = 120   # Startseite/Pause/Upload: so lange zaehlt eine Uhr nach ihrer letzten Meldung
ZAEHLER_NACH_ZU_MIN = 30    # nach „App verlassen" noch so lange (einpacken, heimfahren)


def _aktive_nutzer(db: Session) -> set[int]:
    """Die Nutzer hinter „N gerade am Pumpen" (s. `gerade_aktiv`) — auch Grundlage der gruenen
    Spots auf der Karte (`aktive_spots`)."""
    jetzt = datetime.now(timezone.utc)
    nutzer: set[int] = set()
    for d in (db.query(models.DeviceToken)
              .filter(models.DeviceToken.revoked_at.is_(None),
                      models.DeviceToken.last_seen_at > jetzt - timedelta(minutes=ZAEHLER_FENSTER_MIN))
              .all()):
        if (d.label or "") == "Phone":
            continue
        zu = _aware(d.app_closed_at) if d.app_closed_at else None
        if zu is not None and zu >= _aware(d.last_seen_at) - timedelta(seconds=5) \
                and zu < jetzt - timedelta(minutes=ZAEHLER_NACH_ZU_MIN):
            continue
        nutzer.add(d.user_id)
    for (u,) in db.query(models.Session.user_id).filter(
            models.Session.status == "live",
            models.Session.started_at > jetzt - timedelta(hours=14)).distinct():
        if u not in nutzer and _laufende_aufnahmen(db, u):
            nutzer.add(u)
    if not nutzer:
        return nutzer
    # Wer nachweislich NICHT an einem Spot ist, faellt raus (Jan, 15.10.2026): Position fern von
    # jedem Spot, zuletzt eine Session ohne Laeufe hochgeladen oder sie geloescht (s. `_zustand`).
    spots = _spots_mit_ort(db)
    return {u for u in nutzer if _zustand(db, u, spots)[0]}


def gerade_aktiv(db: Session) -> int:
    """Wie viele Nutzer pumpen gerade vermutlich? (Jan, 14.10.2026: Zusatz in Statistikzeile + Sessions.)

    Gezaehlt wird ein Nutzer, wenn sein Handy-Recorder live hochlaedt ODER sich eine seiner Uhren in
    den letzten 2 Stunden gemeldet hat (App-Start, Pause, Upload — alles zaehlt) und die App nicht
    vor mehr als 30 Minuten verlassen wurde. 2 h, weil Garmin waehrend der Aufnahme nichts sendet und
    41 % der Garmin-Sessions laenger als 1 h sind (90 % unter 115 min, Messung 14.10.); 30 min nach
    dem Verlassen fuer „bin noch am See, packe ein". Eine Schaetzung, keine Messung.
    Der Profil-Schalter „auf der Spot-Karte zeigen" wirkt hier NICHT (Jan: „im Gesamtzaehler dann
    trotzdem, nur das was jemanden zuordnen koennte nicht")."""
    return len(_aktive_nutzer(db))


# --- Gruene Spots auf der Karte (Jan, 14.10.2026) ---------------------------------------------
# „Gerade aktiv" an einem Spot zu zeigen verraet bei kleinen Spots, WER am Wasser ist (und damit
# nicht zu Hause): 375 von 501 Spots hatten in 90 Tagen genau EINEN Fahrer. Darum zwei Stufen:
#   * Ein Spot wird einzeln gruen, wenn dort in 180 Tagen mind. SPOT_MIN_FAHRER verschiedene
#     Leute gefahren sind (damals 20 Spots, gut ein Viertel aller Sessions).
#   * Kleinere Spots melden nur ueber eine feste Kachel (~50 km): sie wird aktiv, wenn ihre
#     kleinen Spots zusammen MEHR als KACHEL_MIN_FAHRER Fahrer in 90 Tagen hatten. Die Karte
#     faerbt damit nur BUENDEL, nie einen kleinen Spot selbst. Fest an Kacheln statt an den
#     Buendeln der Karte, weil die im Browser je Zoom entstehen: ein Buendel-Schwellwert liesse
#     sich durch Hineinzoomen auf den einen kleinen Spot zurueckrechnen.
# Wer im Profil „auf der Spot-Karte zeigen" abschaltet, faellt hier ganz heraus.
# Welcher Spot? Der Spot der laufenden Handy-Aufnahme, sonst der Spot der letzten Session
# (traf im Bestand 79 %: 2244 von 2837 Sessions lagen am selben Spot wie die vorige).
SPOT_MIN_FAHRER = 4
SPOT_FENSTER_TAGE = 180
KACHEL_MIN_FAHRER = 5          # „mehr als 5"
KACHEL_FENSTER_TAGE = 90
KACHEL_LAT = 0.45              # ~50 km
KACHEL_LON = 0.65              # ~50 km auf 45° N
_AKTIV_CACHE: tuple[float, dict] | None = None


def _kachel(lat: float, lon: float) -> tuple[int, int]:
    import math
    return (math.floor(lat / KACHEL_LAT), math.floor(lon / KACHEL_LON))


def _zeigt_sich(user: models.User | None) -> bool:
    if user is None:
        return False
    try:
        return bool((json.loads(user.settings_json or "{}") or {}).get("show_active_spot", True))
    except ValueError:
        return True


POS_RADIUS_KM = 1.0      # Position (Uhr-Startbildschirm, Handy-Aufnahme) gehoert zu einem Spot bis hier
SIGNAL_FENSTER_H = 14    # aelter begonnene Sessions sind kein Hinweis auf „gerade"


def _spots_mit_ort(db: Session) -> dict[int, models.Spot]:
    return {sp.id: sp for sp in db.query(models.Spot)
            .filter(models.Spot.merged_into.is_(None), models.Spot.lat.isnot(None),
                    models.Spot.lon.isnot(None)).all()}


def _spots_fuer_position(db: Session, spots: dict[int, models.Spot] | None = None) -> dict[int, models.Spot]:
    """Nur Spots, an denen mindestens eine GUELTIGE Session haengt (`spots.gueltig_fuer_spot`).
    Verwaiste Spot-Zeilen (alte geloeschte Test-Sessions, z. B. „Burgweiler 3" neben Jans Wohnort,
    16.10.2026: 32 von 654) duerfen eine Position nie zu „pumpt gerade" machen."""
    from ..spots import gueltig_fuer_spot
    spots = spots if spots is not None else _spots_mit_ort(db)
    ids = {sid for (sid,) in db.query(models.Session.spot_id)
           .filter(models.Session.spot_id.isnot(None), gueltig_fuer_spot()).distinct()}
    return {k: v for k, v in spots.items() if k in ids}


def _naechster_spot(lat: float, lon: float, spots: dict[int, models.Spot],
                    radius_km: float = POS_RADIUS_KM) -> int | None:
    import math
    best, dist = None, radius_km
    for sp in spots.values():
        d = math.hypot((sp.lat - lat) * 111.0, (sp.lon - lon) * 111.0 * math.cos(math.radians(lat)))
        if d <= dist:
            best, dist = sp.id, d
    return best


def _bis_ziel(db: Session, sid: int | None, spots: dict[int, models.Spot]) -> int | None:
    for _ in range(5):   # zusammengelegte Spots bis zum Ziel verfolgen
        if sid is None or sid in spots:
            break
        sp = db.get(models.Spot, sid)
        sid = sp.merged_into if sp is not None else None
    return sid if sid in spots else None


def _zustand(db: Session, uid: int, spots: dict[int, models.Spot]) -> tuple[bool, int | None]:
    """(zaehlt als „gerade am Pumpen", Spot) eines Nutzers, der sich zuletzt gemeldet hat.

    Jans Regeln (15.10.2026), in dieser Reihenfolge:
      1. Laufende Handy-Aufnahme mit GPS: Spot <= 1 km um die letzte Position, sonst zaehlt er NICHT.
      2. Sonst gewinnt das JUENGSTE Signal der letzten Stunden:
         * Positionsmeldung einer Uhr beim ersten GPS-Fix im Startbildschirm (`pos_at`): Spot <= 1 km
           oder — kein Spot in der Naehe — zaehlt nicht (Emulator zu Hause).
         * eine hochgeladene Session (`created_at`): ihr Spot; geloescht oder 0 erkannte Laeufe ->
           zaehlt sofort nicht mehr; Laeufe, aber kein bekannter Spot -> zaehlt, ohne Spot.
           Noch nicht analysiert -> kein Signal (die Analyse braucht Sekunden).
      3. Kein Signal (alte Uhr-Apps ohne Positionsmeldung, noch kein Upload): wie bisher der Spot
         der letzten Session."""
    from .. import storage
    jetzt = datetime.now(timezone.utc)
    seit = jetzt - timedelta(hours=SIGNAL_FENSTER_H)
    pos_spots = None   # erst bei Bedarf (eine Abfrage ueber alle Sessions)
    live = (db.query(models.Session)
            .filter(models.Session.user_id == uid, models.Session.status == "live",
                    models.Session.deleted.isnot(True), models.Session.started_at > seit)
            .order_by(models.Session.started_at.desc()).first())
    if live is not None and _laufende_aufnahmen(db, uid):
        if live.spot_id in spots:
            return True, live.spot_id
        try:
            gps = storage.load_gps(live.session_uuid) or []
        except Exception:   # noqa: BLE001 - die Karte darf daran nie scheitern
            gps = []
        if gps:
            sid = _naechster_spot(float(gps[-1][1]), float(gps[-1][2]), _spots_fuer_position(db, spots))
            return sid is not None, sid

    fenster = jetzt - timedelta(minutes=ZAEHLER_FENSTER_MIN)
    signale: list[tuple[datetime, bool, int | None]] = []
    for d in (db.query(models.DeviceToken)
              .filter(models.DeviceToken.user_id == uid, models.DeviceToken.revoked_at.is_(None),
                      models.DeviceToken.pos_at > fenster).all()):
        sid = _bis_ziel(db, d.pos_spot_id, spots)
        if sid is not None:
            if pos_spots is None:
                pos_spots = _spots_fuer_position(db, spots)
            if sid not in pos_spots:
                sid = None             # Spot inzwischen ohne gueltige Session (verwaist)
        signale.append((_aware(d.pos_at), sid is not None, sid))
    for s, num_runs in (db.query(models.Session, models.AnalysisResult.num_runs)
                        .outerjoin(models.AnalysisResult, models.AnalysisResult.session_id == models.Session.id)
                        .filter(models.Session.user_id == uid, models.Session.created_at > fenster,
                                models.Session.started_at > seit, models.Session.merged_into.is_(None),
                                models.Session.status != "live")
                        .all()):
        if s.deleted:
            signale.append((_aware(s.created_at), False, None))
        elif num_runs is None:
            continue                       # noch nicht analysiert
        elif num_runs == 0:
            signale.append((_aware(s.created_at), False, None))
        else:
            signale.append((_aware(s.created_at), True, _bis_ziel(db, s.spot_id, spots)))
    if signale:
        _t, aktiv, sid = max(signale, key=lambda x: x[0])
        return aktiv, sid

    letzte = (db.query(models.Session.spot_id)
              .filter(models.Session.user_id == uid, models.Session.deleted.isnot(True),
                      models.Session.spot_id.isnot(None))
              .order_by(models.Session.started_at.desc()).first())
    return True, _bis_ziel(db, letzte[0] if letzte else None, spots)


def _spot_des_nutzers(db: Session, uid: int, spots: dict[int, models.Spot]) -> int | None:
    """Der Spot, an dem der Nutzer gerade vermutlich pumpt (Regeln: `_zustand`)."""
    return _zustand(db, uid, spots)[1]


def aktive_spots(db: Session) -> dict:
    """{"spots": [ids einzeln gruener Spots], "area": [ids kleiner Spots in aktiven Kacheln]}.
    60 s im Speicher — die Karte fragt alle 2 Minuten, die Abfrage liest alle Spots."""
    import time
    global _AKTIV_CACHE
    if _AKTIV_CACHE is not None and time.monotonic() - _AKTIV_CACHE[0] < 60:
        return _AKTIV_CACHE[1]
    spots = _spots_mit_ort(db)
    nutzer_spots = []
    for uid in _aktive_nutzer(db):
        if not _zeigt_sich(db.get(models.User, uid)):
            continue
        sid = _spot_des_nutzers(db, uid, spots)
        if sid is not None:
            nutzer_spots.append(sid)
    daten = _gruen(db, spots, nutzer_spots, datetime.now(timezone.utc))
    _AKTIV_CACHE = (time.monotonic(), daten)
    return daten


def _gruen(db: Session, spots: dict[int, models.Spot], nutzer_spots: list[int], jetzt: datetime) -> dict:
    """Die Regeln oben (einzeln gruen ab SPOT_MIN_FAHRER, sonst nur die Kachel) auf eine Liste von
    Spots angewandt — einer je aktivem Nutzer. Die Fahrer-Fenster zaehlen ab `jetzt`."""
    def fahrer(tage: int) -> dict[int, set[int]]:
        out: dict[int, set[int]] = {}
        for sid, uid in (db.query(models.Session.spot_id, models.Session.user_id)
                         .filter(models.Session.deleted.isnot(True), models.Session.spot_id.isnot(None),
                                 models.Session.started_at >= jetzt - timedelta(days=tage),
                                 models.Session.started_at <= jetzt)
                         .distinct().all()):
            out.setdefault(sid, set()).add(uid)
        return out

    gross = {sid for sid, u in fahrer(SPOT_FENSTER_TAGE).items()
             if len(u) >= SPOT_MIN_FAHRER and sid in spots}
    kachel_fahrer: dict[tuple[int, int], set[int]] = {}
    kachel_spots: dict[tuple[int, int], list[int]] = {}
    for sid, u in fahrer(KACHEL_FENSTER_TAGE).items():
        if sid in spots and sid not in gross:
            kachel_fahrer.setdefault(_kachel(spots[sid].lat, spots[sid].lon), set()).update(u)
    for sid, sp in spots.items():
        if sid not in gross:
            kachel_spots.setdefault(_kachel(sp.lat, sp.lon), []).append(sid)

    gruen: set[int] = set()
    kacheln: set[tuple[int, int]] = set()
    for sid in nutzer_spots:
        if sid not in spots:
            continue
        if sid in gross:
            gruen.add(sid)
        else:
            k = _kachel(spots[sid].lat, spots[sid].lon)
            if len(kachel_fahrer.get(k, ())) > KACHEL_MIN_FAHRER:
                kacheln.add(k)
    return {"spots": sorted(gruen),
            "area": sorted(s for k in kacheln for s in kachel_spots.get(k, []))}


def aktive_spots_um(db: Session, zeit: datetime) -> dict:
    """Gruene Spots und „gerade am Pumpen" zu einem Zeitpunkt in der VERGANGENHEIT — fuer den
    Demo-Modus (Jan, 20.10.2026: „ein paar aktive spots … replayen … als gerade viele spots
    gleichzeitig aktiv waren"). Dieselben Regeln wie live (`_gruen`, Profil-Schalter
    „auf der Spot-Karte zeigen"); aktiv ist hier, wer zu `zeit` eine Session laufen hatte —
    die Signale der Live-Regel (Positionsmeldung, App verlassen) gibt es rueckwirkend nicht."""
    S = models.Session
    spots = _spots_mit_ort(db)
    laufend = (db.query(S.user_id, S.spot_id)
               .filter(S.deleted.isnot(True), S.merged_into.is_(None), S.started_at <= zeit, S.ended_at > zeit,
                       S.ended_at - S.started_at < timedelta(hours=6),
                       (S.data_quality.is_(None)) | (S.data_quality == "ok"))
               .order_by(S.started_at).all())
    je_nutzer: dict[int, int | None] = {}
    for uid, sid in laufend:
        je_nutzer[uid] = sid             # spaeter begonnene gewinnt
    nutzer_spots = [sid for uid, sid in ((u, _bis_ziel(db, s, spots)) for u, s in je_nutzer.items())
                    if sid is not None and _zeigt_sich(db.get(models.User, uid))]
    return {**_gruen(db, spots, nutzer_spots, zeit), "pumping_now": len(je_nutzer)}


@router.post("/app-closed")
def app_geschlossen(
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    """Die Uhr-App wurde ohne laufende Aufnahme verlassen (Garmin ab 1.0.93, best effort)."""
    device.app_closed_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.post("/position")
def position(
    body: dict,
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    """Erster GPS-Fix im Startbildschirm der Uhr (Jan, 15.10.2026), einmal je App-Start.

    Gespeichert wird nur WANN und welcher Spot (<= 1 km) — die Koordinaten nicht. Kein Spot in der
    Naehe -> der Nutzer zaehlt nicht als „gerade am Pumpen" (s. `_zustand`). Antwort `spot`: ob einer
    gefunden wurde (fuer Tests; die Uhren werten sie nicht aus)."""
    try:
        lat, lon = float(body.get("lat")), float(body.get("lon"))
    except (TypeError, ValueError):
        raise HTTPException(422, "lat/lon fehlen")
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0) or (lat == 0.0 and lon == 0.0):
        raise HTTPException(422, "lat/lon ungueltig")
    device.pos_at = datetime.now(timezone.utc)
    device.pos_spot_id = _naechster_spot(lat, lon, _spots_fuer_position(db))
    db.commit()
    return {"ok": True, "spot": device.pos_spot_id is not None}


@router.get("/live")
def meine_laufenden(
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Eigene, gerade laufende Aufnahmen (Website/Apps: „dein Handy nimmt auf, seit …") und der
    vermutete Zustand der Uhren (s. _uhren_status)."""
    return {"sessions": _laufende_aufnahmen(db, user.id), "watches": _uhren_status(db, user.id)}


@router.get("/live-status")
def laufende_fuer_geraet(
    device: models.DeviceToken = Depends(current_device),
    db: Session = Depends(get_db),
) -> dict:
    """Dasselbe fuer ein Geraet mit Device-Token — damit die Uhr fragen kann, ob der Handy-Recorder
    desselben Kontos laeuft. Die eigene Aufnahme des fragenden Geraets ist nicht dabei."""
    rows = [r for r in _laufende_aufnahmen(db, device.user_id)
            if db.get(models.Session, r["session_id"]).device_id != device.id]
    return {"sessions": rows, "phone_active": any(r["active"] and r["placement"] == "phone" for r in rows),
            "phone_rec": _handy_rec_fuer_uhr(rows)}


def _handy_rec_fuer_uhr(rows: list[dict]) -> dict:
    """Kompakt fuer die Uhr-Startseite (Garmin 1.0.93): state 0 = nichts anzeigen, 1 = Handy nimmt
    auf, 2 = Handy-Aufnahme laeuft, aber seit ago_min Minuten keine Daten (Funkloch)."""
    handy = [r for r in rows if r["placement"] == "phone"]
    if not handy:
        return {"state": 0, "ago_min": 0}
    r = handy[0]   # juengste Daten zuerst (s. _laufende_aufnahmen)
    return {"state": 1 if r["active"] else 2, "ago_min": r["last_data_age_s"] // 60}


def handy_rec_fuer_config(db: Session, device: models.DeviceToken) -> dict:
    """Fuer /devices/config: dieselbe Angabe, damit die Uhr sie schon beim App-Start kennt."""
    rows = [r for r in _laufende_aufnahmen(db, device.user_id)
            if db.get(models.Session, r["session_id"]).device_id != device.id]
    return _handy_rec_fuer_uhr(rows)


@router.get("/pair-confirmed/{device_id}")
def pair_confirmed(
    device_id: int,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Hat die Uhr das beim Einloesen angelegte Token abgeholt (pair-poll) oder schon benutzt?

    Bis zum 14.10.2026 meldete die Website „verbunden", sobald der CODE eingeloest war — ob die Uhr
    das Token je abholte, sah niemand. Eine schon verbundene Garmin-Uhr fragte beim Neu-Verbinden
    gar nicht nach (Fehler bis 1.0.92), der Code blieb auf der Uhr stehen, die Website zeigte
    trotzdem Erfolg. Jetzt wartet die Oberflaeche auf dieses Signal."""
    d = db.get(models.DeviceToken, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    return {"confirmed": d.last_seen_at is not None}


@router.post("/mint", response_model=DeviceTokenOut)
def mint_device(
    label: str = "Watch",
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit(20, 300, "mint")),
) -> DeviceTokenOut:
    """Companion-App (eingeloggt) mintet direkt ein Device-Token für die gekoppelte Uhr.
    Apple: per WatchConnectivity auf die Uhr geschoben; Wear: per Wearable Data Layer.
    So entfällt das Code-Tippen ganz (plattform-gerechtes Pairing)."""
    roh = new_token()
    device = models.DeviceToken(token=token_hash(roh), user_id=user.id, label=label[:40])
    db.add(device)
    db.flush()
    # Entdoppeln: Companion-Apps minten teils mehrfach (Race beim App-Start / spontane
    # 401-Recovery) -> pro Nutzer sammelten sich gleichnamige Karteileichen. Das frisch
    # geminte Token gewinnt (es wird gleich auf die Uhr gepusht); ältere gleichnamige,
    # nie benutzte (0 Sessions) und nicht widerrufene Tokens werden soft-widerrufen.
    # Tokens mit echten Sessions bleiben unangetastet (Historie/Zuordnung).
    has_sessions = (
        db.query(models.Session.id)
        .filter(models.Session.device_id == models.DeviceToken.id)
        .exists()
    )
    stale = (
        db.query(models.DeviceToken)
        .filter(
            models.DeviceToken.user_id == user.id,
            models.DeviceToken.label == device.label,
            models.DeviceToken.id != device.id,
            models.DeviceToken.revoked_at.is_(None),
            ~has_sessions,
        )
        .all()
    )
    now = datetime.now(timezone.utc)
    for t in stale:
        t.revoked_at = now
    db.commit()
    return DeviceTokenOut(device_token=roh, user_id=device.user_id)


@router.get("/pair-poll", response_model=PairPollOut)
def pair_poll(
    claim_token: str,
    db: Session = Depends(get_db),
) -> PairPollOut:
    """Uhr pollt: sobald der Web-Nutzer den Code eingelöst hat, kommt hier der Device-Token.
    Bewusst OHNE Rate-Limit: ältere Uhr-Apps pollen aggressiv (kein Backoff) und liefen sonst
    in 429 (Feldtest) — der Request ist billig (ein indexierter Lookup)."""
    p = db.query(models.DevicePairing).filter_by(claim_token=claim_token).first()
    now = datetime.now(timezone.utc)
    if p is None or _aware(p.expires_at) < now:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pairing nicht gefunden/abgelaufen")
    if p.device_token is not None:
        # Abholen = die Uhr hat sich gemeldet: Bestaetigung fuer die Website (pair_confirmed).
        # Nur beim ersten Mal setzen; danach pflegt current_device den Zeitstempel.
        d = (db.query(models.DeviceToken)
             .filter(models.DeviceToken.token.in_(token_kandidaten(p.device_token))).first())
        if d is not None and d.last_seen_at is None:
            d.last_seen_at = now
            db.add(models.DeviceContact(device_id=d.id, user_id=d.user_id, kind="pair"))
            # Konto-/Token-Wechsel: das alte Token dieser Uhr ist ab jetzt tot. Erst HIER, nicht beim
            # Einloesen — haette die Uhr das neue nie abgeholt, liefe sie sonst ohne gueltiges Token.
            # Wer old_token schickt, kennt das Geheimnis; fremde Tokens lassen sich so nicht raten.
            if p.old_token and p.old_token != token_hash(p.device_token):
                alt = db.query(models.DeviceToken).filter_by(token=p.old_token).first()   # schon Hash
                if alt is not None and alt.revoked_at is None:
                    alt.revoked_at = now
                    log.info("pair: altes Token #%s (Nutzer %s) widerrufen, Uhr jetzt #%s (Nutzer %s)",
                             alt.id, alt.user_id, d.id, d.user_id)
            db.commit()
    return PairPollOut(device_token=p.device_token)


def _aware(dt: datetime) -> datetime:
    """Zeitstempel ohne Zeitzone als UTC interpretieren (sonst bricht jeder Vergleich)."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
