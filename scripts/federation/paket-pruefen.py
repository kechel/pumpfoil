#!/usr/bin/env python3
"""Knoten-Paket pruefen, bevor es eingespielt wird (27.11.2026).

Jan, 27.11.2026: „die checksumme vom verifizierten node holen damit da kein scheiss drin stehen kann und man dem zip auch
glauben kann" — „ein endpunkt mit dem die ki die das je node macht die gueltigkeit des pakets pruefen kann".

Freigegebene Pakete stehen in einer signierten Paketliste (scripts/federation/serverliste.py paket) — seit 02.12.2026
signiert von einem ARBEITSSCHLUESSEL, den die Wurzel in der Serverliste eingesetzt hat; sie reist durchs ganze Netz,
jeder Knoten liefert sie oeffentlich unter /fed/v1/pakete aus.
Dieses Skript holt sie bei einem oder mehreren Knoten, prueft die Signatur gegen einen Wurzelschluessel, den DU vorgibst
(aus server/.env FED_WURZEL des laufenden Knotens oder --wurzel) — nie gegen einen, der mit dem Paket oder vom Knoten
kommt —, und vergleicht SHA-256 und Groesse der Datei. Nur Standardbibliothek + cryptography: laeuft auch ohne Knoten.

    python3 paket-pruefen.py <paket.zip> [--knoten https://node1.pumpfoil.org ...] [--wurzel <b64> ...]
        ohne --knoten: der eigene Knoten (http://127.0.0.1:8090).
        Wurzel 2-von-3 (02.12.2026, Review C1): die Paketliste gilt mit Signaturen von mindestens ZWEI der drei
        Wurzelschluessel. Woher die drei oeffentlichen Schluessel kommen: dreimal --wurzel, sonst WURZELN aus
        server/app/federation/serverliste.py daneben (fest im Code), vor dem Livegang ersatzweise FED_WURZELN aus
        server/.env; auf einem Testnetz-Knoten (FED_TESTNETZ=1 in server/.env) immer FED_WURZELN. UEBERGANG (nur solange dort VOR_LIVEGANG = True): ein einzelner Schluessel (--wurzel einmal bzw.
        FED_WURZEL aus server/.env) prueft die alte Einzelsignatur.
        ARBEITSSCHLUESSEL (02.12.2026): die Paketliste signiert im Alltag ein Arbeitsschluessel, nicht die Wurzel. Dann
        holt das Skript zusaetzlich die Serverliste des Knotens (/fed/v1/serverliste), prueft SIE gegen die
        Wurzelschluessel (wie oben) und nimmt daraus die Arbeitsschluessel mit Zweck „pakete" (nicht abgelaufen). Die
        Paketliste muss von einem davon signiert sein. Eine Paketliste mit Wurzel-Signatur gilt weiterhin direkt.
        Mehrere --knoten: alle muessen dieselbe gueltige Liste mit diesem Paket liefern (Gegenprobe).
    Ende 0 = freigegeben (Commit und Datum werden genannt), 1 = NICHT freigegeben / Pruefung gescheitert.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import urllib.request
from pathlib import Path


SERVER = Path(__file__).resolve().parents[2] / "server"
SCHWELLE = 2


def _env(name: str) -> str | None:
    try:
        for z in (SERVER / ".env").read_text().splitlines():
            if z.startswith(name + "="):
                return z.split("=", 1)[1].strip() or None
    except OSError:
        return None
    return None


def _wurzel_aus_env() -> str | None:
    return _env("FED_WURZEL")


def _code_werte() -> tuple[tuple[str, ...], bool]:
    """(WURZELN, VOR_LIVEGANG) aus server/app/federation/serverliste.py — gelesen, nicht importiert (nur Standardbibliothek).
    Datei fehlt: keine Wurzeln, kein Uebergang (dann nur mit dreimal --wurzel)."""
    import ast
    wurzeln, vor = (), False
    try:
        baum = ast.parse((SERVER / "app" / "federation" / "serverliste.py").read_text())
    except (OSError, SyntaxError):
        return wurzeln, vor
    for n in baum.body:
        ziel = n.target if isinstance(n, ast.AnnAssign) else (n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else None)
        if not isinstance(ziel, ast.Name) or n.value is None:
            continue
        try:
            if ziel.id == "WURZELN":
                wurzeln = tuple(ast.literal_eval(n.value))
            elif ziel.id == "VOR_LIVEGANG":
                vor = bool(ast.literal_eval(n.value))
        except ValueError:
            pass
    return wurzeln, vor


def _verify(key: str, sig: str, inhalt: str) -> bool:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(base64.b64decode(sig), inhalt.encode())
        return True
    except Exception:  # noqa: BLE001
        return False


def signatur_gueltig(p: dict, wurzeln: list[str]) -> bool:
    """Drei (oder mehr) Schluessel: mindestens SCHWELLE verschiedene gueltige `sigs`. Ein Schluessel: alte `sig` (Uebergang)."""
    if len(set(wurzeln)) >= SCHWELLE:
        gut = {e.get("key") for e in p.get("sigs") or [] if isinstance(e, dict) and e.get("key") in wurzeln
               and _verify(str(e.get("key")), str(e.get("sig")), p["inhalt"])}
        return len(gut) >= SCHWELLE
    return len(wurzeln) == 1 and isinstance(p.get("sig"), str) and _verify(wurzeln[0], p["sig"], p["inhalt"])


def _jcs(x) -> str:
    """RFC 8785 fuer die Werte, die in der Paketliste vorkommen (Text, Ganzzahl, Listen, Objekte)."""
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _zeit(x) -> float | None:
    from datetime import datetime, timezone
    try:
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def arbeitsschluessel(knoten: str, wurzeln: list[str], zweck: str = "pakete") -> set[str]:
    """Arbeitsschluessel mit `zweck` aus der Wurzel-signierten Serverliste des Knotens (gegen DEINE Wurzeln geprueft)."""
    import time
    with urllib.request.urlopen(knoten.rstrip("/") + "/fed/v1/serverliste", timeout=20) as r:
        sl = json.load(r)
    if not isinstance(sl, dict) or not isinstance(sl.get("inhalt"), str) or not signatur_gueltig(sl, wurzeln):
        raise ValueError("Serverliste des Knotens ungueltig (Wurzel) — Arbeitsschluessel nicht belegt")
    d = json.loads(sl["inhalt"])
    if d.get("kanon") != "jcs1" or _jcs(d) != sl["inhalt"]:
        raise ValueError("Serverliste nicht in kanonischer Form")
    out = set()
    for e in d.get("arbeit") or []:
        if not isinstance(e, dict) or not isinstance(e.get("key"), str) or zweck not in (e.get("zweck") or []):
            continue
        if e.get("gueltig_bis") is not None and ((_zeit(e["gueltig_bis"]) or 0) <= time.time()):
            continue
        out.add(e["key"])
    return out


def liste_holen(knoten: str, wurzel) -> dict:
    wurzeln = [wurzel] if isinstance(wurzel, str) else list(wurzel)
    with urllib.request.urlopen(knoten.rstrip("/") + "/fed/v1/pakete", timeout=20) as r:
        j = json.load(r)
    p = j.get("pakete")
    if not isinstance(p, dict) or not isinstance(p.get("inhalt"), str) or not (isinstance(p.get("sig"), str) or p.get("sigs")):
        raise ValueError("keine Paketliste (Knoten zu alt oder noch keine Freigabe)")
    if not signatur_gueltig(p, wurzeln):
        # 02.12.2026: im Alltag signiert ein Arbeitsschluessel — der muss in der Wurzel-signierten Serverliste stehen
        arbeit = arbeitsschluessel(knoten, wurzeln)
        if not any(isinstance(e, dict) and e.get("key") in arbeit and _verify(str(e["key"]), str(e.get("sig")), p["inhalt"])
                   for e in p.get("sigs") or []):
            raise ValueError("Signatur ungueltig: weder Wurzel" + (" (2-von-3)" if len(set(wurzeln)) >= SCHWELLE else "")
                             + " noch ein Arbeitsschluessel (Zweck pakete) aus der Serverliste")
    d = json.loads(p["inhalt"])
    if d.get("art") != "pakete" or d.get("kanon") != "jcs1" or _jcs(d) != p["inhalt"]:
        raise ValueError("Paketliste nicht in kanonischer Form")
    return d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip")
    ap.add_argument("--knoten", action="append", default=[])
    ap.add_argument("--wurzel", action="append", default=[])
    a = ap.parse_args()
    code, vor_livegang = _code_werte()
    testnetz = (_env("FED_TESTNETZ") or "0") == "1"      # 06.12.2026: Testnetz-Knoten -> immer FED_WURZELN
    if a.wurzel:
        wurzel = list(a.wurzel)
    elif testnetz and _env("FED_WURZELN"):
        wurzel = [k.strip() for k in _env("FED_WURZELN").split(",") if k.strip()]
    elif code:
        wurzel = list(code)
    elif vor_livegang and _env("FED_WURZELN"):
        wurzel = [k.strip() for k in _env("FED_WURZELN").split(",") if k.strip()]
    elif vor_livegang and _wurzel_aus_env():
        wurzel = [_wurzel_aus_env()]
    else:
        wurzel = []
    if not wurzel:
        print("FEHLER: keine Wurzelschluessel (dreimal --wurzel, WURZELN im Code oder vor dem Livegang FED_WURZEL[N] in server/.env)")
        return 1
    if len(wurzel) == 1 and not vor_livegang and (SERVER / "app" / "federation" / "serverliste.py").exists():
        print("FEHLER: ein einzelner Wurzelschluessel gilt nach dem Livegang nicht mehr (2-von-3) — drei angeben")
        return 1
    roh = Path(a.zip).read_bytes()
    sha = hashlib.sha256(roh).hexdigest()
    knoten = a.knoten or ["http://127.0.0.1:8090"]
    treffer = []
    for k in knoten:
        try:
            d = liste_holen(k, wurzel)
        except Exception as exc:  # noqa: BLE001
            print(f"NICHT FREIGEGEBEN: {k}: Paketliste ungueltig oder nicht abrufbar ({exc})")
            return 1
        e = next((x for x in d.get("pakete") or [] if x.get("sha256") == sha), None)
        if e is None or int(e.get("groesse") or -1) != len(roh):
            print(f"NICHT FREIGEGEBEN: {k} kennt kein Paket mit SHA-256 {sha} und {len(roh)} Byte "
                  f"(Paketliste v{d.get('v')}, {len(d.get('pakete') or [])} Pakete)")
            return 1
        neuestes = (d.get("pakete") or [])[-1]
        treffer.append((k, d.get("v"), e, neuestes))
    k, v, e, neuestes = treffer[0]
    print(f"FREIGEGEBEN: {Path(a.zip).name} = {e['datei']} (Commit {e.get('commit')}, {e.get('datum')}), "
          f"SHA-256 {sha}, geprueft bei {len(treffer)} Knoten (Paketliste v{v})")
    if neuestes.get("sha256") != sha:
        print(f"HINWEIS: es gibt ein neueres freigegebenes Paket: {neuestes.get('datei')} ({neuestes.get('url')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
