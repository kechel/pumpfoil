"""Signierte Anfragen zwischen Instanzen (Ed25519).

Signiert wird die Zeichenkette  "<METHODE>\\n<pfad+query>\\n<datum>\\n<sha256-hex des Bodys>"  und mitgeschickt als
  Fed-Instanz: <absender>      Fed-Datum: <ISO-8601 UTC>      Fed-Signatur: <Base64>
Der Empfaenger kennt den oeffentlichen Schluessel des Absenders aus fed_partner und laesst hoechstens
5 Minuten Uhrenabweichung zu. TLS bleibt trotzdem Pflicht im Betrieb (Vertraulichkeit); die Signatur sagt nur, WER fragt.
"""
from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone

import httpx
from cryptography.exceptions import InvalidSignature
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from . import konfig
from .modelle import FedPartner

MAX_ABWEICHUNG = timedelta(minutes=5)
PROTOKOLL = 9        # 3: Antworten auf /changes signiert; 4: Belege kanonisch (RFC 8785, kanon=jcs1) + signiert-Zeit (12.11.2026); 9: Netz-Kennung fuer Fahrer (04.12.2026)
# 5 (R2-F17, 22.11.2026): der Empfaenger steht mit im signierten Text (Kopf `Fed-An`). Vorher konnte Partner B eine an ihn
# gerichtete Anfrage von A binnen 5 Minuten an C weiterreichen und C's Antwort fuer A lesen. Seit dem Aufraeumen vor dem
# Livegang (06.12.2026, alle Knoten Protokoll 9, keine aelteren im Livenetz): jede Anfrage traegt Fed-An und Fed-Nonce,
# jede Antwort auf eine signierte Anfrage ist signiert; ohne Fed-An lehnt der Empfaenger ab.
# 6 (R2-F3, 22.11.2026): Sessions reisen unter einer Netz-Kennung statt der session_uuid (kennung.py). Keine
# Abwaertskompatibilitaet noetig (Jan: nur die 5 Testknoten) — alle gleichzeitig einspielen, Partnerdaten neu abgleichen.
# 7 (R2-F26, 22.11.2026): signierte Bestandslisten der Heimat (bestand.py, /fed/v1/bestaende, /fed/v1/bestand/<h>).
# 8 (R2-F28/F25/F24, 22.11.2026): Netz-Kennung an die Heimat gebunden, Beleg fuer alle Arten, Herkunft erst nach Beleg.
# Hoechstgroesse eines eingehenden Bodys — gelesen wird VOR der Signaturpruefung, deshalb gedeckelt (Haertung 11.11.2026:
# vorher las jeder, der einen bekannten Instanznamen in den Kopf schrieb, beliebig viel in den Speicher). Sicherungs-
# und Spiegel-Bloecke (Rohdaten, Fotos) duerfen groesser sein.
MAX_BODY = 16 * 1024 * 1024
MAX_BODY_BLOCK = 210 * 1024 * 1024


async def _body_gedeckelt(request: Request, grenze: int | None = None) -> bytes:
    grenze = grenze if grenze is not None else MAX_BODY_BLOCK if request.url.path.startswith(("/fed/v1/spiegel/",
                                                            "/fed/v1/weiterleitung")) else MAX_BODY
    try:
        angesagt = int(request.headers.get("content-length") or 0)
    except ValueError:
        angesagt = 0
    if angesagt > grenze:
        raise HTTPException(413, "zu gross")
    teile, n = [], 0
    async for stueck in request.stream():
        n += len(stueck)
        if n > grenze:
            raise HTTPException(413, "zu gross")
        teile.append(stueck)
    body = b"".join(teile)
    request._body = body          # spaeter request.body() im Endpunkt liefert dasselbe (Starlette cached _body)
    return body


def _schon_gesehen(db: Session, sig: str) -> bool:
    """Wiederholte Anfrage (gleiche Signatur) innerhalb des Zeitfensters? Nur fuer schreibende Methoden — eine
    abgefangene „like"-Anfrage haette sonst den Like wieder umgeschaltet. Merkt sich die Signatur 10 Minuten."""
    from sqlalchemy.exc import IntegrityError
    from .modelle import FedAnmeldeNonce
    try:   # R2-F28: auf die DEKODIERTEN Bytes — Base64-Varianten (Leerzeichen, fehlendes Padding) waren sonst „neu"
        roh = base64.b64decode(sig, validate=True)
    except ValueError:
        roh = sig.encode()
    k = "sig:" + hashlib.sha256(roh).hexdigest()[:56]
    try:
        db.add(FedAnmeldeNonce(jti=k))
        db.commit()
    except IntegrityError:
        db.rollback()
        return True
    if int(hashlib.sha256(k.encode()).hexdigest()[:2], 16) < 4:      # gelegentlich aufraeumen (~1,5 %)
        db.query(FedAnmeldeNonce).filter(FedAnmeldeNonce.jti.like("sig:%"),
                                         FedAnmeldeNonce.at < datetime.now(timezone.utc) - 2 * MAX_ABWEICHUNG).delete(
            synchronize_session=False)
        db.commit()
    return False


def _text(methode: str, pfad: str, datum: str, body: bytes, nonce: str = "", an: str = "") -> bytes:
    t = f"{methode.upper()}\n{pfad}\n{datum}\n{hashlib.sha256(body or b'').hexdigest()}"
    t = t + f"\n{nonce}" if nonce else t     # Nonce seit 11.11.2026 (jeder Absender schickt sie seit 06.12.2026)
    return (t + f"\nan:{an}" if an else t).encode()     # Empfaenger seit Protokoll 5 (R2-F17)


def text_eingang(headers, methode: str, pfad: str, datum: str, body: bytes) -> bytes:
    """Signierter Text einer EINGEHENDEN Anfrage. Mit `Fed-An` muss das wir sein (sonst 401: fuer einen anderen Knoten
    signiert und hierher weitergereicht)."""
    h = {k.lower(): v for k, v in dict(headers).items()}
    an = (h.get("fed-an") or "").lower()[:255]
    if an and an != konfig.instanz():
        raise HTTPException(401, "Anfrage ist fuer einen anderen Empfaenger signiert")
    return _text(methode, pfad, datum, body, (h.get("fed-nonce") or "")[:64], an)


def kopfzeilen(methode: str, pfad: str, body: bytes = b"", mit_nonce: bool = False, an: str = "") -> dict[str, str]:
    import secrets
    datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # Nonce: jede Anfrage einmalig -> der Wiederholungsschutz trifft nie eine ehrliche Wiederholung.
    nonce = secrets.token_hex(12) if (mit_nonce or an) else ""
    an = (an or "").lower()
    sig = konfig.privat().sign(_text(methode, pfad, datum, body, nonce, an))
    h = {"Fed-Instanz": konfig.instanz(), "Fed-Datum": datum, "Fed-Signatur": base64.b64encode(sig).decode()}
    if nonce:
        h["Fed-Nonce"] = nonce
    if an:
        h["Fed-An"] = an
    return h


ABSAGE_TEXT = {"entfernt": "hat uns aus der Partnerliste genommen", "blockiert": "blockiert unsere Daten",
               "sperrliste": "fuehrt uns auf der Sperrliste der Serverliste", "kein_partner": "fuehrt uns nicht als Partner"}


def absage(grund: str, an: str) -> dict:
    """Absichtliche Ablehnung, SIGNIERT (Jan 13.11.2026: „man muss unterscheiden koennen ob absichtlich blockiert oder nur
    netzwerkprobleme"). Gebunden an Empfaenger und Zeit, damit sie nicht fuer einen anderen Knoten wiederverwendet wird."""
    from . import kanon
    inhalt = {"absage": grund, "von": konfig.instanz(), "an": an,
              "zeit": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    sig = base64.b64encode(konfig.privat().sign(kanon.jcs(inhalt).encode())).decode()
    return {"text": f"{konfig.instanz()} {ABSAGE_TEXT.get(grund, grund)}", "absage": inhalt, "sig": sig}


def absage_pruefen(partner: FedPartner, r: httpx.Response) -> str | None:
    """Grund einer gueltig signierten Absage dieses Partners an UNS (nicht aelter als 10 min), sonst None."""
    from . import kanon
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if r.status_code not in (200, 403):
        return None
    try:
        j = r.json() or {}
        # 403: Absage im `detail`; 200 (AUFTRAG-5 E3): blockiert/entfernt, aber Loeschmarken abholbar -> Feld `absage`
        d = (j.get("detail") if r.status_code == 403 else j.get("absage")) or {}
        inhalt, sig = d["absage"], base64.b64decode(d["sig"])
        if inhalt.get("von") != partner.instanz or inhalt.get("an") != konfig.instanz():
            return None
        t = datetime.strptime(inhalt["zeit"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if abs(datetime.now(timezone.utc) - t) > timedelta(minutes=10):
            return None
        Ed25519PublicKey.from_public_bytes(base64.b64decode(partner.schluessel)).verify(sig, kanon.jcs(inhalt).encode())
        return str(inhalt.get("absage"))
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


async def pruefe_anfrage(request: Request, db: Session, loeschungen: bool = False, fest=None) -> FedPartner:
    """Prueft die Signatur einer eingehenden Anfrage; gibt den Partner zurueck oder wirft 401/403.
    `loeschungen` (nur /fed/v1/changes, AUFTRAG-5 E3): ein blockierter oder entfernter Partner kommt durch, bekommt
    aber `_nur_loeschungen` — er darf nur noch Loeschmarken abholen.

    Lauf 10 (19.11.2026): ERST den Body lesen, DANN die DB im Threadpool. Vorher las die Pruefung den Partner in der
    Ereignisschleife (offene Transaktion) und wartete danach auf den Body — unter Last hielten so viele wartende Anfragen
    alle Verbindungen, eine weitere Abfrage blockierte die Schleife beim Warten auf den Pool, node1 hing."""
    from starlette.concurrency import run_in_threadpool
    body = await _body_gedeckelt(request)
    pfad = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if fest is not None:                         # Ersatzserver aus der .env (hotswap.py): kein Partner, nur die Signatur zaehlt
        await run_in_threadpool(_signatur_pruefen, db, fest, dict(request.headers), request.method, pfad, body)
        return fest
    return await run_in_threadpool(_pruefe_sync, db, dict(request.headers), request.method, pfad, body, loeschungen)


def _pruefe_sync(db: Session, headers: dict, methode: str, pfad: str, body: bytes, loeschungen: bool) -> FedPartner:
    absender = (headers.get("fed-instanz") or "").lower()
    partner = db.query(FedPartner).filter_by(instanz=absender).first()
    if not partner:
        raise HTTPException(403, "unbekannte Instanz")
    partner._nur_loeschungen = False
    entfernt = bool(getattr(partner, "nur_relay", False)) and (partner.cursor or 0) > 0
    blockiert_ = not getattr(partner, "nur_relay", False) and not partner.aktiv and not partner.gesperrt_liste_at \
        and getattr(partner, "zwilling_wartet_seit", None) is None
    if loeschungen and (entfernt or blockiert_):
        partner._nur_loeschungen = True
    elif getattr(partner, "nur_relay", False):        # aus der Partnerliste genommen bzw. nie Partner (Relay-Herkunft)
        raise HTTPException(403, absage("entfernt" if (partner.cursor or 0) > 0 else "kein_partner", partner.instanz))
    elif getattr(partner, "zwilling_wartet_seit", None) is not None:   # S1: angekuendigt, noch nicht bestaetigt
        raise HTTPException(403, "Zwilling wartet auf Bestaetigung durch einen Admin")
    elif not partner.aktiv:
        raise HTTPException(403, absage("sperrliste" if partner.gesperrt_liste_at else "blockiert", partner.instanz))
    from . import serverliste                    # Baustein 7: Sperrliste schlaegt alles, auch einen aktiven Partner
    if serverliste.gesperrt(partner.instanz, partner.schluessel):
        raise HTTPException(403, "Instanz steht auf der Sperrliste")
    gepinnt = serverliste.schluessel_von(partner.instanz)
    if gepinnt and gepinnt != partner.schluessel:
        raise HTTPException(403, "Schluessel passt nicht zur Serverliste")
    _signatur_pruefen(db, partner, headers, methode, pfad, body)
    return partner


def _signatur_pruefen(db: Session, partner, headers: dict, methode: str, pfad: str, body: bytes) -> None:
    datum = headers.get("fed-datum") or ""
    sig = headers.get("fed-signatur") or ""
    try:
        t = datetime.strptime(datum, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(401, "Fed-Datum fehlt oder falsch")
    if abs(datetime.now(timezone.utc) - t) > MAX_ABWEICHUNG:
        raise HTTPException(401, "Fed-Datum ausserhalb von 5 Minuten")
    text = text_eingang(headers, methode, pfad, datum, body)
    if not headers.get("fed-an"):
        # R2-F17: jeder Knoten bindet an den Empfaenger — eine ungebundene Anfrage ist weitergereicht (oder ein Rueckfall,
        # den es nicht geben darf)
        raise HTTPException(401, "Empfaenger fehlt in der Signatur (Protokoll >= 5)")
    try:
        konfig.lade_oeffentlich(partner.schluessel).verify(base64.b64decode(sig, validate=True), text)
    except (InvalidSignature, ValueError):
        raise HTTPException(401, "Signatur ungueltig")
    if methode.upper() != "GET" and _schon_gesehen(db, sig):
        raise HTTPException(409, "Anfrage schon verarbeitet (Wiederholung)")
    # Verbindung SOFORT an den Pool zurueck (Lauf 10, node3): sonst haelt die Anfrage sie offen, waehrend sie auf einen
    # Faden fuer ihre eigentliche Arbeit wartet — und alle Faeden warten auf Verbindungen. expire_on_commit=False: der
    # Partner bleibt lesbar.
    db.commit()


def anfrage(partner: FedPartner, methode: str, pfad: str, json_body: bytes | None = None, timeout: float = 20) -> httpx.Response:
    """Signierte Anfrage an einen Partner (pfad inkl. Query, beginnend mit /)."""
    body = json_body or b""
    h = kopfzeilen(methode, pfad, body, mit_nonce=True, an=partner.instanz)
    if json_body is not None:
        h["Content-Type"] = "application/json"
    grenze = MAX_BODY_BLOCK if pfad.startswith(("/fed/v1/spiegel/", "/fed/v1/weiterleitung")) else MAX_BODY
    r = _senden(methode, (partner.abruf_url or partner.basis_url).rstrip("/") + pfad, body, h, timeout, grenze)
    from . import durchsatz                       # Mesh-Durchsatz: wir holen beim Partner (19.11.2026)
    try:                                          # Messung darf nie stoeren (Tests ersetzen httpx teils durch Attrappen)
        durchsatz.zaehlen(partner.instanz, "rein", anfragen=1, bytes_=len(getattr(r, "content", b"") or b""))
    except Exception:  # noqa: BLE001
        pass
    return r


class AntwortZuGross(Exception):
    pass


def _senden(methode: str, url: str, body: bytes, headers: dict, timeout: float, grenze: int) -> httpx.Response:
    """R2-F9: Antwort gestreamt lesen und bei `grenze` abbrechen (vorher las jede Partner-Antwort beliebig viel in den
    Speicher). Die EINE Stelle fuer ausgehende signierte Anfragen — Tests ersetzen genau diese Funktion."""
    with httpx.stream(methode, url, content=body, headers=headers, timeout=timeout) as r:
        try:
            angesagt = int(r.headers.get("content-length") or 0)
        except ValueError:
            angesagt = 0
        if angesagt > grenze:
            raise AntwortZuGross(f"{url}: {angesagt} Byte angesagt (Grenze {grenze})")
        teile, n = [], 0
        for stueck in r.iter_bytes():
            n += len(stueck)
            if n > grenze:
                raise AntwortZuGross(f"{url}: mehr als {grenze} Byte")
            teile.append(stueck)
        r._content = b"".join(teile)          # wie Response.read(): danach gehen .content/.json() wie gewohnt
    return r


# ------------------------------------------------------------------ Antwort-Signatur (12.11.2026)
# Bisher war nur die ANFRAGE signiert (wer fragt). Die Antwort auf /changes (Nutzer, Sessions, Spots, Teams,
# Loeschmarken) kam nur ueber TLS — intern (abruf_url, http) gar nicht geschuetzt. Jetzt signiert der Antwortende den
# Body, gebunden an Pfad + Nonce der Anfrage (eine alte Antwort laesst sich nicht wieder einspielen).
def _antwort_text(pfad: str, nonce: str, body: bytes) -> bytes:
    return f"ANTWORT\n{pfad}\n{nonce}\n{hashlib.sha256(body).hexdigest()}".encode()


def antwort_signieren(request: Request, body: bytes) -> dict[str, str]:
    pfad = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    nonce = (request.headers.get("Fed-Nonce") or "")[:64]
    return {"Fed-Antwort-Signatur": base64.b64encode(konfig.privat().sign(_antwort_text(pfad, nonce, body))).decode()}


def antwort_pruefen(partner: FedPartner, r: httpx.Response) -> bool:
    """True = gueltig signiert; False = falsch signiert ODER ohne Signatur."""
    sig = r.headers.get("Fed-Antwort-Signatur")
    if not sig:
        return False
    url = r.request.url
    pfad = url.raw_path.decode() if hasattr(url, "raw_path") else (url.path + (f"?{url.query}" if url.query else ""))
    nonce = r.request.headers.get("Fed-Nonce") or ""
    try:
        konfig.lade_oeffentlich(partner.schluessel).verify(base64.b64decode(sig), _antwort_text(pfad, nonce, r.content))
        return True
    except (InvalidSignature, ValueError):
        return False
