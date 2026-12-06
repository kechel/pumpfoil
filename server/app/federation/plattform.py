"""Plattform-Kennung eines Knotens fuer seine Fahrer auf anderen Knoten (27.11.2026).

Jan, 27.11.2026: „ich moechte das man noch ein logo und ein icon des eigenen nodes hinterlegen kann, was dann andere
nodes anzeigen koennen, erste idee war im profil der user damit man sehen kann ueber welche plattform die tracken … das
soll absichtlich ein getrenntes bild sein udn das muss ja auch verteilt werden ueber die fed und auch geupdated werden
koennen" — dazu „eine frei einstellbare URL als link zur plattform und eine bezeichnung, aber halt 'show this for my
users on other nodes'". Entscheidung: NUR der Betreiber schaltet das (keine Einzelwahl der Fahrer). Das hebt fuer diese
Knoten die Regel vom 11.11. („wo jemand zuhause ist, sehen nur Admins") bewusst auf — die Instanz-Domain selbst bleibt
weiter verborgen, gezeigt wird nur, was der Betreiber als Plattform angibt.

Daten (Heimat): inst_einstellung „plattform" = {bezeichnung, url, logo, icon, logo_hell?, icon_hell?, zeigen} (helle
Fassungen seit 03.12.2026, optional: im hellen Modus zeigen die Seiten sie statt Logo/Icon). Logo und Icon sind EIGENE
Uploads (auftritt.DATEI_ARTEN plattform_logo/plattform_icon), nicht das Layout-Logo.

Verteilung:
  * GET /fed/v1/info traegt `plattform`: Stand (16 hex) oder null — null, solange der Schalter aus ist (datensparsam:
    dann geht gar nichts von der Kennung hinaus).
  * Partner sehen beim Info-Abruf im Abgleich (hoechstens alle 10 min) einen neuen Stand und holen
    GET /fed/v1/plattform — signierte Anfrage, signierte Antwort (Pflicht, auch fuer aeltere Protokolle). Die Antwort
    nennt Pfad und SHA-256 je Bild; der Partner holt die Bilder vom /media/inst/-Pfad der Heimat, prueft den Hash
    und legt eine verkleinerte Kopie unter media/fed-plattform/ ab (nie ein Fremd-Link im Browser).
  * Update: neuer Upload -> neuer Pfad/Hash -> neuer Stand -> Partner holen neu. Schalter aus -> Stand null ->
    Partner vergessen die Kennung; alte Bilddateien raeumt avatare.aufraeumen nach einem Tag weg.
  * Federationsweit (27.11.2026, Jan: „federation-weit muss auch immer federation-weit heissen"): die Kennung reist
    zusaetzlich ueber das Relay (art `plattform` / `loeschung_plattform`, Schluessel "plattform") mit einem Beleg der
    Heimat — EIN Beleg je Stand (inst_einstellung plattform_beleg), damit /fed/v1/plattform, das eigene Relay-Log und
    die von direkten Partnern weitergereichte Fassung dieselbe Signierzeit tragen (Bestandslisten). Empfaenger einer
    Relay-Herkunft holen die Bilder von https://<heimat>/media/inst/… und pruefen den Hash wie oben.
Anzeige: Foiler-Seite eines Partner-Fahrers (foiler.partner_seite, Feld `plattform`), Teams im Netz.

Schaufenster (01.12.2026, Jan: „einen 'werbespace' je node, wo man seine apps und funktionen vorstellen kann … als popup
wenn man auf einen node in der mesh-ansicht draufklickt einfach als ein grosses jpg" — „an das dranhaengen was wir eh
schon haben"): Bild `werbung` (hochkant, Handy), seit dem Abend auch `werbung_breit` (quer, Desktop, 1920 px; Jan:
„2 bilder, eins fuer mobile und eins fuer desktop") + `werbung_alt` (Bildbeschreibung, 200 Zeichen) in derselben Kennung, gleicher
Schalter, gleiche Verteilung. Beim Upload (bis 10 MB) auf laengste Kante 1600 px, WebP, ohne EXIF, hoechstens 1 MB
gebracht (werbung_web); Partner pruefen beim Ablegen dieselben Grenzen. Gezeigt im Popup der Mesh-Ansicht
(netz-ansicht/admin-netz: Feld `plattform` je Knoten). Aeltere Knoten uebernehmen nur die Schluessel, die sie kennen.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..config import get_settings
from . import kanon

log = logging.getLogger(__name__)
ORDNER = "fed-plattform"
KANTEN = {"icon": 128, "logo": 640, "werbung": 1600, "werbung_breit": 1920,   # werbung = hochkant (Handy), _breit = quer (Desktop)
          # helle Fassungen (03.12.2026, Jan: „haben wir da nicht auch light-mode varianten?"), optional — fehlen sie, zeigen
          # die Knoten im hellen Modus die normalen; aeltere Knoten kennen die Schluessel nicht und uebergehen sie
          "logo_hell": 640, "icon_hell": 128}
WERBUNG_MAX = 1024 * 1024
MAX_BYTES = 3 * 1024 * 1024
MAX_PIXEL = 40_000_000
FELDER = ("bezeichnung", "url", "logo", "icon", "logo_hell", "icon_hell", "werbung", "werbung_breit", "werbung_alt")
_PFAD = re.compile(r"^/media/inst/[A-Za-z0-9_-]+\.(png|webp|jpg|jpeg)$")
_URL = re.compile(r"^https?://[^\s<>\"']{1,290}$")


def _text(v, n: int) -> str:
    return re.sub(r"[\x00-\x1f]", "", str(v or "")).strip()[:n]


def _url(v) -> str:
    u = _text(v, 300)
    return u if _URL.match(u) else ""


def werbung_web(roh: bytes, kante: int = KANTEN["werbung"]) -> bytes:
    """Schaufensterbild auf Web-Mass: laengste Kante 1600 px (quer 1920), WebP, Metadaten (EXIF/GPS) weg, <= 1 MB."""
    from PIL import Image, ImageOps
    try:
        bild = Image.open(io.BytesIO(roh))
        if bild.size[0] * bild.size[1] > MAX_PIXEL:
            raise ValueError("Bild zu gross (Pixel)")
        bild = ImageOps.exif_transpose(bild)
    except ValueError:
        raise
    except Exception:  # noqa: BLE001
        raise ValueError("kein lesbares Bild") from None
    bild.thumbnail((kante, kante))
    bild = bild.convert("RGBA" if bild.mode in ("RGBA", "LA", "P") else "RGB")
    for q in (80, 72, 64, 56, 48, 40):
        out = io.BytesIO()
        bild.save(out, "WEBP", quality=q, method=6)
        if out.tell() <= WERBUNG_MAX:
            return out.getvalue()
    raise ValueError("Bild laesst sich nicht unter 1 MB bringen")


def pruefen(d: dict) -> dict:
    """Admin-Eingabe -> gespeicherte Form. Unbekanntes faellt weg."""
    aus = {"bezeichnung": _text(d.get("bezeichnung"), 60), "url": _url(d.get("url")), "zeigen": bool(d.get("zeigen")),
           "werbung_alt": _text(d.get("werbung_alt"), 200)}
    for k in KANTEN:
        v = d.get(k)
        if isinstance(v, str) and _PFAD.match(v):
            aus[k] = v
    return aus


# ------------------------------------------------------------------ Heimat
def _datei(pfad: str):
    p = get_settings().media_dir / pfad[len("/media/"):]
    return p if p.is_file() else None


def eigene(db: Session) -> dict | None:
    """Was Partner von uns bekommen — None, solange der Schalter aus ist oder nichts eingetragen ist."""
    from .auftritt import _lesen
    d = pruefen(_lesen(db, "plattform", {}) or {})
    if not d.get("zeigen"):
        return None
    out: dict = {"bezeichnung": d["bezeichnung"], "url": d["url"]}
    for k in KANTEN:
        f = _datei(d[k]) if d.get(k) else None
        if f is not None:
            out[k] = {"pfad": d[k], "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
    if (out.get("werbung") or out.get("werbung_breit")) and d.get("werbung_alt"):
        out["werbung_alt"] = d["werbung_alt"]          # nur mit Bild — ohne Werbung bleibt der Stand wie bisher
    if not (out["bezeichnung"] or out.get("logo") or out.get("icon") or out.get("werbung") or out.get("werbung_breit")):
        return None
    out["stand"] = hashlib.sha256(kanon.jcs_bytes(out)).hexdigest()[:16]
    return out


_STAND: dict = {"t": 0.0, "wert": None}


def stand(db: Session) -> str | None:
    """Fuer /fed/v1/info (oeffentlich): hoechstens alle 60 s neu rechnen (Bilder werden gehasht)."""
    import time
    if time.time() - _STAND["t"] > 60:
        e = eigene(db)
        _STAND.update(t=time.time(), wert=e["stand"] if e else None)
    return _STAND["wert"]


BELEG = "plattform_beleg"


def mit_beleg(db: Session) -> tuple[dict | None, dict]:
    """(eigene Kennung oder None, Beleg) — der Beleg wird je Stand EINMAL signiert und aufgehoben (Kennung an: art
    `plattform`, aus: `loeschung_plattform`)."""
    from .auftritt import InstEinstellung, _jetzt, _lesen
    from .stufe1 import beleg_art
    e = eigene(db)
    st = e["stand"] if e else None
    c = _lesen(db, BELEG, {}) or {}
    if not isinstance(c, dict) or c.get("stand") != st or not c.get("beleg"):
        b = (beleg_art("plattform", "plattform", e) if e else
             beleg_art("loeschung_plattform", "plattform", {"at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
        c = {"stand": st, "beleg": b}
        z = db.get(InstEinstellung, BELEG) or InstEinstellung(schluessel=BELEG, wert_json="{}")
        z.wert_json, z.geaendert_at = json.dumps(c), _jetzt()
        db.add(z)
        db.commit()
    return e, c["beleg"]


def relay_ausgeben(db: Session) -> bool:
    """Eigene Kennung (bzw. ihr Rueckzug) ins Relay-Log, wenn sich der Stand geaendert hat. True = neuer Eintrag."""
    from . import konfig
    from .relay2 import _letzter, anhaengen
    ich = konfig.instanz()
    e, b = mit_beleg(db)
    alt = _letzter(db, ich, "plattform", "plattform")
    if e is not None:
        if alt is not None and alt.art == "plattform" and json.loads(alt.daten_json).get("beleg") == b:
            return False
        anhaengen(db, ich, "plattform", "plattform", {**e, "netzweit": True, "beleg": b})
    else:
        if alt is None or alt.art != "plattform":
            return False
        anhaengen(db, ich, "loeschung_plattform", "plattform", {"beleg": b})
    db.commit()
    return True


# ------------------------------------------------------------------ Partner
def anzeige(p) -> dict | None:
    """Fuer die Foiler-Seite: {bezeichnung, url, logo, icon} (lokale Bild-URLs) oder None."""
    if p is None or not p.aktiv or not getattr(p, "plattform_json", None):
        return None
    try:
        d = json.loads(p.plattform_json)
    except ValueError:
        return None
    return {k: d.get(k) for k in FELDER} if isinstance(d, dict) else None


def _bild(p, pfad: str, sha: str, kante: int) -> str | None:
    """Bild der Heimat holen, Hash pruefen, verkleinert lokal ablegen -> /media/fed-plattform/<sha>.webp."""
    if not _PFAD.match(pfad) or not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        return None
    name = f"{sha[:32]}-{kante}.webp"
    ziel = get_settings().media_dir / ORDNER / name
    if ziel.is_file():
        return f"/media/{ORDNER}/{name}"
    import httpx
    r = httpx.get((p.abruf_url or p.basis_url).rstrip("/") + pfad, timeout=10, follow_redirects=False)
    werbung = kante in (KANTEN["werbung"], KANTEN["werbung_breit"])
    grenze = WERBUNG_MAX * 2 if werbung else MAX_BYTES
    if r.status_code != 200 or len(r.content) > grenze or hashlib.sha256(r.content).hexdigest() != sha:
        log.info("Federation: Plattform-Bild %s von %s abgelehnt (HTTP %s / Groesse / Hash)", pfad, p.instanz, r.status_code)
        return None
    from PIL import Image
    bild = Image.open(io.BytesIO(r.content))
    if bild.size[0] * bild.size[1] > MAX_PIXEL:
        return None
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    if werbung:
        tmp.write_bytes(werbung_web(r.content, kante))       # gleiche Grenzen wie bei der Heimat (1600 px, <= 1 MB, ohne EXIF)
        tmp.replace(ziel)
        return f"/media/{ORDNER}/{name}"
    bild.thumbnail((kante, kante))
    bild.convert("RGBA" if bild.mode in ("RGBA", "LA", "P") else "RGB").save(tmp, "WEBP", quality=90)
    tmp.replace(ziel)
    return f"/media/{ORDNER}/{name}"


def holen(db: Session, p, neuer_stand) -> bool:
    """Nach dem Info-Abruf: Stand vergleichen, bei Bedarf signiert holen. True = geaendert (Aufrufer committet nicht)."""
    from . import signatur
    alt = None
    try:
        alt = json.loads(p.plattform_json) if p.plattform_json else None
    except ValueError:
        pass
    neuer_stand = neuer_stand if isinstance(neuer_stand, str) and re.fullmatch(r"[0-9a-f]{16}", neuer_stand) else None
    if neuer_stand is None:
        if p.plattform_json is not None:
            p.plattform_json, p.plattform_at = None, datetime.now(timezone.utc)
            _rueckzug_weiterreichen(db, p)
            db.commit()
            return True
        return False
    if isinstance(alt, dict) and alt.get("stand") == neuer_stand:
        return False
    r = signatur.anfrage(p, "GET", "/fed/v1/plattform", None, timeout=10)
    if r.status_code != 200 or not r.headers.get("Fed-Antwort-Signatur") or not signatur.antwort_pruefen(p, r):
        log.info("Federation: Plattform von %s nicht (gueltig signiert) geholt: HTTP %s", p.instanz, r.status_code)
        return False
    j = r.json()
    if str(j.get("instanz") or "").lower() != p.instanz:
        return False
    d = j.get("plattform")
    if not isinstance(d, dict):
        p.plattform_json, p.plattform_at = None, datetime.now(timezone.utc)
        _weiterreichen(db, p, "loeschung_plattform", j.get("beleg"))
        db.commit()
        return True
    uebernehmen(p, d)
    _weiterreichen(db, p, "plattform", j.get("beleg"))
    db.commit()
    return True


def _rueckzug_weiterreichen(db: Session, p) -> None:
    """Kennung des Partners ist aus: lief sie bei uns im Relay, den Rueckzug (mit Beleg der Heimat) hinterher."""
    from . import signatur
    from .relay2 import _letzter
    alt = _letzter(db, p.instanz, "plattform", "plattform")
    if alt is None or alt.art != "plattform":
        return
    try:
        r = signatur.anfrage(p, "GET", "/fed/v1/plattform", None, timeout=10)
        if r.status_code == 200 and signatur.antwort_pruefen(p, r):
            _weiterreichen(db, p, "loeschung_plattform", r.json().get("beleg"))
    except Exception as exc:  # noqa: BLE001
        log.info("Federation: Plattform-Rueckzug von %s: %s", p.instanz, exc)


def _weiterreichen(db: Session, p, art: str, b) -> None:
    """Kennung eines DIREKTEN Partners (mit seinem Beleg) ins eigene Relay-Log — federationsweit. Ohne gueltigen Beleg:
    nichts."""
    from .relay2 import _letzter, anhaengen
    from .stufe1 import beleg_gilt, beleg_pruefen
    if getattr(p, "nur_relay", False) or not isinstance(b, dict) or not beleg_gilt(p, art, "plattform", {"beleg": b}):
        return
    alt = _letzter(db, p.instanz, "plattform", "plattform")
    if art == "plattform":
        inhalt = beleg_pruefen(b, p.schluessel) or {}
        d = {x: inhalt.get(x) for x in (*FELDER, "stand") if inhalt.get(x) is not None}
        anhaengen(db, p.instanz, art, "plattform", {**d, "netzweit": True, "beleg": b})
    elif alt is not None and alt.art == "plattform":
        anhaengen(db, p.instanz, art, "plattform", {"beleg": b})


def uebernehmen(p, d: dict) -> None:
    """Gepruefte Kennung (Bezeichnung, Link, Bilder per Pfad + SHA-256) beim Partner ablegen; Bilder lokal kopiert.
    Fehlt ein Bild, bleibt der Stand leer (naechster Versuch) und der Rohinhalt fuer Relay-Herkuenfte stehen."""
    neu: dict = {"bezeichnung": _text(d.get("bezeichnung"), 60), "url": _url(d.get("url")),
                 "stand": str(d.get("stand") or "")[:16]}
    if d.get("werbung_alt"):
        neu["werbung_alt"] = _text(d.get("werbung_alt"), 200)
    for k, kante in KANTEN.items():
        e = d.get(k)
        if isinstance(e, dict):
            try:
                lok = _bild(p, str(e.get("pfad") or ""), str(e.get("sha256") or ""), kante)
            except Exception as exc:  # noqa: BLE001 — ohne Bild weiter, naechster Stand-Vergleich versucht es erneut
                log.info("Federation: Plattform-Bild von %s: %s", p.instanz, exc)
                lok = None
            if lok is None:
                neu["stand"] = ""                     # unvollstaendig: beim naechsten Info-Abruf noch einmal
            else:
                neu[k] = lok
    if neu["stand"] == "" and getattr(p, "nur_relay", False):
        neu["_roh"] = {x: d.get(x) for x in (*FELDER, "stand")}   # relay_nachholen
    p.plattform_json, p.plattform_at = json.dumps(neu, ensure_ascii=False), datetime.now(timezone.utc)


def relay_nachholen(db: Session) -> int:
    """Relay-Herkuenfte, deren Bilder beim Empfang nicht zu holen waren: hoechstens alle 10 min neu versuchen."""
    from .modelle import FedPartner
    n = 0
    jetzt = datetime.now(timezone.utc)
    for p in db.query(FedPartner).filter(FedPartner.nur_relay.is_(True), FedPartner.aktiv.is_(True),
                                         FedPartner.plattform_json.like('%"_roh"%')):
        if p.plattform_at and (jetzt - p.plattform_at).total_seconds() < 600:
            continue
        try:
            uebernehmen(p, json.loads(p.plattform_json)["_roh"])
            n += 1
        except Exception as exc:  # noqa: BLE001
            log.info("Federation: Plattform-Bilder von %s: %s", p.instanz, exc)
            p.plattform_at = jetzt
    if n:
        db.commit()
    return n


def referenzen(db: Session) -> set[str]:
    """Dateinamen unter media/fed-plattform/, auf die noch ein Partner zeigt (avatare.aufraeumen)."""
    from .modelle import FedPartner
    ref: set[str] = set()
    for (j,) in db.query(FedPartner.plattform_json).filter(FedPartner.plattform_json.isnot(None)):
        try:
            d = json.loads(j)
        except ValueError:
            continue
        for k in KANTEN:
            if isinstance(d.get(k), str):
                ref.add(d[k].rsplit("/", 1)[-1])
    return ref
