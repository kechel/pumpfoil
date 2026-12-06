"""Signierte Serverliste = Verzeichnis der Instanzen + Sperrliste (Baustein 7, 12.11.2026).

Konzept: docs/FEDERATION.md „Serverliste: signiert, in die Apps eingebaut" (Jan, 03.11.2026: „es muss aber auch
blacklists geben und signierte updates von serverlisten"). Format (kanonisch nach RFC 8785, kanon=jcs1):

    {"v": 17, "ausgestellt": "...Z", "kanon": "jcs1",
     "server":   [{"id": "node1.pumpfoil.org", "url": "https://node1.pumpfoil.org", "key": "<Ed25519 b64>",
                   "rolle": ["root"], "region": "EU", "betreiber": "..."}],
     "gesperrt": [{"id": "...", "key": "...", "seit": "...Z", "grund": "..."}]}
    + Signatur des WURZELSCHLUESSELS ueber genau diese Bytes: {"inhalt": "<jcs>", "sig": "<b64>"}

Regeln: nur hoehere `v` gilt (kein Zurueckdrehen — ein alter Stand kann keine Sperre aufheben); der Wurzelschluessel
ist NICHT der Knoten-Schluessel; Sperren schlagen alles. Wirkung hier:
  * gesperrte Instanz: kein Abgleich, keine Anfrage von ihr angenommen, nichts von ihr weitergereicht;
  * Schluessel-Pinning: steht eine Instanz in der Liste, gilt NUR der Schluessel aus der Liste (statt „Domain ist
    Identitaet" + https-Abruf) — ein Angreifer mit der Domain, aber ohne den Schluessel, kommt nicht durch.
Ohne konfigurierte Wurzelschluessel bleibt alles wie bisher (Liste wird ignoriert).

WURZEL 2-VON-3 (Review C1, Jan 02.12.2026 „vor Livegang direkt umsetzen"): es gibt DREI Wurzelschluessel (Ed25519). Ihre
oeffentlichen Teile stehen fest hier im Code (`WURZELN`), die privaten liegen offline bei den Verwahrern — nie im Repo,
nie auf einem Knoten. Eine Serverliste (und die eingebettete Paketliste) gilt nur mit gueltigen Signaturen von
mindestens ZWEI verschiedenen dieser Schluessel (`SCHWELLE`):

    {"inhalt": "<jcs>", "sigs": [{"key": "<oeffentl. b64>", "sig": "<b64>"}, ...]}

Erzeugen/Signieren/Zusammenfuehren: scripts/federation/serverliste.py (wurzel-drei, teilsignieren, zusammenfuehren).
Jeder Server-Eintrag kann sein Betreiber-Manifest referenzieren (`manifest` = sha256 des signierten Manifest-Inhalts,
dazu `rechtsraum`, `hosting_land`, `eu`), s. manifest.py.

UEBERGANG (VOR LIVEGANG ENTFERNEN): solange `VOR_LIVEGANG = True` gilt zusaetzlich die alte
Einzelsignatur `sig` gegen FED_WURZEL aus der .env (Testnetz-Wurzel), und statt `WURZELN` duerfen die drei oeffentlichen
Schluessel auch aus FED_WURZELN (.env, durch Komma getrennt) kommen. Beim Livegang: `VOR_LIVEGANG = False`, `WURZELN`
mit Jans echten Schluesseln fuellen — dann zaehlt NUR noch 2-von-3 aus dem Code.

TESTNETZ (06.12.2026, Phase A): ein Knoten mit FED_TESTNETZ=1 (konfig.testnetz()) nimmt die drei oeffentlichen
Wurzelschluessel IMMER aus FED_WURZELN — auch nach dem Livegang (ein Testnetz bleibt ein Testnetz, mit eigenen
Test-Wurzeln, nie mit den echten aus dem Code). Ohne FED_TESTNETZ wird FED_WURZELN nach dem Livegang ignoriert. Die
Lockerungen fuer Testnetze (Fassungen ohne 7-Tage-Vorlauf, Manifest nur Warnung im Werkzeug) haengen an `lockerungen()`
= VOR_LIVEGANG oder Testnetz. Die alte Einzelsignatur `sig` (FED_WURZEL) haengt NUR an VOR_LIVEGANG, auch im Testnetz.

ARBEITSSCHLUESSEL (Delegation, Jan 02.12.2026: „die drei Wurzelschluessel liegen offline bei mir" — Routine wie die
Paketliste nach jedem Deploy oder eine neue Auswertungs-Fassung ist mit Offline-Schluesseln nicht machbar). Die mit
2-von-3 signierte Serverliste nennt Arbeitsschluessel:

    "arbeit": [{"key": "<Ed25519 b64>", "zweck": ["pakete", "fassungen"], "gueltig_bis": "...Z" (optional),
                "name": "..." (optional, nur Anzeige)}]

Paketliste und Fassungen der Auswertung reisen als EIGENE Dokumente, signiert von einem Arbeitsschluessel mit passendem
Zweck (`ARTEN`), jedes mit eigener steigender Version `v` (kein Zurueckdrehen, je Art):

    {"inhalt": "<jcs {art: "pakete"|"fassungen", v, ausgestellt, kanon: jcs1, ...}>", "sigs": [{"key": "<b64>", "sig": "<b64>"}]}

  * gueltig = Signatur eines Arbeitsschluessels, der in der AKTUELLEN Wurzel-Liste mit diesem Zweck steht und nicht
    abgelaufen ist — ODER (Notfall, z. B. alle Arbeitsschluessel entzogen) 2-von-3 Wurzel wie die Liste selbst;
  * nur die Wurzel setzt, tauscht oder entzieht Arbeitsschluessel (sie stehen in der Wurzel-signierten Liste; eine Liste,
    die nur ein Arbeitsschluessel signiert hat, gilt nirgends);
  * ENTZOGEN oder ABGELAUFEN (Entscheidung 02.12.2026): seine Dokumente gelten sofort nicht mehr — auch die zuletzt
    angenommenen; es bleibt NICHTS „zuletzt Gueltiges" stehen. Grund: entzogen wird vor allem nach einem Verdacht, dann
    waere gerade das Letzte das Verdaechtige. Folge: keine Paketliste (/fed/v1/pakete leer) bzw. keine Fassungen (die
    Wertung schliesst nichts aus, wie vor der ersten Fassung), bis der neue Schluessel neu signiert
    (`scripts/federation/serverliste.py umsignieren`). Planmaessiger Tausch daher in drei Schritten ohne Luecke: neuen
    Schluessel dazu (Wurzel), Dokumente mit ihm umsignieren, alten entziehen (Wurzel);
  * Version: hoeher als das gespeicherte Dokument derselben Art — solange dieses noch gilt; gilt es nicht mehr
    (entzogen), wird das naechste gueltige angenommen.
Verteilung wie die Liste: `holen` fragt Partner nach /fed/v1/serverliste, /fed/v1/pakete, /fed/v1/fassungen;
einspielen auf einem Knoten mit `fed.py serverliste-einspielen <datei>` (erkennt die Art).

Wurzel (offline, 2-von-3) bleibt noetig nur fuer: Arbeitsschluessel setzen/tauschen/entziehen, Server aufnehmen/
entfernen (Schluessel-Pinning, Betreiber, Manifest, Land), Sperren/Entsperren.

Die frueher IN die Serverliste eingebetteten Felder `pakete` (Wurzel-signierte Paketliste) und `auswertung` (Fassungen)
gelten seit 06.12.2026 nicht mehr (Aufraeumen vor dem Livegang: alle Knoten holen die eigenen Dokumente, der
Testnetz-Arbeitsschluessel steht in der Serverliste); stehen sie noch in einer Liste, werden sie ignoriert.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from pathlib import Path

from . import kanon

log = logging.getLogger(__name__)
# Zwischenspeicher je Prozess. Gueltig nur, solange die Datei(en) unveraendert sind (mtime/Groesse/Inode, `_stempel`) und
# hoechstens 60 s (Ablauf von Arbeitsschluesseln). Grund (Jan 02.12.2026): eingespielt wird in einem ANDEREN Prozess
# (fed.py serverliste-einspielen, Abgleich-Takt `holen`), pumpfoil.org laeuft mit 4 uvicorn-Workern — ein reiner
# Zeit-Cache zeigte in /fed/v1/info und im Admin noch den alten Stand. Ein stat() je Aufruf kostet Mikrosekunden.
_CACHE: dict = {"liste": None, "t": 0.0, "stempel": None}
_DOK_CACHE: dict = {}
_TTL = 60.0


def _stempel(*pfade) -> tuple:
    out = []
    for p in pfade:
        try:
            st = p.stat()
            out.append((st.st_mtime_ns, st.st_size, st.st_ino))
        except OSError:
            out.append(None)
    return tuple(out)


def cache_leeren() -> None:
    """Alle Zwischenspeicher dieses Prozesses verwerfen (nach Einspielen/Holen; Tests)."""
    _CACHE.update(liste=None, t=0.0, stempel=None)
    _DOK_CACHE.clear()

# Eigene, vom Arbeitsschluessel signierte Dokumente: art -> noetiger Zweck des Arbeitsschluessels
ARTEN: dict[str, str] = {"pakete": "pakete", "fassungen": "fassungen"}


# Oeffentliche Teile der drei Wurzelschluessel (Base64, 32 Byte Ed25519) — FEST im Code, nie aus dem Netz. Leer, bis Jan
# die echten Schluessel erzeugt (scripts/federation/serverliste.py wurzel-drei); dann genau drei Eintraege.
WURZELN: tuple[str, ...] = ()
SCHWELLE = 2          # so viele VERSCHIEDENE Wurzelschluessel muessen gueltig signiert haben

# VOR LIVEGANG ENTFERNEN bzw. auf False (Livegang-Checkliste „Wurzel 2-von-3"). Solange True:
#   * Fassungen der gemeinsamen Auswertung gelten sofort (scripts/federation/serverliste.py, Jan 30.11.2026),
#   * die alte Einzelsignatur `sig` gegen FED_WURZEL (Testnetz-Wurzel) wird noch angenommen,
#   * die drei oeffentlichen Wurzelschluessel duerfen statt aus WURZELN aus FED_WURZELN (.env) kommen.
VOR_LIVEGANG = True


def testnetz() -> bool:
    """Knoten eines Testnetzes (FED_TESTNETZ=1, konfig.testnetz)."""
    from . import konfig
    return konfig.testnetz()


def lockerungen() -> bool:
    """Testnetz-Lockerungen aktiv? Vor dem Livegang ueberall, danach nur auf Testnetz-Knoten (FED_TESTNETZ=1)."""
    return bool(VOR_LIVEGANG) or testnetz()


def wurzel() -> str | None:
    """UEBERGANG: alter einzelner Test-Wurzelschluessel (FED_WURZEL, .env) — gilt nur, solange VOR_LIVEGANG."""
    if not VOR_LIVEGANG:
        return None
    return (os.environ.get("FED_WURZEL") or "").strip() or None


def wurzeln() -> tuple[str, ...]:
    """Die drei oeffentlichen Wurzelschluessel: Testnetz (FED_TESTNETZ=1) immer aus FED_WURZELN; sonst aus dem Code, nur
    vor dem Livegang ersatzweise aus FED_WURZELN."""
    env = tuple(k.strip() for k in (os.environ.get("FED_WURZELN") or "").split(",") if k.strip())
    if testnetz():
        return env
    if WURZELN:
        return tuple(WURZELN)
    if VOR_LIVEGANG:
        return env
    return ()


def konfiguriert() -> bool:
    """Wird eine Serverliste ueberhaupt geprueft? (2-von-3 moeglich oder Uebergang mit FED_WURZEL)"""
    return len(set(wurzeln())) >= SCHWELLE or bool(wurzel())


def modus() -> str | None:
    """Anzeige im Admin: "2-von-3" (nur Mehrfachsignatur), "uebergang" (zusaetzlich alte Einzelsignatur), None (aus)."""
    if len(set(wurzeln())) >= SCHWELLE:
        return "uebergang" if wurzel() else "2-von-3"
    return "uebergang" if wurzel() else None


def gueltige_signierer(inhalt: str, sigs, erlaubt) -> set[str]:
    """Welche der erlaubten Wurzelschluessel haben `inhalt` gueltig signiert? (doppelte/fremde Schluessel zaehlen nicht)"""
    from . import konfig
    gut: set[str] = set()
    erlaubt = set(erlaubt or ())
    if not isinstance(sigs, list):
        return gut
    for e in sigs:
        if not isinstance(e, dict):
            continue
        k, sig = e.get("key"), e.get("sig")
        if not isinstance(k, str) or not isinstance(sig, str) or k not in erlaubt or k in gut:
            continue
        try:
            konfig.lade_oeffentlich(k).verify(base64.b64decode(sig), inhalt.encode())
            gut.add(k)
        except Exception:  # noqa: BLE001
            continue
    return gut


def _pfad() -> Path:
    from ..config import get_settings
    return get_settings().data_dir / "fed-serverliste.json"


def _einzeln_gueltig(inhalt: str, sig, k: str) -> bool:
    from . import konfig
    if not isinstance(sig, str):
        return False
    try:
        konfig.lade_oeffentlich(k).verify(base64.b64decode(sig), inhalt.encode())
        return True
    except Exception:  # noqa: BLE001
        return False


def pruefen(paket: dict, schluessel: str | None = None, wurzel_liste=None) -> dict | None:
    """Gueltig signiertes Paket -> Inhalt, sonst None.

    Regel: mindestens SCHWELLE (2) verschiedene der drei Wurzelschluessel (`sigs`). UEBERGANG (nur VOR_LIVEGANG): auch die
    alte Einzelsignatur `sig` gegen FED_WURZEL. `schluessel` = ausdruecklich EIN Schluessel (Werkzeug `pruefen
    --oeffentlich`, Testnetz), `wurzel_liste` = andere drei Schluessel als die konfigurierten (Werkzeug/Tests)."""
    if not isinstance(paket, dict):
        return None
    inhalt = paket.get("inhalt")
    if not isinstance(inhalt, str):
        return None
    if schluessel:
        ok = _einzeln_gueltig(inhalt, paket.get("sig"), schluessel)
    else:
        erlaubt = tuple(wurzel_liste) if wurzel_liste is not None else wurzeln()
        ok = len(set(erlaubt)) >= SCHWELLE and len(gueltige_signierer(inhalt, paket.get("sigs"), erlaubt)) >= SCHWELLE
        if not ok and wurzel_liste is None and wurzel():
            ok = _einzeln_gueltig(inhalt, paket.get("sig"), wurzel())      # UEBERGANG — vor Livegang entfernen
    if not ok:
        return None
    try:
        d = json.loads(inhalt)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict):
        return None
    if d.get("kanon") != kanon.MARKE or kanon.jcs(d) != inhalt or not isinstance(d.get("v"), int):
        return None
    return d


def aktuell() -> dict | None:
    """Die hoechste gueltige Liste, die dieser Knoten kennt (Datei; gemerkt, solange die Datei unveraendert ist, hoechstens
    60 s — eine von einem anderen Prozess eingespielte Liste gilt hier sofort)."""
    st = _stempel(_pfad())
    if time.time() - _CACHE["t"] < _TTL and _CACHE.get("stempel") == st:
        return _CACHE["liste"]
    d = None
    try:
        d = pruefen(json.loads(_pfad().read_text()))
    except (OSError, ValueError):
        pass
    _CACHE.update(liste=d, t=time.time(), stempel=st)
    return d


def paket() -> dict | None:
    try:
        p = json.loads(_pfad().read_text())
        return p if pruefen(p) else None
    except (OSError, ValueError):
        return None


def uebernehmen(p: dict) -> bool:
    """Neues Paket annehmen, wenn gueltig und HOEHERE Version (kein Zurueckdrehen). Neu schreiben und tauschen."""
    d = pruefen(p)
    if d is None:
        return False
    alt = aktuell()
    if alt is not None and d["v"] <= alt["v"]:
        return False
    ziel = _pfad()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(p))
    os.replace(tmp, ziel)
    cache_leeren()                       # neuer Stand sofort (Arbeitsschluessel koennen sich geaendert haben)
    log.info("Federation: Serverliste v%s uebernommen (%d Server, %d gesperrt)", d["v"], len(d.get("server") or []),
             len(d.get("gesperrt") or []))
    return True


def gesperrt(instanz: str | None, schluessel: str | None = None) -> bool:
    """Eintrag MIT `key` sperrt genau diesen Schluessel (Entsperren = neu eintragen mit neuem Schluessel, die Sperrliste
    waechst nur); Eintrag OHNE `key` sperrt die ganze Domain. Ohne bekannten Schluessel gilt der gelistete."""
    d = aktuell()
    if not d or not instanz:
        return False
    i = instanz.lower()
    k = schluessel or schluessel_von(i)
    for g in d.get("gesperrt") or []:
        if g.get("key"):
            if k and g["key"] == k:
                return True
            if k is None and g.get("id") == i:
                return True              # Schluessel unbekannt: vorsichtshalber gesperrt
        elif g.get("id") == i:
            return True
    return False


# ------------------------------------------------------------------ Arbeitsschluessel + eigene Dokumente
def _zeit(x) -> float | None:
    from datetime import datetime, timezone
    try:
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def arbeitsschluessel(zweck: str | None = None, liste: dict | None = None, jetzt: float | None = None) -> list[dict]:
    """Gueltige Arbeitsschluessel laut (aktueller) Wurzel-Liste: Schluessel 32 Byte, Zweck-Liste, nicht abgelaufen.
    Unlesbare Eintraege (z. B. kaputtes gueltig_bis) gelten nicht — im Zweifel kein Schluessel."""
    d = aktuell() if liste is None else liste
    jetzt = time.time() if jetzt is None else jetzt
    out = []
    for e in (d or {}).get("arbeit") or []:
        if not isinstance(e, dict) or not isinstance(e.get("key"), str) or not isinstance(e.get("zweck"), list):
            continue
        try:
            if len(base64.b64decode(e["key"], validate=True)) != 32:
                continue
        except Exception:  # noqa: BLE001
            continue
        if e.get("gueltig_bis") is not None:
            bis = _zeit(e["gueltig_bis"])
            if bis is None or jetzt >= bis:
                continue
        if zweck is not None and zweck not in e["zweck"]:
            continue
        out.append(e)
    return out


def dok_pruefen(p: dict, art: str, liste: dict | None = None, wurzel_liste=None) -> dict | None:
    """Eigenes Dokument (`ARTEN`) -> Inhalt, wenn gueltig, sonst None. Gueltig mit der Signatur eines Arbeitsschluessels,
    der in `liste` (Vorgabe: die aktuelle Wurzel-Liste) mit dem Zweck dieser Art steht, oder mit 2-von-3 Wurzel (Notfall).
    Der Inhalt muss kanonisch sein, `art` passen und `v` eine Ganzzahl sein."""
    if art not in ARTEN or not isinstance(p, dict) or not isinstance(p.get("inhalt"), str):
        return None
    inhalt = p["inhalt"]
    try:
        d = json.loads(inhalt)
    except Exception:  # noqa: BLE001
        return None
    if (not isinstance(d, dict) or d.get("art") != art or d.get("kanon") != kanon.MARKE or kanon.jcs(d) != inhalt
            or not isinstance(d.get("v"), int)):
        return None
    erlaubt = {e["key"] for e in arbeitsschluessel(ARTEN[art], liste)}
    if erlaubt and gueltige_signierer(inhalt, p.get("sigs"), erlaubt):
        return d
    if pruefen(p, wurzel_liste=wurzel_liste) is not None:          # Wurzel darf immer auch selbst
        return d
    return None


def _dok_pfad(art: str) -> Path:
    from ..config import get_settings
    return get_settings().data_dir / f"fed-dok-{art}.json"


def dokument_paket(art: str) -> dict | None:
    """Das gespeicherte eigene Dokument dieser Art {inhalt, sigs} — nur wenn es JETZT gilt. Gemerkt, solange Dokument UND
    Serverliste unveraendert sind (auch wenn ein anderer Prozess sie neu geschrieben hat), hoechstens 60 s (ein
    abgelaufener Arbeitsschluessel wirkt also spaetestens nach einer Minute, ein entzogener sofort mit der neuen Liste)."""
    st = _stempel(_dok_pfad(art), _pfad())
    c = _DOK_CACHE.get(art)
    if c and time.time() - c[0] < _TTL and c[2] == st:
        return c[1]
    p = None
    try:
        roh = json.loads(_dok_pfad(art).read_text())
        p = roh if dok_pruefen(roh, art) is not None else None
    except (OSError, ValueError):
        pass
    _DOK_CACHE[art] = (time.time(), p, st)
    return p


def dokument(art: str) -> dict | None:
    """Inhalt des geltenden eigenen Dokuments (oder None)."""
    p = dokument_paket(art)
    return json.loads(p["inhalt"]) if p else None


def dokument_uebernehmen(p: dict) -> bool:
    """Eigenes Dokument annehmen: gueltig und hoehere Version als das gespeicherte, solange dieses noch gilt. Neu
    schreiben und tauschen."""
    try:
        art = json.loads(p.get("inhalt")).get("art") if isinstance(p, dict) else None
    except Exception:  # noqa: BLE001
        return False
    if art not in ARTEN:
        return False
    d = dok_pruefen(p, art)
    if d is None:
        return False
    alt = dokument(art)
    if alt is not None and d["v"] <= alt["v"]:
        return False
    ziel = _dok_pfad(art)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps({"inhalt": p["inhalt"], "sigs": p.get("sigs") or [],
                               **({"sig": p["sig"]} if isinstance(p.get("sig"), str) else {})}))
    os.replace(tmp, ziel)
    cache_leeren()                       # neuer Stand sofort in /fed/v1/info, Admin, Wertung
    log.info("Federation: %s v%s uebernommen", art, d["v"])
    return True


def einspielen(p: dict) -> str | None:
    """Serverliste ODER eigenes Dokument annehmen (fed.py serverliste-einspielen) -> Art ("serverliste", "pakete",
    "fassungen") oder None, wenn nicht angenommen."""
    try:
        art = json.loads(p.get("inhalt")).get("art")
    except Exception:  # noqa: BLE001
        return None
    if art in ARTEN:
        return art if dokument_uebernehmen(p) else None
    return "serverliste" if uebernehmen(p) else None


def signiert_von(p: dict | None, art: str) -> str | None:
    """Anzeige: "arbeit" (Arbeitsschluessel), "wurzel" (2-von-3 bzw. Uebergang) oder None."""
    if not p:
        return None
    erlaubt = {e["key"] for e in arbeitsschluessel(ARTEN.get(art, art))}
    if erlaubt and gueltige_signierer(p["inhalt"], p.get("sigs"), erlaubt):
        return "arbeit"
    return "wurzel"


def pakete() -> dict | None:
    """Freigegebene Knoten-Pakete (27.11.2026), oeffentlich unter /fed/v1/pakete: die vom Arbeitsschluessel signierte
    Paketliste {inhalt, sigs} (seit 02.12.2026 eigenes Dokument, art pakete)."""
    return dokument_paket("pakete")


def fassungen_roh() -> list:
    """Fassungen der gemeinsamen Auswertung (netzprofil.fassungen): aus dem eigenen Dokument (art fassungen)."""
    d = dokument("fassungen")
    return list(d.get("auswertung") or []) if d is not None else []


def eintrag_von(instanz: str | None) -> dict | None:
    """Der ganze Server-Eintrag einer gelisteten Instanz (mit `manifest`, `rechtsraum`, `hosting_land`, `eu`, falls da)."""
    d = aktuell()
    if not d or not instanz:
        return None
    for s in d.get("server") or []:
        if s.get("id") == instanz.lower():
            return s
    return None


def schluessel_von(instanz: str) -> str | None:
    """Gepinnter Schluessel einer gelisteten Instanz (None = nicht gelistet)."""
    d = aktuell()
    if not d:
        return None
    for s in d.get("server") or []:
        if s.get("id") == instanz.lower():
            return s.get("key")
    return None


def betreiber_von(instanz: str | None) -> str | None:
    """Betreiber einer gelisteten Instanz laut signierter Liste ("" = gelistet ohne Angabe, None = nicht gelistet)."""
    d = aktuell()
    if not d or not instanz:
        return None
    for s in d.get("server") or []:
        if s.get("id") == instanz.lower():
            return " ".join(str(s.get("betreiber") or "").split()).casefold()
    return None


def gleicher_betreiber_moeglich(a: str | None, b: str | None) -> bool:
    """Stufe 5 / „eigener Betreiber" zwischen a und b zulaessig? (Review B14 / audit-stufe5-relay L11, 01.12.2026)

    Bisher reine Selbstauskunft beider Admins — ein Hot Swap zu einem FREMDEN Betreiber war technisch moeglich (volles .env
    samt Geheimnissen beim Fremden, ohne AVV). Jetzt: stehen BEIDE in der signierten Serverliste, muss der Betreiber dort
    gleich sein (Leerraum/Gross-Klein egal; fehlende Angabe zaehlt als eigener Wert ""). Ist einer nicht gelistet (oder
    gibt es keine Liste), bleibt es bei der Selbstauskunft — die Liste kann nur sagen, was sie kennt."""
    x, y = betreiber_von(a), betreiber_von(b)
    return x is None or y is None or x == y


def betreiber_pruefen(db) -> int:
    """`eigener_betreiber` bei Partnern abschalten, deren Betreiber laut Liste nicht unserer ist (Review B14). Laeuft mit
    `anwenden` in jedem Takt: aendert sich die Liste spaeter, gilt das sofort fuer Stufe 5, Zwilling, AVV-Ausnahme."""
    from . import konfig
    from .modelle import FedPartner, partner_log
    ich = konfig.instanz()
    n = 0
    for p in db.query(FedPartner).filter(FedPartner.eigener_betreiber.is_(True)):
        if not gleicher_betreiber_moeglich(ich, p.instanz):
            p.eigener_betreiber = False
            partner_log(db, p.instanz, None, {"eigener_betreiber": (True, False)})
            log.warning("Federation: %s hat laut Serverliste einen anderen Betreiber — eigener Betreiber/Stufe 5 aus", p.instanz)
            n += 1
    return n


def anwenden(db) -> int:
    """Sperren der Liste auf die Partner-Eintraege durchziehen: gesperrt -> aktiv=False + gesperrt_liste_at, und seit
    01.12.2026 (Review B13) werden seine Daten hier geloescht wie beim Blockieren (blockade.blockiert). Dazu der
    Betreiber-Abgleich fuer Stufe 5 (betreiber_pruefen, Review B14)."""
    from datetime import datetime, timezone
    from .modelle import FedPartner
    d = aktuell()
    if not d:
        return 0
    n = betreiber_pruefen(db)
    # Entsperrt (neuer Eintrag mit neuem Schluessel): Kennzeichen weg, der Partner bleibt aber AUS — der Admin
    # nimmt ihn bewusst wieder auf (dabei kommt der neue Schluessel von /fed/v1/info bzw. aus der Liste).
    # Massgeblich ist der Schluessel IM EINTRAG: solange der noch der gesperrte ist, bleibt die Sperre (sonst Flip-Flop
    # entsperren/sperren in jedem Takt, Lauf 4: 408 Mal an einem Tag). Neuer Schluessel kommt per `fed.py partner-schluessel`.
    for p in db.query(FedPartner).filter(FedPartner.gesperrt_liste_at.isnot(None)):
        neu = schluessel_von(p.instanz)
        if neu and not gesperrt(p.instanz, p.schluessel):
            p.gesperrt_liste_at = None
            log.warning("Federation: %s mit neuem Schluessel wieder gelistet — Partner bleibt aus, bis der Admin ihn aufnimmt", p.instanz)
            n += 1
    from . import blockade
    for p in db.query(FedPartner).filter(FedPartner.gesperrt_liste_at.is_(None)):
        if gesperrt(p.instanz, p.schluessel):
            p.aktiv, p.gesperrt_liste_at = False, datetime.now(timezone.utc)
            log.warning("Federation: %s steht auf der Sperrliste (Serverliste v%s) — deaktiviert", p.instanz, d.get("v"))
            # 01.12.2026 (Review B13 / audit-immer L6): wie „blockieren" — seine Daten hier LOESCHEN (blockade.py), nicht
            # nur ausblenden; dazu einmal `loeschung_alles` an ihn (holt er ab, falls er noch Loeschmarken lesen darf).
            blockade.blockiert(db, p)
            n += 1
    # Altbestand (vor dem 01.12.2026 nur ausgeblendet): Gesperrte, von denen noch etwas hier liegt, einmal abraeumen
    for p in db.query(FedPartner).filter(FedPartner.gesperrt_liste_at.isnot(None), FedPartner.aktiv.is_(False)):
        if gesperrt(p.instanz, p.schluessel) and blockade.hat_reste(db, p):
            blockade.fremdes_loeschen(db, p)
            n += 1
    if n:
        db.commit()
    return n


def holen(db) -> int:
    """Bei jedem aktiven direkten Partner nach einer neueren Liste fragen (oeffentlich, die Signatur entscheidet)."""
    import httpx
    from .modelle import FedPartner
    if not konfiguriert():
        return 0
    n = 0
    for p in db.query(FedPartner).filter(FedPartner.aktiv.is_(True), FedPartner.nur_relay.isnot(True)):
        if getattr(p, "nur_relay", False):
            continue
        basis = (p.abruf_url or p.basis_url).rstrip("/") if getattr(p, "abruf_url", None) else p.basis_url.rstrip("/")
        try:
            r = httpx.get(f"{basis}/fed/v1/serverliste", timeout=10)
            if r.status_code == 200 and uebernehmen(r.json()):
                n += 1
        except Exception:  # noqa: BLE001
            continue
        # Eigene Dokumente der Arbeitsschluessel (02.12.2026): Paketliste und Fassungen.
        for art, pfad in (("pakete", "pakete"), ("fassungen", "fassungen")):
            try:
                r = httpx.get(f"{basis}/fed/v1/{pfad}", timeout=10)
                if r.status_code != 200:
                    continue
                j = r.json()
                dok = j.get(art) if isinstance(j, dict) and isinstance(j.get(art), dict) else j
                if isinstance(dok, dict) and dokument_uebernehmen(dok):
                    n += 1
            except Exception:  # noqa: BLE001
                continue
    return n
