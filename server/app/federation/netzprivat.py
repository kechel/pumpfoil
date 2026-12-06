"""Netz-Privatsphaere je Knoten UND je Fahrer (01.12.2026).

Jan, 01.12.2026: „je node will ich puls, location und uhrzeit genauso einschraenken koennen wie die user selber, und auch
umgekehrt jeder user soll dann nochmal selber trotzdem das einschraenken koennen auch wenn der node es eigentlich erlaubt,
die nicht verfuegbaren optionen auf dem eigenen node sollen entsprechend angezeigt und nicht aenderbar sein je user" —
„alles als default ein aber, puls gehoert mit in die checkliste im consent dialog".

Wirksam ist ein Feld nur, wenn Knoten UND Fahrer es erlauben. Vorgabe des Knotens: alles erlaubt. Vorgabe des Fahrers:
Ort und Startzeit an, Puls AUS (01.12.2026, Jan: Gesundheitsdaten, Art. 9 DSGVO — ausdrueckliche Einwilligung, keine
Vorauswahl; der Knoten gibt nur frei, der Fahrer muss selbst anhaken). Wer Puls beim Ja (A7) ausdruecklich als an
gespeichert hat, behaelt ihn; wer nie gewaehlt hat, hat seitdem keinen Puls im Netz (nur Testnutzer).
- ort      Ort/Spot im Grundaustausch; aus -> auch die Spuren der Stufe-2-Details formtreu versetzt
- uhrzeit  genaue Startzeit; aus -> nur die volle Stunde
- (caption bis 01.12.2026 ein Feld; jetzt immer mit, auch bei verborgenem Ort — Jan: „wer da einen ort reinschreibt
           macht das selber")
- (foil    bis 01.12.2026 ein Feld; jetzt immer mit, schon in Stufe 1)
- puls     Puls je Spurpunkt in den Stufe-2-Details — geht ueberall hin, wohin die Details gehen (auch „Stufe 2 netzweit",
           Jan 01.12.2026: „einfach 'federation weit' oder eben nicht"). Bis 01.12.2026 ein Haken je Partner.
           Knoten mit puls aus nimmt auch keinen Puls von Partnern an (stufe2 beim Einspielen).
Der Knoten-Stand liegt in inst_einstellung (`netz_privat_knoten`), der des Fahrers in settings_json["netz_privat"].
"""
from __future__ import annotations

import json
import time

FELDER = ("ort", "uhrzeit", "puls")   # Foil + Bildunterschrift seit 01.12.2026 immer mit (Jan: „das ist immer an, auch schon auf lvl1" — „und caption auch")
SCHLUESSEL = "netz_privat_knoten"
_CACHE = {"t": 0.0, "wert": None}


VORGABE_KNOTEN = {f: True for f in FELDER}
VORGABE_FAHRER = {"ort": True, "uhrzeit": True, "puls": False}   # 01.12.2026: Puls nie vorausgewaehlt (Art. 9 DSGVO)


def _sauber(d, vorgabe: dict[str, bool] | None = None) -> dict[str, bool]:
    d = d if isinstance(d, dict) else {}
    v = vorgabe or VORGABE_KNOTEN
    return {f: bool(d.get(f, v[f])) for f in FELDER}


def knoten(db=None) -> dict[str, bool]:
    """Was dieser Knoten ueberhaupt ins Netz laesst (Admin › Federation › Datenschutz). 30 s gemerkt."""
    if _CACHE["wert"] is not None and time.time() - _CACHE["t"] < 30:
        return dict(_CACHE["wert"])
    from .auftritt import _lesen
    eigen = db is None
    if eigen:
        from ..db import SessionLocal
        db = SessionLocal()
    try:
        w = _sauber(_lesen(db, SCHLUESSEL, {}))
    except Exception:  # noqa: BLE001 — Tabelle fehlt (frischer Knoten/Tests): Vorgabe
        w = _sauber({})
    finally:
        if eigen:
            db.close()
    _CACHE.update(t=time.time(), wert=w)
    return dict(w)


def knoten_setzen(db, admin_id: int, neu: dict) -> dict[str, bool]:
    from datetime import datetime, timezone
    from .auftritt import InstEinstellung
    alt = knoten(db)
    w = {f: (bool(neu[f]) if isinstance(neu.get(f), bool) else alt[f]) for f in FELDER}
    e = db.get(InstEinstellung, SCHLUESSEL) or InstEinstellung(schluessel=SCHLUESSEL, wert_json="null")
    e.wert_json, e.geaendert_von, e.geaendert_at = json.dumps(w), admin_id, datetime.now(timezone.utc)
    db.add(e)
    _CACHE.update(t=0.0, wert=None)
    return w


def fahrer(u) -> dict[str, bool]:
    """Eigene Wahl des Fahrers (ohne Knoten). Vorgabe: Ort und Startzeit an, Puls aus (VORGABE_FAHRER)."""
    try:
        s = (json.loads(u.settings_json) if u is not None and u.settings_json else {}).get("netz_privat") or {}
    except (ValueError, TypeError):
        s = {}
    return _sauber(s, VORGABE_FAHRER)


def wirksam(u, kn: dict[str, bool] | None = None) -> dict[str, bool]:
    kn = kn if kn is not None else knoten()
    f = fahrer(u)
    return {x: f[x] and kn[x] for x in FELDER}


def ort_ids(db, *, auch_uhrzeit: bool = False) -> set[int]:
    """Konten, deren Sessions in ORTS-Summen ins Netz zaehlen duerfen: Spot-Karte (stufe1.spots_stand, zahlen „spots"),
    Heatmap-Zellen (heatmap_netz) und gruene Spots (bestenlisten.eigene_gruene_spots).

    01.12.2026 (Review B3, Jan: „Ort aus gilt auch fuer Spots und Heatmaps", „Einwilligung und Technik muessen exakt
    uebereinstimmen"): nur Fahrer MIT Ja (fed_global), nie unter 16, keine Gast-/Schattenkonten anderer Knoten, und nur,
    wenn der Ort im Netz wirksam erlaubt ist (Fahrer UND Knoten). Knoten mit Ort aus -> leer: dann geht gar keine
    Spot-Karte, Heatmap oder Spot-Lage dieses Knotens ins Netz. `auch_uhrzeit`: zusaetzlich „genaue Startzeit" an — fuer
    Live-Signale (gruener Spot = jetzt gerade dort), die die genaue Zeit verraten."""
    kn = knoten(db)
    if not kn["ort"] or (auch_uhrzeit and not kn["uhrzeit"]):
        return set()
    from .. import models
    from .jugend import raus_ids
    from .modelle import FedFremdNutzer
    raus = raus_ids(db) | {u for (u,) in db.query(FedFremdNutzer.user_id).filter(FedFremdNutzer.user_id.isnot(None))}
    out = set()
    for uid, sj in db.query(models.User.id, models.User.settings_json):
        if uid in raus:
            continue
        f = fahrer(type("U", (), {"settings_json": sj})())
        if f["ort"] and (f["uhrzeit"] or not auch_uhrzeit):
            out.add(uid)
    return out


def fahrer_setzen(db, u, body: dict, beim_ja: bool = False, weg: str = "web", details: dict | None = None) -> dict[str, bool]:
    """Wahl des Fahrers speichern ({ort?, uhrzeit?, puls?: bool}) — gemeinsam fuer Web (/api/fed/netz-privat) und REST
    (01.12.2026, damit beide Wege dieselbe Regel haben). Felder, die der Knoten sperrt, bleiben unveraendert.

    `beim_ja` (Review A7, Zustimmungsdialog, erstes Ja): JEDES Feld wird ausdruecklich gespeichert und im Register
    eingetragen, auch wenn es der Vorgabe entspricht; ein vom Knoten gesperrtes Feld als aus (wird also nicht spaeter ohne
    Zutun wirksam, wenn der Betreiber es freigibt). Unter 16 nichts einschalten (403). Committet und stoesst die Ausgabe
    an, wenn sich etwas aendert. Rueckgabe: neue Wahl des Fahrers."""
    from . import abgleich, ausgabe
    from .geaendert import nutzer_markieren
    from .register import eintragen
    alt, kn = fahrer(u), knoten(db)
    if beim_ja:
        neu = {f: bool(kn[f] and (body[f] if isinstance(body.get(f), bool) else alt[f])) for f in FELDER}
    else:
        neu = {f: (bool(body[f]) if isinstance(body.get(f), bool) and kn[f] else alt[f]) for f in FELDER}
    if any(neu.values()):
        from .jugend import sperre
        sperre(u)
    if neu != alt or beim_ja:
        s = json.loads(u.settings_json or "{}")
        s["netz_privat"] = neu
        u.settings_json = json.dumps(s)
        for f in FELDER:
            if beim_ja:
                d = {"beim_ja": True, **({"knoten_gesperrt": True} if not kn[f] else {}), **(details or {})}
                eintragen(db, u.id, f"netz:{f}", "erteilt" if neu[f] else "widerrufen", d, weg=weg, auch_ohne_vorher=True)
            elif neu[f] != alt[f]:
                eintragen(db, u.id, f"netz:{f}", "erteilt" if neu[f] else "widerrufen", details or None, weg=weg)
        nutzer_markieren(db, [u.id])
        db.commit()
        if ausgabe.aktualisieren(db):
            abgleich.anstossen(db)
    # Bild der Fahrtform (03.12.2026, formbild.py) — vierter Haken im Zustimmungsdialog, gleiche Regeln: beim Ja
    # ausdruecklich gespeichert und im Register (ohne Angabe: die Vorgabe des Knotens wird zur eigenen Wahl)
    fb = body.get("fahrtbild")
    if beim_ja or isinstance(fb, bool):
        from . import formbild
        formbild.fahrer_setzen(db, u, fb if isinstance(fb, bool) else formbild.erlaubt(db, u), weg=weg,
                               details={**({"beim_ja": True} if beim_ja else {}), **(details or {})}, beim_ja=beim_ja)
    return neu
