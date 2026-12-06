"""Teilnahmebedingungen federationsweiter Events, erzeugt aus den Event-Einstellungen (AUFTRAG-2 3.3).

Der Server kennt nur Bausteine (Schluessel + Parameter) und einen Hash darueber; die TEXTE je Baustein liegen im Web
(web/src/federation/bedingungenTexte.ts, de + en). So zeigt jeder Knoten denselben Inhalt in seiner Sprache, und die
Zustimmung eines Fahrers verweist ueber den Hash auf genau diese Fassung.
"""
from __future__ import annotations

import hashlib

from .kanon import jcs

# Reihenfolge = Reihenfolge im Dialog. Neue Bausteine nur zusammen mit den Texten im Web und FORMATE.md.
SCHLUESSEL = ("opt_in", "zeitraum", "wertungen", "beschraenkung", "daten", "veroeffentlicht", "empfaenger", "dauerhaft",
              "name_nach_loeschung", "automatisch", "abschluss", "team", "zusatz")


def bausteine(inhalt: dict) -> list[dict]:
    """Bausteine zu einem Paket-Inhalt (ohne `bedingungen`). Die Liste der Empfaenger-Knoten steht NICHT im Hash (sie
    aendert sich mit dem Netz, die Bedingung „an alle Server im Netz" nicht) — die Anzeige ergaenzt sie (anzeige())."""
    r = inhalt.get("regeln") or {}
    e = inhalt.get("einstellungen") or {}
    out: list[dict] = [{"schluessel": "opt_in", "parameter": {}},
                       {"schluessel": "zeitraum", "parameter": {"start": inhalt.get("start"), "ende": inhalt.get("ende"),
                                                                "zeitzone": inhalt.get("zeitzone")}}]
    tafeln = [{k: t.get(k) for k in ("kennzahl", "sportart", "accel_only", "nur_brett", "foil_band")}
              for t in r.get("tafeln") or []]
    out.append({"schluessel": "wertungen", "parameter": {"tafeln": tafeln, "summen": list(r.get("summen") or [])}})
    spots = [s.get("name") for s in r.get("spots") or []]
    if spots or r.get("ohne_dateien"):
        out.append({"schluessel": "beschraenkung", "parameter": {"spots": spots, "ohne_dateien": bool(r.get("ohne_dateien"))}})
    if e.get("fed_weit"):
        # Event-Daten (event_daten.py, 20.11.2026): was beim Mitmachen an den Gastgeber geht — versiegelt, nur ueber
        # Stufe-2-Verbindungen, nur Sessions im Zeitraum und in den Sportarten des Events, nie Puls.
        out.append({"schluessel": "daten", "parameter": {"nur_gastgeber": True, "versiegelt": True, "puls": False,
                                                         "laeufe": True, "karte": True}})
    # Parameter `karte`/`s2` (20.11.2026): die Texte dazu sagen, dass der Gastgeber die gewertete Session mit Karte
    # zeigt und dass das Ergebnis nur ueber Stufe-2-Verbindungen reist — als Parameter, damit sich der Hash aendert.
    # 01.12.2026 (Fassung event-bausteine-3): `netz` statt `s2` — federationsweite Events gehen samt Ergebnis an ALLE
    # Partner im Netz (events.py, seit 27.11.), Stufe-1-Knoten zeigen sie nur an; der alte Text („nur Stufe-2-Server")
    # stimmte nicht. `bis_ende_wartezeit` (Abmelden sperrt ab Ende + Wartezeit, fedweit._endgueltig) und `referee`
    # (Admins des Gastgebers nehmen bis „endgueltig" Laeufe eigener Fahrer heraus, danach nichts mehr) — als Parameter,
    # damit sich der Hash mit dem Text aendert. Aeltere Webs kennen sie nicht und zeigen ihren alten Text; `s2` von
    # aelteren Gastgebern zeigt das Web weiter mit dem Text, dem dort zugestimmt wurde.
    fw = bool(e.get("fed_weit"))
    out += [{"schluessel": "veroeffentlicht", "parameter": {"karte": True} if fw else {}},
            {"schluessel": "empfaenger", "parameter": {"alle": True, **({"netz": True} if fw else {})}},
            {"schluessel": "dauerhaft", "parameter": {"bis_ende_wartezeit": True} if fw else {}},
            # Jan 20.11.2026: „ein event war ein event mit oeffentlichem ergebnis bei federation-weiten events" — der Name
            # bleibt immer (keine Wahl des Veranstalters mehr); `ergebnis_bleibt` aendert den Hash gegenueber frueher.
            {"schluessel": "name_nach_loeschung", "parameter": {"name_bleibt": True, "ergebnis_bleibt": True}},
            {"schluessel": "automatisch", "parameter": {"referee": True} if fw else {}},
            {"schluessel": "abschluss", "parameter": {"grace_min": int(e.get("grace_min") or 0)}}]
    n = r.get("team_wertung_n")
    if n is not None:
        out.append({"schluessel": "team", "parameter": {"n": int(n)}})
    zusatz = (e.get("zusatz_text") or "").strip()
    if zusatz:
        out.append({"schluessel": "zusatz", "parameter": {"text": zusatz}})
    return out


def hash_von(bs: list[dict]) -> str:
    return hashlib.sha256(jcs(bs).encode()).hexdigest()


def anzeige(bs: list[dict], empfaenger: list[str]) -> list[dict]:
    """Kopie fuer den Dialog: beim Baustein `empfaenger` die heute bekannten Knoten dazu (nicht Teil des Hashs)."""
    out = []
    for b in bs:
        b = {"schluessel": b["schluessel"], "parameter": dict(b.get("parameter") or {})}
        if b["schluessel"] == "empfaenger":
            b["parameter"]["knoten"] = sorted(set(empfaenger))
        out.append(b)
    return out
