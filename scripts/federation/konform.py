#!/usr/bin/env python3
"""Konformitaetspruefung Stufe 1 — Pruefvektoren erzeugen/pruefen, Ausgabe eines Partners pruefen (12.11.2026).

Regeln: docs/federation/FORMATE.md · Code: app/federation/konform.py

    cd server && .venv/bin/python ../scripts/federation/konform.py erzeugen     # Vektoren neu schreiben (deterministisch)
    cd server && .venv/bin/python ../scripts/federation/konform.py vektoren     # eigene Pruefung gegen alle Vektoren
    cd /srv/pumpfoil/server && sudo -n -u foil .venv/bin/python ../scripts/federation/konform.py partner node2.pumpfoil.org
                                                                       # Ausgeben + Rundlauf eines Partners (auf einem Knoten)

Die Schluessel in den Vektoren sind OEFFENTLICHE Testschluessel (Seed = sha256 eines festen Textes) — nie fuer echte Knoten.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, os.getcwd())
# Nur als Aufruf (auf einem Knoten: server/.env wie fed.py) — nicht beim Import aus den Tests, sonst landen die
# Schalter der echten .env (EVENT_JE_LAUF, TEAM_GLOBAL …) in os.environ und spaetere Tests rechnen anders.
if __name__ == "__main__" and os.path.exists(".env"):
    for zeile in open(".env"):
        if "=" in zeile and not zeile.lstrip().startswith("#"):
            k, v = zeile.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

from app.federation import kanon, konform  # noqa: E402

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../docs/federation/konformitaet/vektoren-k1.json")
JETZT = "2026-11-12T12:00:00Z"
HEIMAT, FREMD = "kandidat.test", "fremd.test"


def _key(text: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(text.encode()).digest())


KEYS = {HEIMAT: _key("pumpfoil-konformitaet-k1-kandidat"), FREMD: _key("pumpfoil-konformitaet-k1-fremd")}


def _pub(k: Ed25519PrivateKey) -> str:
    return base64.b64encode(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def _sig(key, inhalt: str) -> dict:
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def _beleg(art: str, k: str, d: dict, heimat=HEIMAT, key=None, signiert="2026-11-12T11:59:00.000000Z", roh=None) -> dict:
    meta = {"heimat": heimat, "kanon": kanon.MARKE, "signiert": signiert}
    meta.update({"session_uuid": k} if art == "session" else {"art": art, "schluessel": k})
    x = {**{a: v for a, v in d.items() if a != "beleg"}, **meta}
    inhalt = roh(x) if roh else kanon.jcs(x)
    return _sig(key or KEYS[heimat], inhalt)


SESSION = {"session_uuid": "k1-sess-0001", "nutzer": "42", "start": "2026-11-12T09:00:53Z", "sport": "pumpfoil",
           "ort": "Testsee", "spot": "6", "netzweit": True, "num_runs": 6, "foiling_distance_m": 1229.6,
           "foiling_time_s": 302, "max_speed_mps": 5.37, "best_distance_m": 266.7, "best_duration_s": 67,
           "best_speed_mps": 5.37, "pump_count": 313, "detection": "model"}
NUTZER = {"id": "42", "name": "Hélène Test 🏄", "land": "DE", "avatar": None, "global_aus": False, "netzweit": True}


TEILNAHME = {"gastgeber": "gastgeber.test", "event": 12, "nutzer": "42", "seit": "2026-11-12T10:00:00Z",
             "paket_hash": "a" * 64, "netzweit": True}


def _paket(key=None, hash_falsch=False, roh=None) -> dict:
    from app.federation import bedingungen
    d = {"art": "event_paket", "gastgeber": HEIMAT, "event_id": 12, "titel": "Test-Event", "beschreibung": "",
         "banner_url": None, "start": "2026-11-14T08:00:00Z", "ende": "2026-11-15T18:00:00Z", "zeitzone": "Europe/Berlin",
         "regeln": {"tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil"}], "spots": [], "ohne_dateien": False,
                    "team_wertung_n": 5, "summen": []},
         "einstellungen": {"fed_weit": True, "grace_min": 240, "name_bleibt": False, "zusatz_text": "", "einsprueche": False,
                           "echte_spur_top": 0}, "endgueltig_am": None}
    bs = bedingungen.bausteine(d)
    d["bedingungen"] = {"bausteine": bs, "hash": bedingungen.hash_von(bs)}
    if hash_falsch:
        d["einstellungen"]["grace_min"] = 60
        d["bedingungen"]["bausteine"] = bedingungen.bausteine(d)
    x = {**d, "fassung": 1, "signiert": "2026-11-12T11:59:00Z", "kanon": kanon.MARKE}
    return _sig(key or KEYS[HEIMAT], roh(x) if roh else kanon.jcs(x))


def _e(art, d, k=None, beleg=True, **bkw):
    k = k or (d.get("session_uuid") if art == "session" else d.get("id"))
    d = copy.deepcopy(d)
    if beleg:
        d["beleg"] = _beleg(art, k, d, **bkw)
    return {"art": art, "schluessel": k, "daten": d}


def _s(**aend):
    d = {**SESSION, **aend}
    return {k: v for k, v in d.items() if v is not ...}


def vektoren() -> list[dict]:
    V = []

    def v(vid, text, eingabe, fehler=(), warnungen=(), art="eintrag", **x):
        V.append({"id": vid, "text": text, "art": art, "eingabe": eingabe,
                  "erwartet": {"ok": not fehler, "fehler": sorted(fehler), "warnungen": sorted(warnungen)}, **x})

    v("gueltig-session", "gültige Session mit Beleg", _e("session", SESSION))
    v("gueltig-nutzer", "gültiger Nutzer, Umlaut + Emoji im Namen", _e("nutzer", NUTZER))
    v("unbekanntes-feld", "unbekanntes Zusatzfeld (signiert mitgeschickt) wird ignoriert", _e("session", _s(windstaerke_bft=3)))
    # Zeit
    v("zeit-ohne-zone", "Ortszeit ohne Zone", _e("session", _s(start="2026-11-12T10:00:53")), ["E_ZEIT_OHNE_ZONE"])
    v("zeit-versatz", "Zeit mit Versatz statt UTC", _e("session", _s(start="2026-11-12T10:00:53+01:00")), ["E_ZEIT_NICHT_UTC"])
    v("zeit-sommerzeit", "Sommerzeit-Umstellung (+02:00, Nacht der Umstellung)", _e("session", _s(start="2026-03-29T02:30:00+02:00")), ["E_ZEIT_NICHT_UTC"])
    v("zeit-zukunft", "Start in der Zukunft", _e("session", _s(start="2026-11-13T09:00:00Z")), ["E_ZEIT_ZUKUNFT"])
    v("zeit-format", "deutsches Datumsformat", _e("session", _s(start="12.11.2026 09:00")), ["E_ZEIT_FORMAT"])
    v("zeit-ms", "Zeit als Zahl (ms seit 1970)", _e("session", _s(start=1794474053000)), ["E_TYP"])
    # Zahlen
    v("zahl-komma", "Dezimalkomma als Text", _e("session", _s(foiling_distance_m="1229,6")), ["E_DEZIMALKOMMA"])
    v("zahl-text", "Zahl als Text", _e("session", _s(foiling_distance_m="1229.6")), ["E_ZAHL_ALS_TEXT"])
    v("zahl-nan", "NaN (nicht-standardisiertes JSON)", None, ["E_NICHT_ENDLICH"],
      roh='{"art":"session","schluessel":"k1-sess-0001","daten":{"session_uuid":"k1-sess-0001","nutzer":"42","start":"2026-11-12T09:00:53Z","sport":"pumpfoil","max_speed_mps":NaN}}', ohne_beleg=True)
    v("zahl-unendlich", "Infinity", None, ["E_NICHT_ENDLICH"],
      roh='{"art":"session","schluessel":"k1-sess-0001","daten":{"session_uuid":"k1-sess-0001","nutzer":"42","start":"2026-11-12T09:00:53Z","sport":"pumpfoil","foiling_time_s":Infinity}}', ohne_beleg=True)
    v("zahl-negativ", "negative Dauer", _e("session", _s(foiling_time_s=-302)), ["E_NEGATIV"])
    v("zahl-ganz", "Laufzahl als Bruch", _e("session", _s(num_runs=5.5)), ["E_KEINE_GANZZAHL"])
    v("zahl-bool", "Wahrheitswert statt Zahl", _e("session", _s(num_runs=True)), ["E_TYP"])
    # Einheiten (Plausibilitaet: nur Warnung)
    v("einheit-ms", "Foil-Zeit in ms statt s", _e("session", _s(foiling_time_s=302000, best_duration_s=67000)), [],
      ["W_DAUER_EINHEIT", "W_STRECKE_EINHEIT"])
    v("einheit-km", "Strecke in km statt m", _e("session", _s(foiling_distance_m=1.2296, best_distance_m=0.2667)), [], ["W_STRECKE_EINHEIT"])
    v("einheit-kmh", "Tempo in km/h statt m/s", _e("session", _s(max_speed_mps=19.33, best_speed_mps=19.33)), [], ["W_TEMPO_EINHEIT"])
    v("einheit-best", "bester Lauf länger als alle zusammen", _e("session", _s(best_duration_s=400)), [], ["W_BEST_UEBER_GESAMT"])
    # Koordinaten (Spot)
    v("koord-gueltig", "Spot gültig", {"art": "spot", "schluessel": "6", "daten": {"name": "Testsee", "lat": 49.51, "lon": 8.12}})
    v("koord-vertauscht", "Breite/Länge vertauscht (Sydney)", {"art": "spot", "schluessel": "7", "daten": {"lat": 151.21, "lon": -33.87}}, ["E_KOORD_VERTAUSCHT"])
    v("koord-bereich", "außerhalb des Wertebereichs", {"art": "spot", "schluessel": "8", "daten": {"lat": 49.5, "lon": 200.0}}, ["E_KOORD_BEREICH"])
    v("koord-text", "Koordinate als Text mit Komma", {"art": "spot", "schluessel": "9", "daten": {"lat": "49,5", "lon": 8.1}}, ["E_DEZIMALKOMMA"])
    # Pflichtfelder / Groesse
    v("pflicht-start", "Start fehlt", _e("session", _s(start=...)), ["E_PFLICHT_FEHLT"])
    v("pflicht-name", "Name fehlt", _e("nutzer", {**NUTZER, "name": ""}), ["E_PFLICHT_FEHLT"])
    v("zu-gross", "übergroße Nachricht (Bildunterschrift 20 KB)", _e("session", _s(caption="x" * 20000)), ["E_ZU_GROSS"])
    v("kennung", "Session-Kennung mit Leerzeichen", _e("session", _s(session_uuid="k1 sess 1"), k="k1 sess 1"), ["E_KENNUNG"])
    # Namen
    v("name-nfd", "kombinierende Zeichen (NFD statt NFC)", _e("nutzer", {**NUTZER, "name": "Jörg"}), ["E_NAME_NFC"])
    v("name-rand", "Leerzeichen am Rand", _e("nutzer", {**NUTZER, "name": " Anna "}), ["E_NAME_RAND"])
    v("name-steuer", "Steuerzeichen im Namen", _e("nutzer", {**NUTZER, "name": "Anna\u0007"}), ["E_NAME_STEUERZEICHEN"])
    v("land", "Land klein geschrieben", _e("nutzer", {**NUTZER, "land": "de"}), ["E_LAND"])
    # Signaturen
    v("sig-falsch", "Signatur mit falschem Schlüssel", _e("session", SESSION, key=KEYS[FREMD]), ["E_SIGNATUR"])
    v("sig-nicht-kanonisch", "Signatur über nicht kanonische Bytes (Leerzeichen, Pythons Zahlformat)",
      _e("session", SESSION, roh=lambda x: json.dumps(x, sort_keys=True)), ["E_NICHT_KANONISCH"])
    v("sig-andere-heimat", "gültige Signatur eines anderen Knotens, als eigene ausgegeben",
      _e("session", SESSION, heimat=FREMD), ["E_FREMDE_HEIMAT"], pruefschluessel=FREMD)
    v("sig-unterwegs-veraendert", "weitergereicht, Inhalt unterwegs verändert (Läufe 6 -> 60)",
      (lambda e: (e["daten"].__setitem__("num_runs", 60), e)[1])(_e("session", SESSION)), ["E_BELEG_ABWEICHUNG"])
    v("sig-andere-session", "Beleg einer anderen Session angehängt",
      (lambda e: {**e, "schluessel": "k1-sess-0002", "daten": {**e["daten"], "session_uuid": "k1-sess-0002"}})(_e("session", SESSION)),
      ["E_BELEG_BINDUNG"])
    v("sig-alte-fassung", "Beleg ohne Marke und Zeit (Protokoll 3)",
      _e("session", SESSION, roh=lambda x: json.dumps({a: b for a, b in x.items() if a not in ("kanon", "signiert")},
                                                       sort_keys=True, ensure_ascii=False, separators=(",", ":"))),
      ["E_KANON_MARKE_FEHLT", "E_SIGNIERT_FEHLT"])
    v("beleg-fehlt", "Session ohne Beleg", _e("session", SESSION, beleg=False), ["E_BELEG_FEHLT"])
    v("loeschung", "Löschmarke mit Beleg", _e("loeschung_session", {"at": "2026-11-12T11:00:00Z"}, k="k1-sess-0001"))
    v("loeschung-unbekannt", "Löschmarke für unbekannten Eintrag (gültig, ohne Wirkung)",
      _e("loeschung_session", {"at": "2026-11-12T11:00:00Z"}, k="k1-gibt-es-nicht"))
    v("loeschung-gefaelscht", "Löschmarke vom Weiterreicher signiert", _e("loeschung_session", {"at": "2026-11-12T11:00:00Z"},
      k="k1-sess-0001", key=KEYS[FREMD]), ["E_SIGNATUR"])
    # AUFTRAG-2 (14.11.2026): Teilnahme an federationsweiten Events + Event-Paket
    tk = "gastgeber.test:12:42"
    v("gueltig-teilnahme", "Teilnahme mit Beleg", _e("teilnahme", TEILNAHME, k=tk))
    v("teilnahme-schluessel", "Schlüssel passt nicht zu Gastgeber/Event/Nutzer", _e("teilnahme", TEILNAHME, k="gastgeber.test:13:42"),
      ["E_BELEG_BINDUNG"])
    v("teilnahme-veraendert", "weitergereicht, Teilnahme unterwegs umgeschrieben (anderes Event)",
      (lambda e: (e["daten"].__setitem__("paket_hash", "b" * 64), e)[1])(_e("teilnahme", TEILNAHME, k=tk)), ["E_BELEG_ABWEICHUNG"])
    v("teilnahme-event-text", "Event-Nummer als Text", _e("teilnahme", {**TEILNAHME, "event": "12"}, k=tk), ["E_TYP"])
    v("loeschung-teilnahme", "Abmelden: Löschmarke mit Beleg", _e("loeschung_teilnahme", {"at": "2026-11-12T11:00:00Z"}, k=tk))
    v("loeschung-teilnahme-gefaelscht", "Abmelden vom Weiterreicher signiert",
      _e("loeschung_teilnahme", {"at": "2026-11-12T11:00:00Z"}, k=tk, key=KEYS[FREMD]), ["E_SIGNATUR"])
    v("loeschung-konto", "Kontolöschung mit Beleg der Heimat (reist seit AUFTRAG-3 auch über Relay)",
      _e("loeschung_konto", {"at": "2026-11-12T11:00:00Z"}, k="42"))
    v("loeschung-konto-gefaelscht", "Kontolöschung vom Weiterreicher signiert",
      _e("loeschung_konto", {"at": "2026-11-12T11:00:00Z"}, k="42", key=KEYS[FREMD]), ["E_SIGNATUR"])
    v("paket-gueltig", "Event-Paket signiert vom Gastgeber", _paket(), art="paket")
    v("paket-fremd-signiert", "Event-Paket vom Weiterreicher signiert", _paket(key=KEYS[FREMD]), ["E_SIGNATUR"], art="paket")
    v("paket-hash", "Teilnahmebedingungen nachträglich geändert, Hash alt", _paket(hash_falsch=True), ["E_BEDINGUNGEN_HASH"], art="paket")
    v("paket-nicht-kanonisch", "Paket über nicht kanonische Bytes signiert", _paket(roh=lambda x: json.dumps(x, sort_keys=True)),
      ["E_NICHT_KANONISCH"], art="paket")
    v("huelle-ohne-protokoll", "Antwort ohne Protokollversion", {"eintraege": []}, ["E_PROTOKOLL_FEHLT"], art="nachricht")
    v("huelle-gueltig", "Antwort mit Protokollversion", {"eintraege": [], "protokoll": 4, "format": "k1"}, art="nachricht")
    # Reihenfolge (Folgen): je Schritt die Zeit des Belegs und ob er gelten muss
    t = lambda m: f"2026-11-12T11:{m:02d}:00.000000Z"  # noqa: E731
    V.append({"id": "folge-wiederholung", "art": "folge", "text": "derselbe Eintrag zweimal: zweites Mal ohne Wirkung",
              "schritte": [{"art": "session", "signiert": t(1), "gilt": True}, {"art": "session", "signiert": t(1), "gilt": False}]})
    V.append({"id": "folge-loeschung-dann-alt", "art": "folge", "text": "Löschmarke, danach der alte Eintrag erneut (Wiederbelebung)",
              "schritte": [{"art": "session", "signiert": t(1), "gilt": True}, {"art": "loeschung_session", "signiert": t(2), "gilt": True},
                           {"art": "session", "signiert": t(1), "gilt": False}, {"art": "session", "signiert": t(3), "gilt": True}]})
    V.append({"id": "folge-reihenfolge", "art": "folge", "text": "falsche Reihenfolge: neuer vor altem",
              "schritte": [{"art": "session", "signiert": t(5), "gilt": True}, {"art": "session", "signiert": t(4), "gilt": False}]})
    V.append({"id": "folge-ohne-zeit-weitergereicht", "art": "folge", "weitergereicht": True,
              "text": "weitergereicht: Beleg ohne Zeit, nachdem ein datierter bekannt ist",
              "schritte": [{"art": "session", "signiert": t(1), "gilt": True}, {"art": "session", "signiert": None, "gilt": False}]})
    return V


def erzeugen() -> None:
    d = {"version": konform.FORMAT_VERSION, "jetzt": JETZT, "heimat": HEIMAT,
         "schluessel": {k: _pub(v) for k, v in KEYS.items()},
         "hinweis": "Testschluessel sind oeffentlich (Seed = sha256 fester Texte), nie fuer echte Knoten verwenden.",
         "vektoren": vektoren()}
    os.makedirs(os.path.dirname(DATEI), exist_ok=True)
    with open(DATEI, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{len(d['vektoren'])} Vektoren -> {os.path.relpath(DATEI)}")


def bewerten(vk: dict, datei: dict) -> dict:
    """Ergebnis der EIGENEN Pruefung fuer einen Vektor (dasselbe Format wie `erwartet`)."""
    jetzt = datetime.fromisoformat(datei["jetzt"].replace("Z", "+00:00"))
    if vk["art"] == "folge":
        alt, gilt = None, []
        for s in vk["schritte"]:
            neu = datetime.fromisoformat(s["signiert"].replace("Z", "+00:00")) if s["signiert"] else None
            g = konform.entscheiden(alt, neu, bool(vk.get("weitergereicht")))
            gilt.append(g)
            if g and neu is not None:
                alt = neu
        return {"gilt": gilt}
    if vk["art"] == "nachricht":
        return konform.nachricht(vk["eingabe"]).als_dict()
    if vk["art"] == "paket":
        pk = datei["schluessel"][vk.get("pruefschluessel") or datei["heimat"]]
        return konform.paket(vk["eingabe"], datei["heimat"], pk).als_dict()
    e = json.loads(vk["roh"]) if vk.get("roh") else vk["eingabe"]
    pk = datei["schluessel"][vk.get("pruefschluessel") or datei["heimat"]]
    return konform.eintrag(e, datei["heimat"], pk, jetzt, mit_beleg=not vk.get("ohne_beleg")).als_dict()


def pruefen_vektoren(pfad: str = DATEI) -> int:
    datei = json.load(open(pfad))
    falsch = 0
    for vk in datei["vektoren"]:
        r = bewerten(vk, datei)
        if vk["art"] == "folge":
            soll = [s["gilt"] for s in vk["schritte"]]
            ok = r["gilt"] == soll
        else:
            soll = vk["erwartet"]
            ok = (r["ok"], r["fehler"], r["warnungen"]) == (soll["ok"], soll["fehler"], soll["warnungen"])
        if not ok:
            falsch += 1
            print(f"FALSCH {vk['id']}: erwartet {soll}, bekommen {({k: r[k] for k in r if k != 'einzeln'})}")
    print(f"Vektoren {datei['version']}: {len(datei['vektoren']) - falsch}/{len(datei['vektoren'])} bestanden")
    return falsch


def konform_familie(art) -> str:
    return str(art or "").removeprefix("loeschung_")


def partner(instanz: str, limit: int = 1_000_000) -> int:
    """Ausgeben + Rundlauf: das Aenderungs-Log des Partners holen und jeden Eintrag pruefen (auf einem Knoten laufen).
    Liest das GANZE Log (13.11.2026: vorher nur die ersten 5000 Eintraege — bei node5 mit ~62 000 sah die Pruefung nur
    den alten Anfang und meldete laengst neu signierte Belege als falsch)."""
    from app.db import SessionLocal
    from app.federation import signatur
    from app.federation.modelle import FedPartner
    db = SessionLocal()
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    if p is None:
        print("kein Partner", instanz)
        return 2
    gesamt, fehler, warn, bsp = 0, Counter(), Counter(), {}
    # Gemeinsame Auswertung (27.11.2026): Fingerabdruck aus /fed/v1/info gegen den eigenen (app/federation/netzprofil.py)
    from app.federation import netzprofil
    try:
        import httpx
        fremd = (httpx.get((p.abruf_url or p.basis_url).rstrip("/") + "/fed/v1/info", timeout=10).json().get("auswertung") or {})
    except Exception:  # noqa: BLE001
        fremd = {}
    eigen = netzprofil.stand()
    if not fremd.get("fingerabdruck"):
        warn["W_AUSWERTUNG_UNBEKANNT"] += 1
        print("Auswertung: Partner meldet keinen Stand (aeltere Fassung?)")
    elif fremd["fingerabdruck"] != eigen["fingerabdruck"]:
        fehler["E_AUSWERTUNG_ANDERS"] += 1
        print(f"Auswertung ANDERS: hier {eigen['fingerabdruck']} {eigen['teile']} {eigen['profil']}")
        print(f"                   dort {fremd.get('fingerabdruck')} {fremd.get('teile')} {fremd.get('profil')}")
    else:
        print(f"Auswertung gleich: {eigen['fingerabdruck']}")
    since, huelle, letzte, seiten = 0, None, {}, 0
    while seiten < limit // 500:
        seiten += 1
        r = signatur.anfrage(p, "GET", f"/fed/v1/changes?since={since}&limit=500", timeout=60)
        if r.status_code != 200:
            print("HTTP", r.status_code)
            return 2
        if not signatur.antwort_pruefen(p, r):
            fehler["E_ANTWORT_SIGNATUR"] += 1
        j = r.json()
        huelle = huelle or konform.nachricht(j)
        eintraege = j.get("eintraege") or j.get("aenderungen") or []
        for e in eintraege:
            letzte[(konform_familie(e.get("art")), str(e.get("schluessel")))] = e   # das Log ist fortlaufend: es zaehlt der Stand
        since = int(j.get("bis") or j.get("cursor") or since)
        if not j.get("mehr") or not eintraege:
            break
    # Altbestand: Eintraege aus der Zeit vor Protokoll 4 (vor dem ersten Beleg mit Marke) — werden nicht neu ausgegeben,
    # solange sich nichts aendert (v. a. alte Loeschmarken). Getrennt gezaehlt, kein Durchfallen.
    erst_k1 = min((e.get("seq") or 0 for e in letzte.values()
                   if kanon.MARKE in str(((e.get("daten") or {}).get("beleg") or {}).get("inhalt", ""))), default=None)
    alt_codes = {"E_BELEG_FEHLT", "E_KANON_MARKE_FEHLT", "E_SIGNIERT_FEHLT"}
    altbestand = Counter()
    for e in letzte.values():
        b = konform.eintrag(e, p.instanz, p.schluessel)
        gesamt += 1
        for c, f in b.fehler:
            if c in alt_codes and erst_k1 is not None and (e.get("seq") or 0) < erst_k1:
                altbestand[c] += 1
                continue
            fehler[c] += 1
            bsp.setdefault(c, f"{e.get('art')}/{e.get('schluessel')} {f}")
        for c, _ in b.warnungen:
            warn[c] += 1
    for c, _ in huelle.fehler if huelle else []:
        fehler[c] += 1
    # AUFTRAG-2: Event-Pakete (Feld `paket` in /fed/v1/events) der eigenen Events des Partners
    r = signatur.anfrage(p, "GET", "/fed/v1/events", timeout=120)
    if r.status_code == 200:
        for ev in r.json().get("events") or []:
            if ev.get("paket") and (ev.get("gastgeber") or p.instanz) == p.instanz:
                gesamt += 1
                for c, f in konform.paket(ev["paket"], p.instanz, p.schluessel).fehler:
                    fehler[c] += 1
                    bsp.setdefault(c, f"paket/{ev.get('id')} {f}")
    print(f"{instanz}: {gesamt} aktuelle Eintraege geprueft (Format {konform.FORMAT_VERSION})")
    for c, n in fehler.most_common():
        print(f"  FEHLER  {c:24s} {n:5d}   z. B. {bsp.get(c, '')}")
    for c, n in warn.most_common():
        print(f"  Warnung {c:24s} {n:5d}")
    for c, n in altbestand.most_common():
        print(f"  Altbestand (vor Protokoll 4) {c:24s} {n:5d}")
    print("  BESTANDEN" if not fehler else "  NICHT BESTANDEN")
    return 0 if not fehler else 1


if __name__ == "__main__":
    a = sys.argv[1:] or ["vektoren"]
    if a[0] == "erzeugen":
        erzeugen()
    elif a[0] == "vektoren":
        sys.exit(1 if pruefen_vektoren() else 0)
    elif a[0] == "partner":
        sys.exit(partner(a[1]))
    else:
        print(__doc__)
