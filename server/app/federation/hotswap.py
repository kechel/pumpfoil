"""Stufe 5 als Hot Swap: Ersatzserver mit laufender Kopie des ganzen Originals (01.12.2026).

Jan, 01.12.2026: „Bei Stufe 5 muss aber alles gespiegelt werden, inklusive der Accounts. Das soll ja ein Hot Swap
sein." — Entscheidungen: Protokoll steuert, Postgres repliziert; Transport WAL ueber HTTPS (die Hosts haben keine direkte
Verbindung); nach der Uebernahme gilt das Aussehen des Originals.

Rollen je Verbindung (`fed_partner.rolle5`, aus UNSERER Sicht): `original` (der Partner ist unser Ersatz) oder `ersatz`
(wir sind der Ersatz des Partners). Die Rolle des Partners fuer uns (`rolle5_gegen`) kommt signiert aus /fed/v1/netz.
Wirksam nur mit eigener_betreiber UND passenden Rollen (original <-> ersatz) — passt es nicht, passiert nichts. Stehen
beide Knoten in der signierten Serverliste, muss dort auch der Betreiber gleich sein (01.12.2026, Review B14).

Original:  Postgres archiviert WAL in einen Spool (hotswap-helfer.sh, nur solange ein Ersatz wirksam ist), erstellt auf
           Anforderung eine Grundkopie (pg_basebackup) und gibt Grundkopie, WAL, Dateien (data/, media/) und das
           Identitaetspaket (.env + Schluessel, versiegelt an den Ersatz) ueber signierte Endpunkte heraus.
Ersatz:    holt das jede Minute (sync.py) in sein Ersatz-Verzeichnis, spielt die Grundkopie in einen zweiten, ruhenden
           Postgres (Cluster 17/ersatz, Port 5433) und laesst ihn als Standby die WAL einspielen. Die eigene Datenbank,
           das eigene Aussehen und die eigenen Partner des Ersatzes bleiben unberuehrt; keine App nutzt die Kopie.
Uebernahme: Standby befoerdern, Knoten auf DB, Dateien, .env und Schluessel des Originals umstellen, neu starten
           (hotswap-helfer.sh ersatz-befoerdern). Danach ist der Ersatz das Original — dann DNS umstellen.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import time
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from .modelle import FedPartner

log = logging.getLogger(__name__)

ROLLEN = ("original", "ersatz")
SPOOL = Path("/var/lib/postgresql/hotswap")
# Ort des Hilfsskripts aus dem Ort des Codes (07.12.2026): Knoten /srv/pumpfoil/…, pumpfoil.org /home/jan/garmin-connect-iq/…
HELFER = os.environ.get("FED_HOTSWAP_HELFER") or str(Path(__file__).resolve().parents[3] / "deploy/federation/hotswap-helfer.sh")
STUECK = 8 * 1024 * 1024                     # Grundkopie in Stuecken (fortsetzbar)
SEITE = 5000                                 # Dateiliste je Abruf
VOLL_ALLE_S = 6 * 3600                       # Abgleich mit Loeschungen (volle Liste)
IDENTITAET_ALLE_S = 6 * 3600
_WAL = re.compile(r"^(?:[0-9A-F]{24}|[0-9A-F]{8}\.history|[0-9A-F]{24}\.[0-9A-F]{8}\.backup)$")


# ------------------------------------------------------------------ Rollen
def rolle(v) -> str | None:
    v = str(v or "").strip().lower()
    return v if v in ROLLEN else None


def wirksam(p) -> str | None:
    """Unsere wirksame Rolle gegenueber p (`original`/`ersatz`) oder None."""
    if p is None or not getattr(p, "eigener_betreiber", False) or not getattr(p, "aktiv", True):
        return None
    # Review B14 (01.12.2026, audit-stufe5-relay L11): stehen beide in der signierten Serverliste, muss der Betreiber dort
    # gleich sein — sonst keine Stufe 5, auch wenn beide Admins „eigener Betreiber" angehakt haben (serverliste.py).
    from . import konfig, serverliste
    if not serverliste.gleicher_betreiber_moeglich(konfig.instanz(), getattr(p, "instanz", None)):
        return None
    eigen, gegen = rolle(getattr(p, "rolle5", None)), rolle(getattr(p, "rolle5_gegen", None))
    return eigen if eigen and gegen and eigen != gegen else None


def zustand(p) -> str:
    if wirksam(p):
        return "wirksam"
    eigen, gegen = rolle(getattr(p, "rolle5", None)), rolle(getattr(p, "rolle5_gegen", None))
    return "passt_nicht" if eigen and gegen and eigen == gegen else "wartet"


def helfer(*args: str, timeout: float = 900) -> str:
    r = subprocess.run(["sudo", "-n", HELFER, *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"hotswap-helfer {args[0]}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout.strip()


def ersatz_dir() -> Path:
    e = os.environ.get("FED_ERSATZ_DIR")
    if e:
        return Path(e)
    return Path("/srv/pfdaten/ersatz") if Path("/srv/pfdaten").is_dir() else Path("/srv/pumpfoil/ersatz")


def _json_lesen(f: Path) -> dict:
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return {}


def _json_schreiben(f: Path, d: dict) -> None:
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1))
    tmp.replace(f)


# ------------------------------------------------------------------ Original
# Review A11, 01.12.2026:
#  (a) Quittungen je Ersatz getrennt (eigene Datei je Ersatz, nur vom Web-Endpunkt geschrieben) — WAL und Grundkopie
#      gehen erst weg, wenn ALLE wirksamen Ersatz-Server quittiert haben. Vorher loeschte die Quittung EINES Ersatzes
#      fuer alle, der andere verpasste Segmente.
#  (b) Kennung je Ersatz: neu, sobald ein Ersatz (wieder) wirksam wird oder der Spool neu beginnt. Der Ersatz sieht sie
#      in /hotswap/stand; aendert sie sich, holt er eine neue Grundkopie (sonst Luecke nach Rolle weg -> wieder da).
#  (c) Spool-Obergrenze (FED_HOTSWAP_SPOOL_MAX_MB, sonst min(20 GB, 20 % der Platte)): darueber pausiert die Rolle
#      (Archivierung aus, Spool leer, Warnung fuer den Admin) — das Original darf nie stehen bleiben. Zusaetzlich prueft
#      archive_command selbst (hotswap-helfer.sh), falls dieser Takt nicht laeuft: voll -> Segmente nicht mehr kopieren.
# Die Hauptstand-Datei schreibt NUR dieser Takt (Abgleich-Prozess); der Web-Prozess legt Quittungen, Anforderung und
# „fortsetzen" in eigene Dateien — vorher konnten sich beide Prozesse gegenseitig ueberschreiben.
SPOOL_FASSUNG = 2                            # archive_command mit Obergrenze (original-vorbereiten laeuft dann erneut)
GRENZE_STANDARD = 20 * 1024 ** 3


def _original_stand_datei() -> Path:
    return Path(get_settings().data_dir) / ".hotswap-original.json"


def _nebendatei(name: str) -> Path:
    return Path(get_settings().data_dir) / f".hotswap-{name}"


def _quittung_datei(instanz: str) -> Path:
    inst = (instanz or "").lower()
    if not re.fullmatch(r"[a-z0-9.-]{1,253}", inst):
        raise ValueError("Instanzname")
    return _nebendatei(f"quittung-{inst}.json")


def spool_grenze() -> int:
    """Obergrenze des WAL-Spools in Bytes (wie hotswap-helfer.sh original-vorbereiten)."""
    e = (os.environ.get("FED_HOTSWAP_SPOOL_MAX_MB") or "").strip()
    if e.isdigit() and int(e) > 0:
        return int(e) * 1024 * 1024
    import shutil
    try:
        gesamt = shutil.disk_usage(SPOOL if SPOOL.exists() else SPOOL.parent).total
    except OSError:
        return GRENZE_STANDARD
    return min(GRENZE_STANDARD, gesamt // 5) if gesamt else GRENZE_STANDARD


def spool_groesse() -> int:
    w = SPOOL / "wal"
    if not w.is_dir():
        return 0
    n = 0
    for x in w.iterdir():
        try:
            n += x.stat().st_size
        except OSError:
            pass
    return n


def _basis_sha() -> str | None:
    b, sha = SPOOL / "basis" / "base.tar.gz", SPOOL / "basis" / "base.tar.gz.sha256"
    try:
        return sha.read_text().strip() if b.is_file() else None
    except OSError:
        return None


def ersatz_partner(db: Session) -> list[FedPartner]:
    return [p for p in db.query(FedPartner).filter(FedPartner.eigener_betreiber.is_(True)) if wirksam(p) == "original"]


def _pausieren(st: dict, grund: str) -> None:
    helfer("original-aktiv", "aus")
    st["pausiert"] = {"at": time.time(), "grund": grund}
    st["ersatz"] = {}                         # beim Fortsetzen neue Kennungen -> jeder Ersatz holt eine neue Grundkopie
    st.pop("wal_weg_bis", None)
    log.warning("Hot Swap PAUSIERT: %s — Original laeuft normal weiter, kein WAL-Spool mehr; Admin: pruefen und "
                "„Fortsetzen“ (Ersatz holt danach eine neue Grundkopie)", grund)


def original_lauf(db: Session) -> dict:
    """Je Takt beim Original: Archivierung an/aus, Kennung je Ersatz, Obergrenze, Quittungen, Grundkopie."""
    import secrets
    ps = ersatz_partner(db)
    f = _original_stand_datei()
    st = _json_lesen(f)
    if not ps:
        if (SPOOL / "aktiv").exists():
            helfer("original-aktiv", "aus")
            log.info("Hot Swap: kein Ersatz mehr wirksam — Archivierung aus, Spool geleert")
        if st:
            f.unlink(missing_ok=True)
        for q in _nebendatei("x").parent.glob(".hotswap-quittung-*.json"):
            q.unlink(missing_ok=True)
        return {}
    namen = sorted(p.instanz for p in ps)
    erg: dict = {"ersatz": namen}
    ers: dict = st.setdefault("ersatz", {})
    for n in list(ers):
        if n not in namen:                    # (b) Rolle weg: beim Wiederkommen neue Kennung -> neue Grundkopie
            ers.pop(n)
            _quittung_datei(n).unlink(missing_ok=True)
    fort = _nebendatei("fortsetzen")
    if fort.exists():
        fort.unlink(missing_ok=True)
        if st.pop("pausiert", None):
            log.warning("Hot Swap: vom Admin fortgesetzt")
    if st.get("pausiert"):
        if (SPOOL / "aktiv").exists():
            helfer("original-aktiv", "aus")
        st["ersatz"] = {}
        _json_schreiben(f, st)
        erg["pausiert"] = st["pausiert"]
        return erg
    if st.get("vorbereitet") != SPOOL_FASSUNG:            # alte Staende (True) bekommen die Obergrenze nachgezogen
        helfer("original-vorbereiten", timeout=180)
        st["vorbereitet"] = SPOOL_FASSUNG
    if not (SPOOL / "aktiv").exists():
        helfer("original-aktiv", "an")
        ers.clear()                           # (b) Spool beginnt neu -> jeder Ersatz braucht eine neue Grundkopie
        st.pop("wal_weg_bis", None)
    neu = [n for n in namen if not ers.get(n, {}).get("kennung")]
    for n in neu:
        ers[n] = {"kennung": secrets.token_hex(8), "seit": time.time()}
    if neu and (SPOOL / "basis" / "base.tar.gz").exists():
        # Eine bereitliegende Grundkopie kann aelter sein als WAL, das schon fuer die anderen geloescht wurde — fuer einen
        # neuen bzw. zurueckgekehrten Ersatz waere das eine Luecke. Weg damit; auf Anforderung entsteht eine frische.
        helfer("basis-weg")
    # (c) Obergrenze: lieber pausieren als pg_wal volllaufen lassen
    groesse, grenze = spool_groesse(), spool_grenze()
    if groesse > grenze or (SPOOL / "voll").exists():
        _pausieren(st, f"WAL-Spool {groesse // 2 ** 20} MB ueber der Grenze {grenze // 2 ** 20} MB"
                   if groesse > grenze else "archive_command meldete den Spool voll")
        _json_schreiben(f, st)
        erg["pausiert"] = st["pausiert"]
        return erg
    # (a) Quittungen: nur, was ALLE wirksamen Ersatz-Server mit ihrer aktuellen Kennung bestaetigt haben
    qs = {}
    for n in namen:
        q = _json_lesen(_quittung_datei(n))
        qs[n] = q if q.get("kennung") == ers[n]["kennung"] else {}
    wal = [qs[n].get("wal_bis") for n in namen]
    if all(wal) and min(wal) != st.get("wal_weg_bis"):
        helfer("wal-weg", min(wal))
        st["wal_weg_bis"] = min(wal)
    sha = _basis_sha()
    if sha and all(qs[n].get("basis_sha") == sha for n in namen):
        helfer("basis-weg")
        erg["basis"] = "geloescht (alle quittiert)"
    anf = _nebendatei("basis-angefordert")
    if (anf.exists() or st.get("basis_angefordert")) and not (SPOOL / "basis" / "base.tar.gz").exists():
        log.info("Hot Swap: Grundkopie fuer %s erstellen", namen)
        helfer("basis-erstellen", timeout=6 * 3600)
        anf.unlink(missing_ok=True)
        st["basis_angefordert"] = False
        erg["basis"] = "erstellt"
    erg["quittiert"] = {n: {"wal_bis": qs[n].get("wal_bis"), "basis": bool(sha and qs[n].get("basis_sha") == sha)}
                        for n in namen}
    _json_schreiben(f, st)
    return erg


def stand_original(instanz: str | None = None) -> dict:
    b = SPOOL / "basis" / "base.tar.gz"
    sha = SPOOL / "basis" / "base.tar.gz.sha256"
    basis = {"groesse": b.stat().st_size, "sha256": sha.read_text().strip()} if b.is_file() and sha.is_file() else None
    wal = sorted(x.name for x in (SPOOL / "wal").glob("*") if _WAL.match(x.name)) if (SPOOL / "wal").is_dir() else []
    st = _json_lesen(_original_stand_datei())
    d = {"basis": basis, "wal": wal, "aktiv": (SPOOL / "aktiv").exists(), "zeit": time.time(),
         "pausiert": st.get("pausiert"), "spool_mb": spool_groesse() // 2 ** 20, "grenze_mb": spool_grenze() // 2 ** 20}
    if instanz is not None:                   # (b) Kennung dieses Ersatzes (fehlt bis zum naechsten Takt)
        d["kennung"] = (st.get("ersatz") or {}).get(instanz.lower(), {}).get("kennung")
    return d


def basis_anfordern() -> None:
    _nebendatei("basis-angefordert").write_text(str(time.time()))


def fortsetzen() -> None:
    """Admin: pausierte Rolle wieder aufnehmen (wirkt im naechsten Takt)."""
    _nebendatei("fortsetzen").write_text(str(time.time()))


def basis_stueck(ab: int, n: int) -> bytes:
    with open(SPOOL / "basis" / "base.tar.gz", "rb") as fh:
        fh.seek(max(0, ab))
        return fh.read(max(0, min(n, STUECK)))


def wal_pfad(name: str) -> Path | None:
    if not _WAL.match(name or ""):
        return None
    p = SPOOL / "wal" / name
    return p if p.is_file() else None


def quittung(d: dict, instanz: str = "") -> dict:
    """Vom Web-Endpunkt: je Ersatz in eigener Datei vermerken; geloescht wird im naechsten Takt (original_lauf, darf
    sudo), sobald alle wirksamen Ersatz-Server quittiert haben (Review A11 a). Quittungen zu einer veralteten Kennung
    (vor einer Rollen-Unterbrechung) zaehlen nicht."""
    kennung = (_json_lesen(_original_stand_datei()).get("ersatz") or {}).get((instanz or "").lower(), {}).get("kennung")
    if d.get("kennung") and d.get("kennung") != kennung:
        return {"veraltet": True, "kennung": kennung}
    qf = _quittung_datei(instanz)
    q = _json_lesen(qf)
    if q.get("kennung") != kennung:
        q = {}
    q["kennung"] = kennung
    erg = {}
    bis = str(d.get("wal_bis") or "")
    if re.fullmatch(r"[0-9A-F]{24}", bis):
        q["wal_bis"] = max(bis, q.get("wal_bis") or "")
        erg["wal_bis"] = bis
    if d.get("basis_fertig"):
        bs = str(d.get("basis_sha") or "") or _basis_sha()      # aeltere Ersatz-Fassung: die gerade bereitliegende
        if bs and re.fullmatch(r"[0-9a-f]{64}", bs):
            q["basis_sha"] = bs
            erg["basis"] = "quittiert"
    _json_schreiben(qf, q)
    return erg


def _wurzeln() -> dict[str, Path]:
    s = get_settings()
    return {"data": Path(s.data_dir), "media": Path(s.media_dir)}


def _sicher(pfad: str) -> tuple[str, Path] | None:
    """`data/…` oder `media/…` -> (Wurzelname, absoluter Pfad), nur innerhalb der Wurzel, ohne Tricks."""
    import posixpath
    if not pfad or "\\" in pfad or "\0" in pfad or posixpath.normpath(pfad) != pfad or pfad.startswith("/"):
        return None
    teil = pfad.split("/", 1)
    if len(teil) != 2 or teil[0] not in ("data", "media") or not teil[1]:
        return None
    w = _wurzeln()[teil[0]].resolve()
    p = (w / teil[1]).resolve()
    if w not in p.parents:
        return None
    return teil[0], p


def dateien(seit: float, nach: str, n: int = SEITE) -> dict:
    """Dateien unter data/ und media/, nach Pfad sortiert, geaendert nach `seit` (mtime), ab Pfad > `nach`."""
    aus: list[list] = []
    weiter = None
    for name, w in sorted(_wurzeln().items()):
        if not w.is_dir():
            continue
        for wurzel, ordner, namen in os.walk(w):
            ordner.sort()
            for d in sorted(namen):
                if d.endswith(".tmp"):
                    continue
                voll = Path(wurzel) / d
                rel = f"{name}/{voll.relative_to(w).as_posix()}"
                if rel <= nach:
                    continue
                try:
                    st = voll.stat()
                except OSError:
                    continue
                if st.st_mtime <= seit:
                    continue
                if len(aus) >= n:
                    weiter = aus[-1][0]
                    return {"dateien": aus, "weiter": weiter}
                aus.append([rel, st.st_size, st.st_mtime])
    return {"dateien": aus, "weiter": None}


def alle_pfade(nach: str, n: int = SEITE * 4) -> dict:
    """Volle Liste (nur Pfade) fuer den Abgleich der Loeschungen."""
    r = dateien(-1.0, nach, n)
    return {"pfade": [x[0] for x in r["dateien"]], "weiter": r["weiter"]}


def identitaet(empf_pub: str) -> dict:
    """Versiegelt an den Ersatz: .env, Signier-Schluessel (+ x25519) des Originals — fuer die Uebernahme."""
    from . import konfig, versiegeln
    envf = Path(__file__).resolve().parents[2] / ".env"          # server/.env
    env = envf.read_text() if os.access(envf, os.R_OK) else helfer("env-lesen", timeout=30) + "\n"
    sp = Path(str(konfig.schluessel_pfad()))
    x = Path(str(sp) + ".x25519")
    # 07.12.2026 (pumpfoil.org als Original): Basispfad des Originals und die Dateien, auf die die .env verweist
    # (*_FILE, z. B. VAPID_PRIVATE_KEY_FILE, OAUTH_APPLE_KEY_FILE) — der Ersatz liegt unter einem anderen Pfad, und ohne
    # diese Dateien fielen nach einer Uebernahme Web-Push und Apple-Anmeldung aus (hotswap-helfer.sh schreibt um).
    server = envf.parent
    dateien: dict[str, str] = {}
    for zeile in env.splitlines():
        m = re.match(r"^([A-Z0-9_]+_FILE)=(.+)$", zeile.strip())
        if not m:
            continue
        f = Path(m.group(2).strip().strip('"').strip("'"))
        f = f if f.is_absolute() else server / f
        try:
            if f.is_file() and f.stat().st_size <= 64 * 1024:
                dateien[m.group(1)] = f.read_bytes().hex()
        except OSError:
            pass
    inhalt = {"env": env, "schluessel": sp.read_text(),
              "x25519": x.read_bytes().hex() if x.is_file() else None, "instanz": konfig.instanz(),
              "basis": str(server.parent), "dateien": dateien}
    return versiegeln.versiegeln(empf_pub, json.dumps(inhalt).encode())


# ------------------------------------------------------------------ Ersatz
def original_partner(db: Session) -> FedPartner | None:
    for p in db.query(FedPartner).filter(FedPartner.eigener_betreiber.is_(True)):
        if wirksam(p) == "ersatz":
            return p
    return None


def _anfrage_json(p: FedPartner, methode: str, pfad: str, body: dict | None = None, timeout: float = 60) -> dict:
    from . import signatur
    r = signatur.anfrage(p, methode, pfad, json.dumps(body).encode() if body is not None else None, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"{pfad}: HTTP {r.status_code} {r.text[:200]}")
    return r.json()


def _herunterladen(p: FedPartner, pfad: str, ziel: Path, anhaengen: bool = False, timeout: float = 300) -> int:
    """Signierter GET, gestreamt in eine Datei (keine Groessengrenze im Speicher). Gibt die geschriebenen Bytes zurueck."""
    import httpx
    from . import signatur
    h = signatur.kopfzeilen("GET", pfad, b"", mit_nonce=True, an=p.instanz)
    n = 0
    with httpx.stream("GET", (p.abruf_url or p.basis_url).rstrip("/") + pfad, headers=h, timeout=timeout) as r:
        if r.status_code != 200:
            raise RuntimeError(f"{pfad}: HTTP {r.status_code}")
        with open(ziel, "ab" if anhaengen else "wb") as fh:
            for stueck in r.iter_bytes(1024 * 1024):
                fh.write(stueck)
                n += len(stueck)
    return n


ERREICHBAR_S = 600            # Review A11 e: so lange nach der letzten signierten Antwort gilt das Original als laufend


def _neu_aufsetzen(st: dict, grund: str) -> None:
    """Review A11 b (01.12.2026): die eingespielte Kopie passt nicht mehr zum Spool des Originals (Rolle unterbrochen,
    Spool neu begonnen oder pausiert) -> neue Grundkopie anfordern statt mit einer WAL-Luecke stehen zu bleiben."""
    if st.get("basis_eingespielt") or st.get("wal_bis"):
        log.warning("Hot Swap (Ersatz): %s — neue Grundkopie noetig", grund)
    for k in ("basis_eingespielt", "basis_sha", "wal_bis", "wal_extra", "basis_angefordert_at", "original_kennung"):
        st.pop(k, None)
    st["neu_grund"] = grund


def ersatz_lauf(db: Session, budget_s: float = 45) -> dict:
    """Je Takt beim Ersatz: Grundkopie, WAL und Dateien vom Original holen, Standby einspielen lassen."""
    p = original_partner(db)
    if p is None:
        if NURLESEN_UNIT.exists():                 # Rolle beendet: lesende Kopie nicht weiterlaufen lassen
            helfer("nurlesen-aus", timeout=60)
        stf = ersatz_dir() / "stand.json"
        st = _json_lesen(stf) if stf.is_file() else {}
        if st.get("basis_eingespielt") or st.get("wal_bis"):
            _neu_aufsetzen(st, "Rolle nicht mehr wirksam")      # das Original leert dann seinen Spool
            _json_schreiben(stf, st)
        return {}
    ende = time.time() + budget_s
    E = ersatz_dir()
    auftrag = E / "uebernahme.json"
    if auftrag.is_file():
        a = _json_lesen(auftrag)
        auftrag.unlink(missing_ok=True)
        if a.get("instanz") == p.instanz and time.time() - float(a.get("at") or 0) < 600:
            log.warning("Hot Swap: UEBERNAHME von %s (vom Admin angefordert)", p.instanz)
            helfer("ersatz-befoerdern", timeout=60)
            return {"uebernahme": "gestartet"}
    stf = E / "stand.json"
    st = _json_lesen(stf) if stf.is_file() else {}
    if st.get("original") and st["original"] != p.instanz:
        raise RuntimeError(f"Ersatz-Verzeichnis gehoert zu {st['original']}, nicht zu {p.instanz}")
    if not st.get("eingerichtet"):
        helfer("ersatz-einrichten", timeout=300)
        st = {"eingerichtet": True, "original": p.instanz}
        _json_schreiben(stf, st)
    erg: dict = {"original": p.instanz}
    try:
        if time.time() - st.get("identitaet_at", 0) > IDENTITAET_ALLE_S:
            _identitaet_holen(p, E)
            st["identitaet_at"] = time.time()
        stand = _stand_holen(p, st)
        if stand.get("pausiert"):
            erg["original_pausiert"] = stand["pausiert"]
        kennung = stand.get("kennung")
        if kennung and st.get("original_kennung") and kennung != st["original_kennung"]:
            _neu_aufsetzen(st, "Spool des Originals neu begonnen (Rolle unterbrochen oder pausiert)")
        if kennung:
            st["original_kennung"] = kennung
        if not kennung and "kennung" in stand:
            erg["wartet"] = "Original vergibt die Kennung im naechsten Takt"   # nichts holen, nichts quittieren
        else:
            _wal_holen(p, E, st, stand, erg, ende)
            if not st.get("basis_eingespielt"):
                _basis_holen(p, E, st, stand, erg, ende)
            elif stand.get("basis"):
                # Wir sind eingespielt und brauchen die bereitliegende Grundkopie nicht (mehr) — quittieren, damit das
                # Original sie wegraeumen kann, sobald alle Ersatz-Server quittiert haben (Review A11 a)
                _anfrage_json(p, "POST", "/fed/v1/hotswap/quittung",
                              {"basis_fertig": True, "basis_sha": stand["basis"].get("sha256"), "kennung": kennung})
        if st.get("basis_eingespielt") and time.time() < ende:
            _dateien_holen(p, E, st, erg, ende)
        st["pg"] = json.loads(helfer("ersatz-status", timeout=30) or "{}")
        _nurlesen(st, erg)
        st["zuletzt"] = time.time()
        st.pop("fehler", None)
    except Exception as exc:  # noqa: BLE001 — Stand trotzdem sichern, beim naechsten Takt weiter
        st["fehler"] = str(exc)[:300]
        log.warning("Hot Swap (Ersatz von %s): %s", p.instanz, exc)
    _json_schreiben(stf, st)
    erg.update({k: st.get(k) for k in ("basis_eingespielt", "wal_bis", "fehler")})
    return erg


# ------------------------------------------------------------------ lesende Kopie (01.12.2026)
NURLESEN_UNIT = Path("/etc/systemd/system/foil-nurlesen.service")
NURLESEN_URL = "http://127.0.0.1:8091"
NURLESEN_PFAD = "/ersatz-lesen"


def _nurlesen(st: dict, erg: dict) -> None:
    """Lesende Kopie einrichten bzw. auffrischen (neue Identitaet = neue .env), sobald der Standby laeuft."""
    pg = st.get("pg") or {}
    if not (st.get("basis_eingespielt") and pg.get("laeuft") and (ersatz_dir() / "identitaet" / "original.env").is_file()):
        return
    if st.get("nurlesen_at", 0) >= st.get("identitaet_at", 0) and NURLESEN_UNIT.exists() \
            and time.time() - st["nurlesen_at"] < IDENTITAET_ALLE_S:
        return
    erg["nurlesen"] = helfer("nurlesen-an", timeout=120).splitlines()[0:1]
    st["nurlesen_at"] = time.time()


def lesende_kopien(db: Session) -> list[str]:
    """Am Original: Adressen der lesenden Kopien unserer wirksamen Ersatz-Server (fuer /api/ersatz-lesen + CSP)."""
    return [p.basis_url.rstrip("/") + NURLESEN_PFAD for p in ersatz_partner(db) if (p.basis_url or "").startswith("https://")]


def _identitaet_holen(p: FedPartner, E: Path) -> None:
    from . import versiegeln
    d = _anfrage_json(p, "POST", "/fed/v1/hotswap/identitaet", {"pub": versiegeln.oeffentlich_b64()})
    roh = versiegeln.oeffnen(d)
    if roh is None:
        raise RuntimeError("Identitaetspaket laesst sich nicht oeffnen")
    i = json.loads(roh)
    ordner = E / "identitaet"
    ordner.mkdir(mode=0o700, exist_ok=True)
    for name, inhalt in (("original.env", i["env"].encode()), ("fed-schluessel.pem", i["schluessel"].encode()),
                         ("fed-schluessel.pem.x25519", bytes.fromhex(i["x25519"]) if i.get("x25519") else None)):
        if inhalt is None:
            continue
        f = ordner / name
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(inhalt)
        os.chmod(tmp, 0o600)
        tmp.replace(f)
    # Basispfad + Dateien des Originals (s. identitaet; aeltere Originale schicken sie nicht)
    zusatz: list[tuple[Path, bytes]] = []
    if i.get("basis"):
        zusatz.append((ordner / "basis", str(i["basis"]).encode()))
    d_ordner = ordner / "dateien"
    for var, hexd in (i.get("dateien") or {}).items():
        if re.fullmatch(r"[A-Z0-9_]+_FILE", str(var)):
            d_ordner.mkdir(mode=0o700, exist_ok=True)
            zusatz.append((d_ordner / var, bytes.fromhex(hexd)))
    for f, inhalt in zusatz:
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_bytes(inhalt)
        os.chmod(tmp, 0o600)
        tmp.replace(f)


def _stand_holen(p: FedPartner, st: dict) -> dict:
    """/hotswap/stand; eine GUELTIG signierte Antwort vermerkt, dass das Original eben noch lief (Review A11 e)."""
    from . import signatur
    r = signatur.anfrage(p, "GET", "/fed/v1/hotswap/stand", None, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"/fed/v1/hotswap/stand: HTTP {r.status_code} {r.text[:200]}")
    if r.headers.get("Fed-Antwort-Signatur") and signatur.antwort_pruefen(p, r):
        st["original_signiert_at"] = time.time()
    return r.json()


def _wal_holen(p: FedPartner, E: Path, st: dict, stand: dict, erg: dict, ende: float) -> None:
    bis = st.get("wal_bis") or ""
    extra = set(st.get("wal_extra") or [])
    neu = 0
    for name in stand.get("wal") or []:
        if time.time() > ende:
            break
        segment = re.fullmatch(r"[0-9A-F]{24}", name) is not None
        if (segment and name <= bis) or (not segment and name in extra):
            continue
        ziel = E / "wal" / name
        tmp = ziel.with_name(name + ".tmp")
        _herunterladen(p, f"/fed/v1/hotswap/wal/{name}", tmp)
        os.chmod(tmp, 0o640)
        tmp.replace(ziel)
        neu += 1
        if segment:
            bis = name
        else:
            extra.add(name)
    st["wal_bis"], st["wal_extra"] = bis, sorted(extra)[-50:]
    erg["wal_neu"] = neu
    if neu and bis:
        _anfrage_json(p, "POST", "/fed/v1/hotswap/quittung", {"wal_bis": bis, "kennung": st.get("original_kennung")})


def _basis_holen(p: FedPartner, E: Path, st: dict, stand: dict, erg: dict, ende: float) -> None:
    b = stand.get("basis")
    if not b:
        if st.pop("basis_sha", None):          # angefangene Grundkopie verschwunden (vom Original verworfen): gleich neu
            st.pop("basis_angefordert_at", None)
            (E / "basis" / "base.tar.gz.part").unlink(missing_ok=True)
        if not st.get("basis_angefordert_at") or time.time() - st["basis_angefordert_at"] > 3600:
            _anfrage_json(p, "POST", "/fed/v1/hotswap/basis-anfordern", {})
            st["basis_angefordert_at"] = time.time()
        erg["basis"] = "angefordert"
        return
    teil = E / "basis" / "base.tar.gz.part"
    if st.get("basis_sha") != b["sha256"]:
        teil.unlink(missing_ok=True)
        st["basis_sha"] = b["sha256"]
    while time.time() < ende:
        hat = teil.stat().st_size if teil.exists() else 0
        if hat >= b["groesse"]:
            break
        _herunterladen(p, f"/fed/v1/hotswap/basis?ab={hat}&n={STUECK}", teil, anhaengen=True)
    hat = teil.stat().st_size if teil.exists() else 0
    erg["basis"] = f"{hat * 100 // max(1, b['groesse'])} %"
    if hat < b["groesse"]:
        return
    h = hashlib.sha256()
    with open(teil, "rb") as fh:
        for stueck in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(stueck)
    if h.hexdigest() != b["sha256"]:
        teil.unlink(missing_ok=True)
        raise RuntimeError("Grundkopie: Pruefsumme stimmt nicht, wird neu geholt")
    teil.replace(E / "basis" / "base.tar.gz")
    helfer("ersatz-basis-einspielen", timeout=6 * 3600)
    st["basis_eingespielt"] = time.time()
    (E / "basis" / "base.tar.gz").unlink(missing_ok=True)
    st.pop("neu_grund", None)
    _anfrage_json(p, "POST", "/fed/v1/hotswap/quittung", {"basis_fertig": True, "basis_sha": b["sha256"],
                                                          "kennung": st.get("original_kennung")})
    erg["basis"] = "eingespielt"


def _lokal(E: Path, rel: str) -> Path | None:
    import posixpath
    if posixpath.normpath(rel) != rel or rel.startswith("/") or ".." in rel.split("/"):
        return None
    w, _, rest = rel.partition("/")
    if w not in ("data", "media") or not rest:
        return None
    return E / w / rest


def _env_zahl(name: str, vorgabe: float) -> float:
    try:
        v = float((os.environ.get(name) or "").strip() or vorgabe)
        return v if v >= 0 else vorgabe
    except ValueError:
        return vorgabe


def _dateien_holen(p: FedPartner, E: Path, st: dict, erg: dict, ende: float) -> None:
    from urllib.parse import quote
    seit = float(st.get("dateien_seit") or -1)
    nach = st.get("dateien_nach") or ""
    start = st.get("dateien_lauf_start") or time.time()
    st["dateien_lauf_start"] = start
    geholt = 0
    # Drossel (07.12.2026): das erste Kopieren der Dateien (pumpfoil.org: ~31 GB, viele kleine Stuecke) lief ohne Pause mit
    # ~36 Anfragen/s und machte pumpfoil.org von aussen kaum erreichbar. Je Takt hoechstens FED_HOTSWAP_MB_JE_TAKT
    # (Vorgabe 40 MB, also ~2 MB/s bei 20-s-Takt) und FED_HOTSWAP_PAUSE_MS zwischen zwei Dateien (Vorgabe 100 ms).
    grenze_b = _env_zahl("FED_HOTSWAP_MB_JE_TAKT", 40) * 1024 * 1024
    pause_s = _env_zahl("FED_HOTSWAP_PAUSE_MS", 100) / 1000.0
    bytes_takt = 0
    while time.time() < ende and bytes_takt < grenze_b:
        r = _anfrage_json(p, "GET", f"/fed/v1/hotswap/dateien?seit={seit}&nach={quote(nach)}")
        for rel, groesse, mtime in r["dateien"]:
            if time.time() > ende or bytes_takt >= grenze_b:
                r["weiter"] = nach or None
                break
            ziel = _lokal(E, rel)
            if ziel is None:
                continue
            try:
                s = ziel.stat()
                if s.st_size == groesse and abs(s.st_mtime - mtime) < 1:
                    nach = rel
                    continue
            except OSError:
                pass
            ziel.parent.mkdir(parents=True, exist_ok=True)
            tmp = ziel.with_name(ziel.name + ".tmp")
            _herunterladen(p, f"/fed/v1/hotswap/datei?pfad={quote(rel)}", tmp, timeout=1800)
            os.utime(tmp, (mtime, mtime))
            tmp.replace(ziel)
            geholt += 1
            bytes_takt += int(groesse or 0)
            nach = rel
            if pause_s > 0:
                time.sleep(pause_s)
        if not r.get("weiter"):
            # Durchgang fertig: naechster nur noch fuer seither Geaendertes (5 s Sicherheitsabstand)
            st["dateien_seit"] = start - 5
            st["dateien_nach"] = ""
            st.pop("dateien_lauf_start", None)
            break
        nach = r["weiter"]
        st["dateien_nach"] = nach
    erg["dateien_neu"] = geholt
    st["dateien_geholt"] = int(st.get("dateien_geholt") or 0) + geholt
    if time.time() - st.get("voll_at", 0) > VOLL_ALLE_S and time.time() < ende:
        _loeschungen(p, E, st, erg)


def _loeschungen(p: FedPartner, E: Path, st: dict, erg: dict) -> None:
    from urllib.parse import quote
    da: set[str] = set()
    nach = ""
    while True:
        r = _anfrage_json(p, "GET", f"/fed/v1/hotswap/pfade?nach={quote(nach)}", timeout=120)
        da.update(r["pfade"])
        if not r.get("weiter"):
            break
        nach = r["weiter"]
    weg = 0
    for w in ("data", "media"):
        basis = E / w
        if not basis.is_dir():
            continue
        for wurzel, _o, namen in os.walk(basis):
            for d in namen:
                f = Path(wurzel) / d
                rel = f"{w}/{f.relative_to(basis).as_posix()}"
                if rel not in da and not d.endswith(".tmp"):
                    f.unlink(missing_ok=True)
                    weg += 1
    st["voll_at"] = time.time()
    erg["dateien_weg"] = weg


def status_ersatz() -> dict:
    E = ersatz_dir()
    st = _json_lesen(E / "stand.json")
    pg = st.get("pg") or {}
    eb = pg.get("eingespielt_bis") or 0
    return {"original": st.get("original"), "basis_eingespielt": bool(st.get("basis_eingespielt")),
            "basis_sha": st.get("basis_sha"), "wal_bis": st.get("wal_bis"), "pg_laeuft": pg.get("laeuft"),
            "pg_recovery": pg.get("recovery"), "verzug_s": int(time.time() - eb) if eb else None,
            "dateien_geholt": st.get("dateien_geholt"), "dateien_voll_at": st.get("voll_at"),
            "identitaet": (E / "identitaet" / "original.env").is_file(), "zuletzt": st.get("zuletzt"),
            "fehler": st.get("fehler"), "neu_grund": st.get("neu_grund"),
            "original_signiert_at": st.get("original_signiert_at"),
            "original_signiert_vor_s": int(time.time() - st["original_signiert_at"]) if st.get("original_signiert_at") else None}


class NochErreichbar(ValueError):
    """Review A11 e: das Original war eben noch signiert erreichbar — Uebernahme nur mit ausdruecklicher Bestaetigung."""


def uebernehmen(db: Session, instanz: str, original_abgeschaltet: bool = False, admin_id: int | None = None) -> dict:
    """Ernstfall: der Ersatz wird zum Original. Laeuft abgekoppelt (startet den Knoten neu).

    Review A11 e (01.12.2026): kein Fencing — laeuft das Original noch, gaebe es zwei Knoten mit derselben Identitaet.
    Deshalb verweigert, solange das Original in den letzten ERREICHBAR_S Sekunden gueltig signiert geantwortet hat, ausser
    der Admin bestaetigt ausdruecklich „Original ist abgeschaltet" (Feld `original_abgeschaltet`). Jede Uebernahme
    steht im Partner-Log (fed_partner_log) mit Bestaetigung und letztem Lebenszeichen."""
    p = original_partner(db)
    if p is None or p.instanz != (instanz or "").lower():
        raise ValueError("Dieser Server ist nicht der wirksame Ersatz von " + (instanz or "?"))
    s = status_ersatz()
    if not (s["basis_eingespielt"] and s["pg_laeuft"] and s["identitaet"]):
        raise ValueError("Ersatz noch nicht bereit (Grundkopie, Standby oder Identitaet fehlt)")
    vor = s.get("original_signiert_vor_s")
    if vor is not None and vor < ERREICHBAR_S and not original_abgeschaltet:
        raise NochErreichbar(f"{p.instanz} hat vor {vor} s noch signiert geantwortet — laeuft das Original noch? "
                             "Nur uebernehmen, wenn es abgeschaltet ist (Bestaetigung „Original ist abgeschaltet“).")
    from .modelle import partner_log
    partner_log(db, p.instanz, admin_id, {"hotswap_uebernahme": (None, (
        "Original ist abgeschaltet (vom Admin bestaetigt); " if original_abgeschaltet else "")
        + (f"zuletzt signiert erreichbar vor {vor} s" if vor is not None else "nie signiert erreicht"))})
    db.commit()
    log.warning("Hot Swap: Uebernahme von %s angefordert (Bestaetigung abgeschaltet: %s, letztes Lebenszeichen vor %s s)",
                p.instanz, original_abgeschaltet, vor)
    # Web-Prozess darf kein sudo (NoNewPrivileges): Auftrag ablegen, der Abgleich-Takt fuehrt ihn binnen einer Minute aus
    _json_schreiben(ersatz_dir() / "uebernahme.json", {"instanz": p.instanz, "at": time.time()})
    return {"ok": True, "verzug_s": s["verzug_s"], "hinweis": "startet beim naechsten Abgleich (hoechstens 1 Minute)"}
