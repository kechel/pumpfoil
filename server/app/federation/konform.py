"""Konformitaetspruefung Stufe 1 (12.11.2026) — Formatregeln, Fehlercodes, Plausibilitaet.

Regeln: docs/federation/FORMATE.md (Version FORMAT_VERSION).
Trennt zwei Dinge strikt:
  * fehler (E_…)  — Formatverstoss: falsche Schreibweise, Typ, Zone, Signatur. Implementierungsfehler -> genaue
                    Meldung + Verwarnung, kein Rauswurf (Auftrag Punkt 5).
  * warnungen (W_…) — formal richtig, aber koerperlich unplausibel (Tempo, Dauer, Einheit vertauscht?). Nie Ablehnung.
Unbekannte Felder werden ignoriert (kein Fehler). Der Empfang (stufe1.einspielen) bleibt tolerant wie bisher; dieses
Modul bewertet nur — fuer das Pruefwerkzeug (scripts/federation/konform.py) und die Tests.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from . import kanon

FORMAT_VERSION = "k1"

# Plausibilitaetsgrenzen (Auftrag Punkt 4: als Konfiguration). Pumpfoil: Spitzentempo ~7 m/s, Rekordlaeufe < 3 h.
GRENZEN = {
    "tempo_max_mps": 12.0,          # darueber: vermutlich km/h statt m/s
    "dauer_max_s": 6 * 3600,        # Foil-Zeit einer Session; darueber: vermutlich ms statt s
    "strecke_min_m_je_min": 20.0,   # weniger als 20 m je Foil-Minute: vermutlich km statt m
    "zukunft_s": 600,
    "nachricht_max_bytes": 16 * 1024,
}

SESSION_PFLICHT = ("session_uuid", "nutzer", "start", "sport")
NUTZER_PFLICHT = ("id", "name")
SESSION_ZAHLEN = ("num_runs", "foiling_distance_m", "foiling_time_s", "max_speed_mps", "best_distance_m",
                  "best_duration_s", "best_speed_mps", "best_glide_s", "pump_count", "pg_pump_count",
                  "sprint_100m_mps", "sprint_200m_mps", "sprint_300m_mps", "sprint_60s_mps", "total_distance_m",
                  "like_count", "comment_count")
GANZZAHLEN = ("num_runs", "pump_count", "pg_pump_count", "like_count", "comment_count")
_KENNUNG = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
_ZEIT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})?$")
_KOMMA = re.compile(r"^-?\d+,\d+$")


class Befund:
    def __init__(self):
        self.fehler: list[tuple[str, str]] = []
        self.warnungen: list[tuple[str, str]] = []

    def f(self, code: str, feld: str = ""):
        self.fehler.append((code, feld))

    def w(self, code: str, feld: str = ""):
        self.warnungen.append((code, feld))

    @property
    def ok(self) -> bool:
        return not self.fehler

    def als_dict(self) -> dict:
        return {"ok": self.ok, "fehler": sorted({c for c, _ in self.fehler}),
                "warnungen": sorted({c for c, _ in self.warnungen}),
                "einzeln": [{"code": c, "feld": f} for c, f in self.fehler + self.warnungen]}


def zeit(b: Befund, feld: str, v, jetzt: datetime | None = None, pflicht_utc: bool = True) -> datetime | None:
    if not isinstance(v, str):
        b.f("E_TYP", feld)
        return None
    if not _ZEIT.match(v):
        b.f("E_ZEIT_FORMAT", feld)
        return None
    if not (v.endswith("Z") or re.search(r"[+-]\d{2}:\d{2}$", v)):
        b.f("E_ZEIT_OHNE_ZONE", feld)
        return None
    t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if pflicht_utc and t.utcoffset() != timedelta(0):
        b.f("E_ZEIT_NICHT_UTC", feld)
    jetzt = jetzt or datetime.now(timezone.utc)
    if t - jetzt > timedelta(seconds=GRENZEN["zukunft_s"]):
        b.f("E_ZEIT_ZUKUNFT", feld)
    return t


def zahl(b: Befund, feld: str, v) -> float | None:
    if isinstance(v, bool):
        b.f("E_TYP", feld)
        return None
    if isinstance(v, str):
        b.f("E_DEZIMALKOMMA" if _KOMMA.match(v.strip()) else "E_ZAHL_ALS_TEXT", feld)
        return None
    if not isinstance(v, (int, float)):
        b.f("E_TYP", feld)
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        b.f("E_NICHT_ENDLICH", feld)
        return None
    if v < 0:
        b.f("E_NEGATIV", feld)
        return None
    if feld in GANZZAHLEN and isinstance(v, float) and v != int(v):
        b.f("E_KEINE_GANZZAHL", feld)
    return float(v)


def name(b: Befund, feld: str, v) -> None:
    if not isinstance(v, str):
        b.f("E_TYP", feld)
        return
    if v != v.strip():
        b.f("E_NAME_RAND", feld)
    if unicodedata.normalize("NFC", v) != v:
        b.f("E_NAME_NFC", feld)
    if any(unicodedata.category(c) == "Cc" for c in v):
        b.f("E_NAME_STEUERZEICHEN", feld)
    if not 1 <= len(v.strip()) <= 80:
        b.f("E_NAME_LAENGE", feld)


def _groesse(b: Befund, d) -> None:
    try:
        if len(json.dumps(d, ensure_ascii=False).encode()) > GRENZEN["nachricht_max_bytes"]:
            b.f("E_ZU_GROSS")
    except (TypeError, ValueError):
        b.f("E_TYP")


def session(d, jetzt: datetime | None = None) -> Befund:
    b = Befund()
    if not isinstance(d, dict):
        b.f("E_TYP")
        return b
    _groesse(b, d)
    for f in SESSION_PFLICHT:
        if d.get(f) in (None, ""):
            b.f("E_PFLICHT_FEHLT", f)
    for f in ("session_uuid", "nutzer"):
        if d.get(f) not in (None, "") and (not isinstance(d[f], str) or not _KENNUNG.match(d[f])):
            b.f("E_KENNUNG", f)
    if d.get("start") not in (None, ""):
        zeit(b, "start", d["start"], jetzt)
    if d.get("sport") not in (None, "") and not isinstance(d["sport"], str):
        b.f("E_TYP", "sport")
    for f in ("ort", "spot", "caption", "url", "detection", "herkunft", "erkennung", "auswertung"):
        if d.get(f) is not None and not isinstance(d[f], str):
            b.f("E_TYP", f)
    if d.get("netzweit") is not None and not isinstance(d["netzweit"], bool):
        b.f("E_TYP", "netzweit")
    w = {f: zahl(b, f, d[f]) for f in SESSION_ZAHLEN if d.get(f) is not None}
    # Plausibilitaet (nur Warnungen)
    g = GRENZEN
    for f in ("max_speed_mps", "best_speed_mps", "sprint_100m_mps", "sprint_200m_mps", "sprint_300m_mps", "sprint_60s_mps"):
        if (w.get(f) or 0) > g["tempo_max_mps"]:
            b.w("W_TEMPO_EINHEIT", f)
    if (w.get("foiling_time_s") or 0) > g["dauer_max_s"]:
        b.w("W_DAUER_EINHEIT", "foiling_time_s")
    zeit_s, strecke = w.get("foiling_time_s"), w.get("foiling_distance_m")
    if zeit_s and zeit_s >= 60 and strecke is not None and strecke < g["strecke_min_m_je_min"] * zeit_s / 60:
        b.w("W_STRECKE_EINHEIT", "foiling_distance_m")
    if zeit_s and strecke and w.get("max_speed_mps") and strecke / zeit_s > w["max_speed_mps"] * 1.1:
        b.w("W_SCHNITT_UEBER_MAX", "foiling_distance_m")
    if zeit_s is not None and (w.get("best_duration_s") or 0) > zeit_s * 1.01 + 1:
        b.w("W_BEST_UEBER_GESAMT", "best_duration_s")
    if strecke is not None and (w.get("best_distance_m") or 0) > strecke * 1.01 + 1:
        b.w("W_BEST_UEBER_GESAMT", "best_distance_m")
    return b


def nutzer(d) -> Befund:
    b = Befund()
    if not isinstance(d, dict):
        b.f("E_TYP")
        return b
    _groesse(b, d)
    for f in NUTZER_PFLICHT:
        if d.get(f) in (None, ""):
            b.f("E_PFLICHT_FEHLT", f)
    if d.get("id") not in (None, "") and (not isinstance(d["id"], str) or not _KENNUNG.match(d["id"])):
        b.f("E_KENNUNG", "id")
    if d.get("name") not in (None, ""):
        name(b, "name", d["name"])
    if d.get("land") is not None and (not isinstance(d["land"], str) or not re.fullmatch(r"[A-Z]{2}", d["land"])):
        b.f("E_LAND", "land")
    if d.get("supporter") is not None and (isinstance(d["supporter"], bool) or not isinstance(d["supporter"], int)):
        b.f("E_TYP", "supporter")
    if d.get("anbieter") is not None and not isinstance(d["anbieter"], str):
        b.f("E_TYP", "anbieter")
    return b


def spot(d) -> Befund:
    b = Befund()
    if not isinstance(d, dict):
        b.f("E_TYP")
        return b
    for f in ("lat", "lon"):
        if d.get(f) is None:
            b.f("E_PFLICHT_FEHLT", f)
    lat, lon = d.get("lat"), d.get("lon")
    if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lat, lon)):
        if abs(lat) > 90 and abs(lon) <= 90:
            b.f("E_KOORD_VERTAUSCHT", "lat")
        elif abs(lat) > 90 or abs(lon) > 180:
            b.f("E_KOORD_BEREICH", "lat" if abs(lat) > 90 else "lon")
    else:
        for f, v in (("lat", lat), ("lon", lon)):
            if v is not None:
                zahl(b, f, v)
    if d.get("name") is not None:
        name(b, "name", d["name"])
    return b


def teilnahme(d, k: str) -> Befund:
    """Stufe-1-Art `teilnahme` (AUFTRAG-2): Schluessel `<gastgeber>:<event>:<nutzer>` muss zu den Feldern passen."""
    b = Befund()
    if not isinstance(d, dict):
        b.f("E_TYP")
        return b
    _groesse(b, d)
    for f in ("gastgeber", "event", "nutzer"):
        if d.get(f) in (None, ""):
            b.f("E_PFLICHT_FEHLT", f)
    if d.get("event") is not None and (isinstance(d["event"], bool) or not isinstance(d["event"], int)):
        b.f("E_TYP", "event")
    if d.get("nutzer") not in (None, "") and (not isinstance(d["nutzer"], str) or not _KENNUNG.match(d["nutzer"])):
        b.f("E_KENNUNG", "nutzer")
    if d.get("seit") is not None:
        zeit(b, "seit", d["seit"])
    if not b.fehler and k != f"{d['gastgeber']}:{d['event']}:{d['nutzer']}":
        b.f("E_BELEG_BINDUNG", "schluessel")
    return b


def paket(p, gastgeber: str, oeffentlich: str | None) -> Befund:
    """Event-Paket (AUFTRAG-2 3.2) im Feld `paket` von /fed/v1/events: Signatur des Gastgebers, kanonisch, Pflichtfelder."""
    import base64
    b = Befund()
    if not isinstance(p, dict) or not isinstance(p.get("inhalt"), str) or not isinstance(p.get("sig"), str):
        b.f("E_TYP", "paket")
        return b
    try:
        from . import konfig
        konfig.lade_oeffentlich(oeffentlich).verify(base64.b64decode(p["sig"]), p["inhalt"].encode())
    except Exception:  # noqa: BLE001
        b.f("E_SIGNATUR", "paket")
        return b
    x = json.loads(p["inhalt"])
    if x.get("kanon") != kanon.MARKE:
        b.f("E_KANON_MARKE_FEHLT", "paket")
    elif not kanon.ist_kanonisch(p["inhalt"]):
        b.f("E_NICHT_KANONISCH", "paket")
    if x.get("gastgeber") != gastgeber:
        b.f("E_FREMDE_HEIMAT", "paket")
    for f in ("event_id", "fassung", "start", "ende", "regeln", "einstellungen", "bedingungen"):
        if x.get(f) in (None, ""):
            b.f("E_PFLICHT_FEHLT", f)
    for f in ("start", "ende"):
        if isinstance(x.get(f), str):
            zeit(b, f, x[f], datetime(2100, 1, 1, tzinfo=timezone.utc))
    bed = x.get("bedingungen") or {}
    if isinstance(bed, dict) and bed.get("bausteine") is not None:
        from .bedingungen import hash_von
        if hash_von(bed["bausteine"]) != bed.get("hash"):
            b.f("E_BEDINGUNGEN_HASH", "bedingungen")
    return b


def beleg(b: Befund, d: dict, art: str, schluessel: str, heimat: str, oeffentlich: str | None, jetzt=None) -> dict | None:
    """Prueft den Herkunfts-Beleg eines Eintrags: Signatur, kanonische Bytes, Heimat, Bindung an Schluessel/Art, signierte
    Felder == mitgeschickte Felder, Zeitstempel. Gibt den Inhalt zurueck (oder None)."""
    import base64
    bl = d.get("beleg") if isinstance(d, dict) else None
    if not bl:
        b.f("E_BELEG_FEHLT")
        return None
    inhalt, sig = bl.get("inhalt"), bl.get("sig")
    if not isinstance(inhalt, str) or not isinstance(sig, str):
        b.f("E_TYP", "beleg")
        return None
    try:
        from . import konfig
        konfig.lade_oeffentlich(oeffentlich).verify(base64.b64decode(sig), inhalt.encode())
    except Exception:  # noqa: BLE001
        b.f("E_SIGNATUR", "beleg")
        return None
    try:
        x = json.loads(inhalt)
    except ValueError:
        b.f("E_TYP", "beleg")
        return None
    if x.get("kanon") != kanon.MARKE:
        b.f("E_KANON_MARKE_FEHLT", "beleg")
    elif not kanon.ist_kanonisch(inhalt):
        b.f("E_NICHT_KANONISCH", "beleg")
    if x.get("heimat") != heimat:
        b.f("E_FREMDE_HEIMAT", "beleg")
    if art == "session":
        if x.get("session_uuid") != schluessel:
            b.f("E_BELEG_BINDUNG", "session_uuid")
    elif x.get("art") != art or x.get("schluessel") != schluessel:
        b.f("E_BELEG_BINDUNG", "art")
    if "signiert" not in x:
        b.f("E_SIGNIERT_FEHLT", "beleg")
    else:
        zeit(b, "signiert", x["signiert"], jetzt)
    meta = {"heimat", "session_uuid", "art", "schluessel", "kanon", "signiert"}
    offen = {k: v for k, v in d.items() if k != "beleg" and k not in meta}
    if art in ("session", "nutzer", "teilnahme") and {k: v for k, v in x.items() if k not in meta} != offen:
        b.f("E_BELEG_ABWEICHUNG", "beleg")
    return x


def eintrag(e: dict, heimat: str, oeffentlich: str | None, jetzt: datetime | None = None, mit_beleg: bool = True) -> Befund:
    """Ein Eintrag aus /fed/v1/changes bzw. /fed/v1/relay: {art, schluessel, daten}."""
    art, k, d = e.get("art"), str(e.get("schluessel") or ""), e.get("daten")
    if art == "session":
        b = session(d, jetzt)
        if isinstance(d, dict) and d.get("session_uuid") not in (None, k):
            b.f("E_BELEG_BINDUNG", "session_uuid")
    elif art == "nutzer":
        b = nutzer(d)
    elif art == "spot":
        b = spot(d)
    elif art == "teilnahme":
        b = teilnahme(d, k)
    elif isinstance(art, str) and art.startswith("loeschung_"):
        b = Befund()
        if art in ("loeschung_session", "loeschung_nutzer", "loeschung_teilnahme") and mit_beleg:
            beleg(b, d or {}, art, k, heimat, oeffentlich, jetzt)
        elif art == "loeschung_konto" and mit_beleg and (d or {}).get("beleg"):
            # Beleg seit AUFTRAG-3 (14.11.2026); aeltere Kontoloeschungen im Log haben keinen — dann ohne Pruefung
            beleg(b, d or {}, art, k, heimat, oeffentlich, jetzt)
        return b
    else:
        return Befund()                     # unbekannte Art: ignorieren (Auftrag: unbekanntes nicht ablehnen)
    if mit_beleg and art in ("session", "nutzer", "teilnahme") and isinstance(d, dict):
        beleg(b, d, art, k, heimat, oeffentlich, jetzt)
    return b


def nachricht(j: dict) -> Befund:
    """Huelle einer /changes-Antwort."""
    b = Befund()
    if not isinstance(j, dict):
        b.f("E_TYP")
        return b
    if "protokoll" not in j:
        b.f("E_PROTOKOLL_FEHLT")
    elif isinstance(j["protokoll"], bool) or not isinstance(j["protokoll"], int):
        b.f("E_TYP", "protokoll")
    return b


def entscheiden(alt: datetime | None, neu: datetime | None, weitergereicht: bool) -> bool:
    """Reine Regel (auch fuer die Pruefvektoren): gilt ein Eintrag mit Zeit `neu`, wenn `alt` bekannt ist?"""
    if neu is None:
        # Beleg ohne Zeit (aeltere Fassung): vom direkten Partner weiter gueltig (seine /changes kommen geordnet und
        # antwort-signiert); weitergereicht nur, solange wir noch nichts Datiertes kennen.
        return alt is None or not weitergereicht
    return alt is None or neu > alt.astimezone(timezone.utc)
