"""Betreiber-Manifest eines Knotens (Review C1 + C17, Jan 02.12.2026 „vor Livegang direkt umsetzen").

Jeder Knoten veroeffentlicht mit seinem KNOTENSCHLUESSEL signiert, wer ihn betreibt und unter welchen Regeln:

    GET /fed/v1/manifest  (oeffentlich, ohne Anmeldung)  ->  {"inhalt": "<jcs>", "sig": "<b64, Knotenschluessel>"}

    inhalt = {"art": "manifest", "kanon": "jcs1", "format": 1, "instanz", "schluessel", "ausgestellt",
              "betreiber": {"name", "kontakt_datenschutz"},
              "rechtsraum": "DE",            # Land (ISO 3166-1 alpha-2), dessen Recht fuer den Betreiber gilt
              "hosting_land": "DE",          # Land, in dem die Daten liegen (Rechenzentrum)
              "eu_ewr": true,                # beide Laender in EU/EWR (abgeleitet, nicht waehlbar)
              "drittland": null | {"grundlage": "angemessenheit|standardvertragsklauseln|bcr|andere", "text"},
              "stufen": [1, 2],              # Stufen, die der Betreiber anbietet
              "avv_bereit": false,           # schliesst einen AVV ab (Voraussetzung fuer Stufe 3/4 bei fremden Betreibern)
              "vereinbarung": null | {"fassung": "nv-4", "sha256": "<Text DE+EN>", "angenommen": "...Z"}}

Regeln (Netzvereinbarung, netzvereinbarung_de.md Abschnitt 9 „Knoten ausserhalb von EU/EWR"):
  * Rechtsraum und Hosting-Land sind Pflicht. Liegt eines davon ausserhalb von EU/EWR, ist die Grundlage der
    Uebermittlung Pflicht (`drittland.grundlage`); ohne sie speichert der Knoten das Manifest nicht.
  * Stufe 3/4 im Angebot nur mit `avv_bereit`.
  * Die Annahme der Netzvereinbarung haelt das Manifest fest (Fassung + SHA-256 des Textes + Zeit). Nur die AKTUELLE
    Fassung zaehlt als angenommen (`vollstaendig`).
  * Die signierte Serverliste referenziert das Manifest je Server (`manifest` = sha256 des Inhalts, dazu `rechtsraum`,
    `hosting_land`, `eu`), scripts/federation/serverliste.py `server --manifest`. Damit kennt jeder Knoten das Land jedes
    gelisteten Knotens, auch ohne direkte Verbindung; das volle Manifest holt man oeffentlich beim Knoten selbst.

Partner holen das Manifest beim Info-Abruf (hoechstens alle 10 min, abgleich._protokoll_holen), wenn sich der Stand in
/fed/v1/info aendert, pruefen es gegen den eingetragenen (bzw. gepinnten) Schluessel und merken es in
fed_partner.manifest_json. Fahrer sehen daraus im Mesh und in /api/fed/empfaenger, welche Server ausserhalb der EU liegen.
Gespeichert wird beim Knoten selbst in inst_einstellung „manifest" (Admin › Federation › Auftritt › Manifest).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from . import kanon

log = logging.getLogger(__name__)

SCHLUESSEL = "manifest"            # inst_einstellung
FORMAT = 1
# EU-27 + EWR (Island, Liechtenstein, Norwegen). Griechenland = GR (ISO), nicht EL.
EU_EWR = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO".split())
GRUNDLAGEN = ("angemessenheit", "standardvertragsklauseln", "bcr", "andere")
_LAND = re.compile(r"^[A-Z]{2}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Netzvereinbarung (Review C17): Text liegt im Paket neben diesem Modul, DE und EN. Fassung bei JEDER inhaltlichen
# Aenderung hochzaehlen (dann muss jeder Betreiber neu annehmen; Test prueft, dass beide Dateien die Fassung nennen).
VEREINBARUNG_FASSUNG = "nv-4"   # nv-4 (09.12.2026): 4.4 Herkunftsangaben (Geraet/Quelle) bleiben sichtbar, Hersteller-Regeln
_ORDNER = Path(__file__).resolve().parent


def vereinbarung_text(sprache: str = "de") -> str:
    return (_ORDNER / f"netzvereinbarung_{'en' if sprache == 'en' else 'de'}.md").read_text(encoding="utf-8")


def vereinbarung_sha256() -> str:
    """SHA-256 ueber beide Fassungen (DE, NUL, EN) — wer annimmt, nimmt genau diese Bytes an."""
    return hashlib.sha256(vereinbarung_text("de").encode() + b"\n\x00\n" + vereinbarung_text("en").encode()).hexdigest()


def ist_eu(land: str | None) -> bool:
    return bool(land) and land.upper() in EU_EWR


def _text(v, n: int) -> str:
    return re.sub(r"[\x00-\x1f]", " ", str(v or "")).strip()[:n]


def pruefen_eingabe(d: dict) -> dict:
    """Admin-Eingabe -> gespeicherter Wert. ValueError mit Text bei Regelverstoss (die Oberflaeche zeigt ihn)."""
    if not isinstance(d, dict):
        raise ValueError("Manifest fehlt")
    m = {"betreiber_name": _text(d.get("betreiber_name"), 200), "kontakt_datenschutz": _text(d.get("kontakt_datenschutz"), 300),
         "rechtsraum": _text(d.get("rechtsraum"), 10).upper(), "hosting_land": _text(d.get("hosting_land"), 10).upper(),
         "avv_bereit": bool(d.get("avv_bereit")),
         "drittland_grundlage": _text(d.get("drittland_grundlage"), 40) or None,
         "drittland_text": _text(d.get("drittland_text"), 500)}
    try:
        st = sorted({int(x) for x in (d.get("stufen") or [1])})
    except (TypeError, ValueError):
        raise ValueError("Stufen: nur Zahlen 1–5") from None
    if not st or st[0] < 1 or st[-1] > 5 or 1 not in st:
        raise ValueError("Stufen: 1–5, Stufe 1 gehoert immer dazu")
    m["stufen"] = st
    if not m["betreiber_name"]:
        raise ValueError("Betreiber (Name) fehlt")
    if not m["kontakt_datenschutz"]:
        raise ValueError("Kontakt fuer Datenschutz fehlt (Mail oder Adresse)")
    for k, name in (("rechtsraum", "Rechtsraum"), ("hosting_land", "Hosting-Land")):
        if not _LAND.match(m[k]):
            raise ValueError(f"{name}: Laendercode mit zwei Buchstaben (ISO 3166-1, z. B. DE, CH, US)")
    if ist_eu(m["rechtsraum"]) and ist_eu(m["hosting_land"]):
        m["drittland_grundlage"], m["drittland_text"] = None, ""
    else:
        if m["drittland_grundlage"] not in GRUNDLAGEN:
            raise ValueError("Ausserhalb von EU/EWR: Grundlage der Uebermittlung angeben (Angemessenheitsbeschluss, "
                             "Standardvertragsklauseln, verbindliche interne Vorschriften oder andere)")
        if m["drittland_grundlage"] == "andere" and not m["drittland_text"]:
            raise ValueError("Grundlage „andere“: bitte beschreiben")
    if (3 in st or 4 in st) and not m["avv_bereit"]:
        raise ValueError("Stufe 3/4 anbieten geht nur mit AVV-Bereitschaft")
    return m


def gespeichert(db: Session) -> tuple[dict | None, datetime | None]:
    from .auftritt import InstEinstellung
    e = db.get(InstEinstellung, SCHLUESSEL)
    if e is None:
        return None, None
    try:
        w = json.loads(e.wert_json)
    except ValueError:
        return None, None
    return (w if isinstance(w, dict) else None), e.geaendert_at


def speichern(db: Session, eingabe: dict, admin_id: int | None) -> dict:
    """Neue Angaben speichern; die bisherige Annahme der Netzvereinbarung bleibt erhalten (sie ist eigene Handlung)."""
    from .auftritt import InstEinstellung, _jetzt
    m = pruefen_eingabe(eingabe)
    alt, _ = gespeichert(db)
    if alt and alt.get("vereinbarung"):
        m["vereinbarung"] = alt["vereinbarung"]
    e = db.get(InstEinstellung, SCHLUESSEL) or InstEinstellung(schluessel=SCHLUESSEL, wert_json="null")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(m, ensure_ascii=False), admin_id, _jetzt()
    db.add(e)
    db.commit()
    return m


def annehmen(db: Session, fassung: str, sha: str, admin_id: int | None) -> dict:
    """Betreiber nimmt die Netzvereinbarung an — nur genau die aktuelle Fassung mit genau diesem Text-Hash."""
    from .auftritt import InstEinstellung, _jetzt
    if fassung != VEREINBARUNG_FASSUNG or sha != vereinbarung_sha256():
        raise ValueError("Die Netzvereinbarung hat sich geaendert — bitte die aktuelle Fassung lesen und erneut annehmen")
    m, _ = gespeichert(db)
    if not m:
        raise ValueError("Erst die Betreiber-Angaben speichern")
    jetzt = _jetzt()
    m["vereinbarung"] = {"fassung": fassung, "sha256": sha, "angenommen": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "von": admin_id}
    e = db.get(InstEinstellung, SCHLUESSEL)
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(m, ensure_ascii=False), admin_id, jetzt
    db.commit()
    return m


def inhalt_bauen(m: dict, ausgestellt: datetime, instanz: str, schluessel: str) -> dict:
    eu = ist_eu(m.get("rechtsraum")) and ist_eu(m.get("hosting_land"))
    v = m.get("vereinbarung") or None
    return {"art": "manifest", "kanon": kanon.MARKE, "format": FORMAT, "instanz": instanz, "schluessel": schluessel,
            "ausgestellt": ausgestellt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "betreiber": {"name": m.get("betreiber_name") or "", "kontakt_datenschutz": m.get("kontakt_datenschutz") or ""},
            "rechtsraum": m.get("rechtsraum") or "", "hosting_land": m.get("hosting_land") or "", "eu_ewr": eu,
            "drittland": None if eu else {"grundlage": m.get("drittland_grundlage") or "", "text": m.get("drittland_text") or ""},
            "stufen": list(m.get("stufen") or [1]), "avv_bereit": bool(m.get("avv_bereit")),
            "vereinbarung": ({"fassung": v["fassung"], "sha256": v["sha256"], "angenommen": v["angenommen"]}
                             if isinstance(v, dict) and v.get("fassung") else None)}


def eigenes(db: Session) -> dict | None:
    """Signiertes eigenes Manifest {inhalt, sig} oder None (noch nicht eingerichtet). Ed25519 ist deterministisch:
    gleicher Inhalt -> gleiche Signatur, deshalb ohne Zwischenspeicher."""
    from . import konfig
    m, at = gespeichert(db)
    if not m or at is None:
        return None
    inhalt = kanon.jcs(inhalt_bauen(m, at, konfig.instanz(), konfig.oeffentlich_b64()))
    return {"inhalt": inhalt, "sig": base64.b64encode(konfig.privat().sign(inhalt.encode())).decode()}


def hash_von(paket: dict | None) -> str | None:
    if not isinstance(paket, dict) or not isinstance(paket.get("inhalt"), str):
        return None
    return hashlib.sha256(paket["inhalt"].encode()).hexdigest()


def stand(db: Session) -> str | None:
    """Fuer /fed/v1/info: sha256 des eigenen Manifest-Inhalts (Partner holen bei neuem Stand)."""
    return hash_von(eigenes(db))


def pruefen(paket: dict, schluessel: str, instanz: str | None = None) -> dict | None:
    """Manifest eines Knotens pruefen: Signatur mit SEINEM Schluessel, kanonisch, art/instanz/schluessel passen."""
    from . import konfig
    if not isinstance(paket, dict) or not isinstance(paket.get("inhalt"), str) or not isinstance(paket.get("sig"), str):
        return None
    try:
        konfig.lade_oeffentlich(schluessel).verify(base64.b64decode(paket["sig"]), paket["inhalt"].encode())
        d = json.loads(paket["inhalt"])
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict) or d.get("art") != "manifest" or d.get("kanon") != kanon.MARKE or kanon.jcs(d) != paket["inhalt"]:
        return None
    if d.get("schluessel") != schluessel or (instanz and str(d.get("instanz") or "").lower() != instanz.lower()):
        return None
    if not _LAND.match(str(d.get("rechtsraum") or "")) or not _LAND.match(str(d.get("hosting_land") or "")):
        return None
    return d


def fehlt(d: dict | None) -> list[str]:
    """Was einem (geprueften) Manifest-Inhalt zur Vollstaendigkeit fehlt — leer = vollstaendig, aktuelle Fassung angenommen."""
    if not d:
        return ["manifest"]
    aus = []
    if not (d.get("betreiber") or {}).get("name"):
        aus.append("betreiber")
    if not (d.get("betreiber") or {}).get("kontakt_datenschutz"):
        aus.append("kontakt_datenschutz")
    if not d.get("eu_ewr") and not ((d.get("drittland") or {}).get("grundlage") in GRUNDLAGEN):
        aus.append("drittland_grundlage")
    v = d.get("vereinbarung") or {}
    if v.get("fassung") != VEREINBARUNG_FASSUNG or v.get("sha256") != vereinbarung_sha256():
        aus.append("vereinbarung")
    return aus


# ------------------------------------------------------------------ Partner
def holen(db: Session, p, neuer_stand) -> bool:
    """Nach dem Info-Abruf: neuer Stand -> /fed/v1/manifest holen und pruefen. True = geaendert (committet selbst)."""
    import httpx
    from . import serverliste
    st = neuer_stand if isinstance(neuer_stand, str) and _HEX64.match(neuer_stand) else None
    alt = None
    try:
        alt = json.loads(p.manifest_json) if p.manifest_json else None
    except ValueError:
        alt = None
    if st is None:
        if p.manifest_json is not None:
            p.manifest_json, p.manifest_at = None, datetime.now(timezone.utc)
            db.commit()
            return True
        return False
    if isinstance(alt, dict) and alt.get("hash") == st:
        return False
    schluessel = serverliste.schluessel_von(p.instanz) or p.schluessel     # gepinnt schlaegt eingetragen
    r = httpx.get((p.abruf_url or p.basis_url).rstrip("/") + "/fed/v1/manifest", timeout=10, follow_redirects=False)
    if r.status_code != 200 or len(r.content) > 64 * 1024:
        log.info("Federation: Manifest von %s nicht geholt: HTTP %s", p.instanz, r.status_code)
        return False
    paket = r.json()
    d = pruefen(paket, schluessel, p.instanz)
    if d is None:
        log.warning("Federation: Manifest von %s ungueltig signiert oder unvollstaendig — nicht uebernommen", p.instanz)
        return False
    h = hash_von(paket)
    p.manifest_json = json.dumps({"hash": h, "inhalt": paket["inhalt"], "sig": paket["sig"]}, ensure_ascii=False)
    p.manifest_at = datetime.now(timezone.utc)
    db.commit()
    return True


def von_partner(p) -> dict | None:
    """Gepruefter Manifest-Inhalt eines Partners (aus fed_partner.manifest_json) oder None."""
    try:
        j = json.loads(p.manifest_json) if getattr(p, "manifest_json", None) else None
        return json.loads(j["inhalt"]) if isinstance(j, dict) and isinstance(j.get("inhalt"), str) else None
    except (ValueError, KeyError, TypeError):
        return None


def liste_stimmt(instanz: str, h: str | None) -> bool | None:
    """Stimmt der Manifest-Hash mit dem in der signierten Serverliste ueberein? None = Liste nennt keinen."""
    from . import serverliste
    e = serverliste.eintrag_von(instanz) or {}
    if not e.get("manifest"):
        return None
    return e.get("manifest") == h


def land(db: Session, instanz: str, partner=None) -> dict | None:
    """Land/Rechtsraum eines Knotens fuer Fahrer-Hinweise: eigenes Manifest, sonst gepruefter Partner-Manifest, sonst
    die Angaben der signierten Serverliste. None = unbekannt."""
    from . import konfig, serverliste
    d = None
    if instanz == konfig.instanz():
        e = eigenes(db)
        d = json.loads(e["inhalt"]) if e else None
    elif partner is not None:
        d = von_partner(partner)
    if d:
        return {"hosting_land": d.get("hosting_land"), "rechtsraum": d.get("rechtsraum"), "eu": bool(d.get("eu_ewr")),
                "grundlage": (d.get("drittland") or {}).get("grundlage"), "quelle": "manifest"}
    e = serverliste.eintrag_von(instanz)
    if e and e.get("hosting_land"):
        return {"hosting_land": e.get("hosting_land"), "rechtsraum": e.get("rechtsraum"),
                "eu": bool(e.get("eu", ist_eu(e.get("hosting_land")) and ist_eu(e.get("rechtsraum")))),
                "grundlage": e.get("drittland"), "quelle": "serverliste"}
    return None


def drittlaender(db: Session, instanzen) -> list[dict]:
    """Welche dieser Knoten liegen (laut Manifest/Serverliste) ausserhalb von EU/EWR — fuer den Hinweis an Fahrer."""
    from .modelle import FedPartner
    partner = {p.instanz: p for p in db.query(FedPartner)}
    aus = []
    for i in sorted({x for x in instanzen if x}):
        la = land(db, i, partner.get(i))
        if la and not la["eu"]:
            aus.append({"instanz": i, **la})
    return aus
