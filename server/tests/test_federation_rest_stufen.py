"""REST: Stufe 1 und 2 vollstaendig (01.12.2026, Jan: „die rest-api muss lvl1 und lvl2 vollstaendig abdecken").

Je Luecke aus dem Review vom 01.12.2026 (REST) ein Test: Texte, Zustimmungsstand und Stufen-Wahl,
Netz-Privatsphaere mit Knoten-Sperren, Altersangabe, Events (Liste, Ergebnis, Teilnahme inkl. Automatik), Session-Angaben
(Foil, Bildunterschrift, Ausruestung, Sportart), Einstellungen/Ansichten als Fahrer (auch kopflos), Plattform-Kennung,
Ereignis aenderung.session.
"""
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import test_federation_rest as _tfr
from test_federation_rest import BASIS, _AB2000, _rest_event, _s, _teilnahme_wert, rest  # noqa: F401

WEB = Path(__file__).resolve().parents[2] / "web" / "src" / "federation"


def _fahrer(client, h, eid, **extra):
    r = client.put(f"{BASIS}/fahrer/{eid}", headers=h, json={"name": f"Stufen {eid}", **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _reg(db, uid, art=None):
    from app.federation.register import FedEinwilligung
    db.expire_all()
    q = db.query(FedEinwilligung).filter_by(user_id=uid)
    if art:
        q = q.filter_by(art=art)
    return q.order_by(FedEinwilligung.id).all()


# ------------------------------------------------------------------ L7/D17: Texte
def _web_woerter(spr: str) -> dict[str, str]:
    """Federation-Woerterbuch des Webs (web/src/federation/i18n/<spr>.ts): reines JSON zwischen „= {" und „};"."""
    src = (WEB / "i18n" / f"{spr}.ts").read_text(encoding="utf-8")
    m = re.search(r"^const \w+(?:: [^=\n]+)? = (\{\n.*?\n\});$", src, re.S | re.M)
    assert m, spr
    return json.loads(m.group(1))


def test_texte_wie_im_web(client, rest):
    """Die REST-Texte sind wortgleich mit dem Web (Quelle: Federation-Woerterbuch, seit 06.12.2026; vorher transparenz.tsx
    u. a.) und kommen mit dem Namen dieses Knotens. Die Zuordnung der Woerterbuch-Schluessel zu den Web-Stellen pruefen die
    Komponenten selbst (tsc: FedKey)."""
    from app.federation import texte as T
    for spr in ("de", "en"):
        w = _web_woerter(spr)
        assert T.tx(spr, "consent.detailsNetzweit") == w["consent.detailsNetzweit"]
        assert T.tx(spr, "consent.teamNetz") == w["consent.teamNetz"] and "{jetzt}" in w["consent.teamNetz"]
        for n in (1, 2):
            assert T.tx(spr, f"consent.wahl{n}") == w[f"consent.wahl{n}"]
        for feld in ("ort", "uhrzeit", "puls"):
            for k in ("was", "lokal", "netzAus"):
                assert T.tx(spr, f"consent.netz.{feld}.{k}") == w[f"consent.netz.{feld}.{k}"]
        assert T.tx(spr, "consent.netz.puls.netzAn") == w["consent.netz.puls.netzAn"]
        # NetzweitText: Absaetze genau1–5, im Web mit **fett**, Instanz als {instanz}/{instanzDativ}
        for i in range(1, 6):
            web = w[f"consent.netzweit.genau{i}"].replace("**", "").replace("{instanzDativ}", "{instanz}")
            assert T.tx(spr, f"consent.netzweit.genau{i}", instanzDativ="{instanz}") == web, (spr, i)
        for k in ("titel", "text", "haken", "ohne", "ohnePartner"):
            assert T.tx(spr, f"consent.netzweit.{k}") == w[f"consent.netzweit.{k}"]
        # Event-Bausteine (feste Texte) wie FedEventTeilnahme.bausteinText
        for k in ("optIn", "daten", "veroeffKarte", "veroeff", "dauerhaft", "ergebnisBleibt", "automatisch",
                  "dauerhaftWartezeit", "automatischReferee"):            # -Wartezeit/-Referee: event-bausteine-3
            assert T.tx(spr, f"event.b.{k}") == w[f"event.b.{k}"], k
    # die Web-Stellen benutzen diese Schluessel (nicht mehr eigene Konstanten)
    nw = (WEB / "NetzweitWahl.tsx").read_text(encoding="utf-8")
    assert 'ft("consent.netzweit.haken")' in nw and 'ft("consent.netzweit.ohne")' in nw
    ab = (WEB / "FedGlobalAbfrage.tsx").read_text(encoding="utf-8")
    assert 'ft("consent.netzweit.titel")' in ab and 'ft("consent.netzweit.text")' in ab
    tr = (WEB / "transparenz.tsx").read_text(encoding="utf-8")
    assert all(f'ft("consent.netzweit.genau{i}", v)' in tr for i in range(1, 6)) and 'ft("consent.detailsNetzweit")' in tr
    ev = (WEB / "FedEventTeilnahme.tsx").read_text(encoding="utf-8")
    assert 'ft("event.b.daten")' in ev and 'ft("event.b.empfaengerNetz"' in ev
    # Endpunkt: Sprache, Instanz, Fassungen, Knoten-Sperren
    r = client.get(f"{BASIS}/texte?sprache=en", headers=rest["h"])
    assert r.status_code == 200
    t = r.json()
    assert t["sprache"] == "en" and "hier.test" in t["netzweit"]["genau"][1] and "{instanz" not in json.dumps(t)
    assert t["massgeblich"] == "de" and t["uebersetzung"] is False and "**" not in json.dumps(t)
    from app.federation.register import FASSUNGEN
    assert t["fassungen"] == FASSUNGEN and t["details_netzweit"]["fassung"] == FASSUNGEN["details_netzweit"]
    assert [f["feld"] for f in t["netz"]["felder"]] == ["ort", "uhrzeit", "puls"]
    assert all(f["knoten_gesperrt"] is False for f in t["netz"]["felder"])
    assert client.get(f"{BASIS}/texte", headers=rest["h"]).json()["sprache"] == "de"
    # 06.12.2026: Accept-Language ohne ?sprache=, ?sprache= gewinnt; Sprache ohne Datei -> Englisch mit Hinweis; alle auf einmal
    assert client.get(f"{BASIS}/texte", headers={**rest["h"], "Accept-Language": "en-GB,en;q=0.8"}).json()["sprache"] == "en"
    assert client.get(f"{BASIS}/texte?sprache=de", headers={**rest["h"], "Accept-Language": "en"}).json()["sprache"] == "de"
    fr = client.get(f"{BASIS}/texte?sprache=fr", headers=rest["h"]).json()
    from app.federation import texte as T
    if "fr" not in T.SPRACHEN:
        assert fr["sprache"] == "en" and fr["netzweit"]["haken"] == t["netzweit"]["haken"]
    assert fr["uebersetzung"] is True and fr["uebersetzung_hinweis"]
    alle = client.get(f"{BASIS}/texte?sprache=alle", headers=rest["h"]).json()
    assert set(alle["texte"]) == set(T.SPRACHEN) >= {"de", "en"} and alle["texte"]["en"]["netzweit"] == t["netzweit"]
    assert client.get(f"{BASIS}/texte").status_code == 401
    i = client.get(f"{BASIS}/info", headers=rest["h"]).json()
    assert i["netz_privat_knoten"] == {"ort": True, "uhrzeit": True, "puls": True} and i["stufen"] == [0, 1, 2]
    assert i["netz_privat_vorgabe"] == {"ort": True, "uhrzeit": True, "puls": False} and "13-15" in i["altersgruppen"]   # 01.12.2026: Puls aus


# ------------------------------------------------------------------ L16 + L6: Stufe, Zustimmungsstand, Netz-Privatsphaere
def test_stufe_zustimmung_und_netz_privat(client, rest, monkeypatch):
    from app.federation import netzprivat
    from app.federation.register import FASSUNGEN
    db, h = rest["db"], rest["h"]
    uid = _fahrer(client, h, "st-1")["fahrer_id"]
    z = client.get(f"{BASIS}/fahrer/st-1/zustimmung", headers=h).json()
    assert z["stufe"] == 0 and z["netzweit"]["an"] is False and z["netzweit"]["aktuelle_fassung"] == FASSUNGEN["netzweit"]
    assert z["netz_privat"]["fahrer"] == {"ort": True, "uhrzeit": True, "puls": False}     # Vorgabe: Puls aus (01.12.2026)
    assert client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h,
                      json={"stufe": 2, "textfassungen": {"netzweit": "netzweit-1"}}).status_code == 409
    assert client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h, json={"stufe": 3}).status_code == 422
    # Stufe 2 in einem Schritt, Puls als Einschraenkung des Fahrers
    r = client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h,
                   json={"stufe": 2, "zeitpunkt": "2026-12-01T09:00:00Z", "netz_privat": {"puls": False},
                         "textfassungen": {k: FASSUNGEN[k] for k in ("netzweit", "details_netzweit", "netz")}})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["stufe"] == 2 and f["netzweit"] is True and f["details_netzweit"] is True
    assert f["netz_privat"] == {"ort": True, "uhrzeit": True, "puls": False}
    assert f["zustimmung"]["details_netzweit"]["register"]["weg"] == "rest"
    netz = {e.art: e for e in _reg(db, uid) if e.art.startswith("netz:")}
    assert {a: e.wert for a, e in netz.items()} == {"netz:ort": "erteilt", "netz:uhrzeit": "erteilt", "netz:puls": "widerrufen",
                                                  "netz:fahrtbild": "erteilt"}   # vierter Haken (03.12.2026), Vorgabe an
    assert all('"beim_ja": true' in e.details_json and "Testplattform" in e.details_json for e in netz.values())
    # zurueck auf Stufe 1 (Details weg, Basis bleibt), dann 0 (Widerruf)
    f = client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h, json={"stufe": 1}).json()
    assert f["stufe"] == 1 and f["details_netzweit"] is False and f["netzweit"] is True
    f = client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h, json={"stufe": 0}).json()
    assert f["stufe"] == 0 and f["netzweit"] is False
    z = client.get(f"{BASIS}/fahrer/st-1/zustimmung", headers=h).json()
    assert z["netzweit"]["erneut_ab"] is not None                                        # 1-h-Sperre sichtbar
    assert client.put(f"{BASIS}/fahrer/st-1/stufe", headers=h, json={"stufe": 1}).status_code == 429
    # Netz-Privatsphaere einzeln + Sperre des Knotens
    r = client.put(f"{BASIS}/fahrer/st-1/netz-privat", headers=h, json={"puls": True, "textfassung": FASSUNGEN["netz"]})
    assert r.status_code == 200 and r.json()["puls"] is True and r.json()["wirksam"]["puls"] is True
    assert client.put(f"{BASIS}/fahrer/st-1/netz-privat", headers=h, json={"textfassung": "netz-1"}).status_code == 409
    monkeypatch.setattr(netzprivat, "knoten", lambda db=None: {"ort": True, "uhrzeit": False, "puls": True})
    g = client.get(f"{BASIS}/fahrer/st-1/netz-privat", headers=h).json()
    assert g["knoten"]["uhrzeit"] is False and g["uhrzeit"] is True and g["wirksam"]["uhrzeit"] is False
    r = client.put(f"{BASIS}/fahrer/st-1/netz-privat", headers=h, json={"uhrzeit": True})
    assert r.status_code == 409 and r.json()["detail"] == "knoten_gesperrt:uhrzeit"
    r = client.post(f"{BASIS}/fahrer/st-1/einwilligung", headers=h, json={"art": "netz:uhrzeit", "wert": "erteilt"})
    assert r.status_code == 409
    assert client.put(f"{BASIS}/fahrer/st-1/netz-privat", headers=h, json={"ort": False}).json()["ort"] is False
    assert client.get(f"{BASIS}/info", headers=h).json()["netz_privat_knoten"]["uhrzeit"] is False
    assert client.get(f"{BASIS}/texte", headers=h).json()["netz"]["felder"][1]["knoten_gesperrt"] is True
    # erstes Ja eines neuen Fahrers bei gesperrter Uhrzeit: als aus festgehalten (wie der Web-Dialog)
    uid2 = _fahrer(client, h, "st-2")["fahrer_id"]
    r = client.post(f"{BASIS}/fahrer/st-2/einwilligung", headers=h,
                    json={"art": "netzweit", "wert": "erteilt", "netz_privat": {"ort": False}})
    # 01.12.2026 (Punkt 11): Erst-Ja ohne ausdrueckliches `puls` -> Puls aus (Art. 9 DSGVO), im Register „widerrufen"
    assert r.status_code == 200 and r.json()["netz_privat_fahrer"] == {"ort": False, "uhrzeit": False, "puls": False}
    e = {x.art: x for x in _reg(db, uid2) if x.art.startswith("netz:")}
    assert e["netz:uhrzeit"].wert == "widerrufen" and '"knoten_gesperrt": true' in e["netz:uhrzeit"].details_json
    assert e["netz:puls"].wert == "widerrufen"
    uid3 = _fahrer(client, h, "st-3")["fahrer_id"]                     # ausdruecklich angehakt -> erteilt
    r = client.post(f"{BASIS}/fahrer/st-3/einwilligung", headers=h,
                    json={"art": "netzweit", "wert": "erteilt", "netz_privat": {"puls": True}})
    assert r.status_code == 200 and r.json()["netz_privat_fahrer"]["puls"] is True
    assert {x.art: x for x in _reg(db, uid3) if x.art.startswith("netz:")}["netz:puls"].wert == "erteilt"
    assert client.get(f"{BASIS}/fahrer/gibtsnicht/zustimmung", headers=h).status_code == 404
    assert client.get(f"{BASIS}/fahrer/st-1/zustimmung", headers=rest["h2"]).status_code == 404


# ------------------------------------------------------------------ L9: Altersangabe
def test_altersgruppe_jugendsperre(client, rest):
    h = rest["h"]
    f = _fahrer(client, h, "jung-1")
    assert f["unter_16"] is False and f["altersgruppe"] is None              # ohne Angabe: wie bisher
    assert client.put(f"{BASIS}/fahrer/jung-1", headers=h, json={"name": "Stufen jung-1", "altersgruppe": "12"}).status_code == 400
    f = _fahrer(client, h, "jung-1", altersgruppe="13-15")
    assert f["unter_16"] is True and f["altersgruppe"] == "13-15"
    for body in ({"art": "netzweit", "wert": "erteilt"}, {"art": "details_netzweit", "wert": "erteilt"}):
        r = client.post(f"{BASIS}/fahrer/jung-1/einwilligung", headers=h, json=body)
        assert r.status_code == 403, body
    assert client.put(f"{BASIS}/fahrer/jung-1/stufe", headers=h, json={"stufe": 1}).status_code == 403
    assert client.put(f"{BASIS}/fahrer/jung-1/netz-privat", headers=h, json={"puls": True}).status_code == 403
    assert client.get(f"{BASIS}/fahrer/jung-1/zustimmung", headers=h).json()["unter_16"] is True
    f = _fahrer(client, h, "jung-1", altersgruppe="16-17")
    assert f["unter_16"] is False
    assert client.put(f"{BASIS}/fahrer/jung-1/stufe", headers=h, json={"stufe": 1}).json()["stufe"] == 1
    # unter 13: zusaetzlich ohne Social-Funktionen (wie die Alters-Abfrage der Apps)
    from app import models
    f = _fahrer(client, h, "jung-1", altersgruppe="under13")
    u = rest["db"].get(models.User, f["fahrer_id"])
    rest["db"].refresh(u)
    assert f["unter_16"] is True and u.social_allowed is False
    assert _fahrer(client, h, "jung-1", altersgruppe="")["altersgruppe"] is None


# ------------------------------------------------------------------ L4/L5: Events
def test_events_liste_ergebnis_teilnahme(client, rest, monkeypatch):
    from app.federation.register import FASSUNGEN
    db, h = rest["db"], rest["h"]
    e = _rest_event(client, db, monkeypatch, f"ev-{secrets.token_hex(3)}@example.org")
    r = client.get(f"{BASIS}/events?status=laufend", headers=h)
    assert r.status_code == 200, r.text
    k = next(x for x in r.json()["events"] if x["event_id"] == e.id)
    assert k["gastgeber"] == "hier.test" and k["fed_weit"] is True and k["status"] == "laeuft"
    assert e.id not in [x["event_id"] for x in client.get(f"{BASIS}/events?status=kommend", headers=h).json()["events"]]
    assert client.get(f"{BASIS}/events?status=quatsch", headers=h).status_code == 400
    r = client.get(f"{BASIS}/events/hier.test/{e.id}", headers=h)
    assert r.status_code == 200 and r.json()["gastgeber"] == "hier.test" and "tafeln" in r.json()
    assert client.get(f"{BASIS}/events/hier.test/{e.id}", headers={**h, "If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get(f"{BASIS}/events/hier.test/99999999", headers=h).status_code == 404
    assert client.get(f"{BASIS}/events/fremd.test/1", headers=h).status_code == 404
    # Stufe 1: einzeln beitreten (mit Hash), absagen
    uid = _fahrer(client, h, "ev-1")["fahrer_id"]
    client.put(f"{BASIS}/fahrer/ev-1/stufe", headers=h, json={"stufe": 1})
    st = client.get(f"{BASIS}/fahrer/ev-1/events/hier.test/{e.id}", headers=h).json()
    assert st["fed_weit"] is True and st["teilnahme"] is None and st["automatisch"] is False and st["hash"]
    assert st["bausteine"] and all(b["text"] for b in st["bausteine"])
    assert any("Du nimmst nur teil" in b["text"] for b in st["bausteine"])
    assert any(s["event_id"] == e.id for s in client.get(f"{BASIS}/fahrer/ev-1/events", headers=h).json()["events"])
    pfad = f"{BASIS}/fahrer/ev-1/events/hier.test/{e.id}"
    assert client.put(pfad, headers=h, json={"an": True}).status_code == 400                      # ohne Hash
    assert client.put(pfad, headers=h, json={"an": True, "hash": "alt"}).json()["detail"] == "bedingungen_geaendert"
    assert client.put(pfad, headers=h, json={"an": True, "hash": st["hash"], "textfassung": "event-1"}).status_code == 409
    r = client.put(pfad, headers=h, json={"an": True, "hash": st["hash"], "textfassung": FASSUNGEN["event"],
                                          "zeitpunkt": "2026-12-01T10:00:00Z"})
    assert r.status_code == 200 and r.json()["teilnahme"] == "an", r.text
    reg = _reg(db, uid, f"event:hier.test:{e.id}")[-1]
    assert reg.weg == "rest" and reg.wert == "erteilt" and "Testplattform" in reg.details_json
    assert client.put(pfad, headers=h, json={"an": False}).json()["teilnahme"] == "ab"
    assert _teilnahme_wert(db, uid, e.id) == "ab"
    # Stufe 2: automatisch dabei, Absage haftet
    from app.federation import fedweit
    uid2 = _fahrer(client, h, "ev-2")["fahrer_id"]
    client.put(f"{BASIS}/fahrer/ev-2/stufe", headers=h, json={"stufe": 2})
    st = client.get(f"{BASIS}/fahrer/ev-2/events/hier.test/{e.id}", headers=h).json()
    assert st["teilnahme"] == "an" and st["automatisch"] is True and st["auto_eingetragen"] is True
    z = client.get(f"{BASIS}/fahrer/ev-2/zustimmung", headers=h).json()
    assert z["events"]["automatisch"] >= 1 and z["events"]["automatisch_neue"] is True
    r = client.put(f"{BASIS}/fahrer/ev-2/events/hier.test/{e.id}", headers=h, json={"an": False})
    assert r.status_code == 200 and r.json()["teilnahme"] == "ab"
    fedweit.auto_teilnahmen(db, nur={uid2})
    assert _teilnahme_wert(db, uid2, e.id) == "ab"
    assert client.put(f"{BASIS}/fahrer/ev-2/events/hier.test/99999999", headers=h, json={"an": False}).status_code == 404
    assert client.get(f"{BASIS}/fahrer/ev-2/events", headers=rest["h2"]).status_code == 404


# ------------------------------------------------------------------ L1–L3: Session-Angaben
def test_session_foil_caption_ausruestung_sportart(client, rest):
    from app import models
    db, h = rest["db"], rest["h"]
    _fahrer(client, h, "ses-1")
    # eigener Ort (nicht der von test_federation_rest.gpx): sonst entsteht dort ein Spot, und test_upload_auswertung_netz
    # (erwartet „ohne Spot") haengt von der Reihenfolge ab
    daten = _tfr.gpx(datetime.now(timezone.utc) - timedelta(hours=7)).replace(b'lat="54.', b'lat="47.').replace(b'lon="10.', b'lon="9.')
    s = _s(client.post(f"{BASIS}/fahrer/ses-1/sessions", headers=h, data={"warten": "60"},
                       files={"datei": ("fahrt.gpx", daten, "application/gpx+xml")}))
    foil = db.query(models.Foil).first()
    if foil is None:
        foil = models.Foil(brand="Testmarke", model="Testflügel", size="1000", span_cm=80, area_cm2=1000)
        db.add(foil); db.commit()
    assert any(f["id"] == foil.id for f in client.get(f"{BASIS}/foils?ids={foil.id}", headers=h).json())
    r = client.post(f"{BASIS}/fahrer/ses-1/ausruestung", headers=h, json={"typ": "rumpf", "name": "Carbon-Rumpf 65"})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    bid = client.post(f"{BASIS}/fahrer/ses-1/bretter", headers=h, json={"name": "Testbrett", "volume_l": 30}).json()["id"]
    l = client.get(f"{BASIS}/fahrer/ses-1/ausruestung", headers=h).json()
    assert [x["id"] for x in l["eintraege"]] == [aid] and "rumpf" in [x["id"] for x in l["typen"]]
    r = client.patch(f"{BASIS}/sessions/{s['id']}", headers=h,
                     json={"caption": "Morgenrunde", "foil_id": foil.id, "board_id": bid, "ausruestung_ids": [aid]})
    assert r.status_code == 200, r.text
    m = r.json()["meta"]
    assert m["caption"] == "Morgenrunde" and m["foil_id"] == foil.id and m["board_id"] == bid and m["ausruestung_ids"] == [aid]
    netz = r.json()["netz"]
    assert netz["caption"] == "Morgenrunde" and netz["foil"]["marke"] == foil.brand          # reist in Stufe 1 mit
    d = client.get(f"{BASIS}/sessions/{s['id']}/details", headers=h).json()
    assert "ausruestung" not in d and "fotos" in d          # D10: wie der Stufe-2-Block (seit 01.12.2026 ohne Ausruestung)
    assert client.patch(f"{BASIS}/sessions/{s['id']}", headers=h, json={"caption": "x" * 31}).status_code == 400
    assert client.patch(f"{BASIS}/sessions/{s['id']}", headers=h, json={"ausruestung_ids": [999999999]}).status_code == 400
    # Sportart korrigieren (wie im Web), PUT-Alias, nur eigene Sessions
    r = client.put(f"{BASIS}/sessions/{s['id']}", headers=h, json={"sport": "wingfoil"})
    assert r.status_code == 200 and r.json()["sport"] == "wingfoil" and r.json()["meta"]["sport_quelle"] == "owner"
    assert r.json()["meta"]["caption"] == "Morgenrunde"                                     # unberuehrt
    assert client.patch(f"{BASIS}/sessions/{s['id']}", headers=rest["h2"], json={"caption": "y"}).status_code == 404
    assert client.patch(f"{BASIS}/sessions/{s['id']}", headers=h, json={"foil_id": None}).json()["meta"]["foil_id"] is None
    assert client.delete(f"{BASIS}/fahrer/ses-1/ausruestung/{aid}", headers=h).status_code in (200, 204)


# ------------------------------------------------------------------ L10/L12/L13: als Fahrer, auch kopflos
def test_einstellungen_ansichten_avatar_kopflos(client, rest, monkeypatch):
    import io
    from PIL import Image
    monkeypatch.setenv("FED_HEADLESS", "1")
    h = rest["h"]
    _fahrer(client, h, "an-1")
    r = client.put(f"{BASIS}/fahrer/an-1/einstellungen", headers=h, json={"hide_time": True, "hide_location": True})
    assert r.status_code == 200, r.text
    e = client.get(f"{BASIS}/fahrer/an-1/einstellungen", headers=h).json()
    assert e["hide_time"] is True and e["hide_location"] is True
    for pfad in ("feed", "spots", "spot-karte", "performance"):
        r = client.get(f"{BASIS}/fahrer/an-1/{pfad}", headers=h)
        assert r.status_code < 500 and r.status_code != 401, (pfad, r.status_code, r.text[:200])
    assert client.get(f"{BASIS}/fahrer/an-1/feed?limit=5", headers=h).status_code == 200
    assert client.get(f"{BASIS}/fahrer/an-1/netz/foiler/999999999", headers=h).status_code == 404
    assert client.get(f"{BASIS}/fahrer/an-1/netz/sessions/gibtsnicht", headers=h).status_code == 404
    assert client.get(f"{BASIS}/fahrer/an-1/netz/spot?name=Nirgendwo", headers=h).status_code == 404
    uid = client.get(f"{BASIS}/fahrer/an-1", headers=h).json()["fahrer_id"]
    assert client.get(f"{BASIS}/fahrer/an-1/foiler/{uid}", headers=h).status_code < 500
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (34, 211, 238)).save(buf, "PNG")
    r = client.post(f"{BASIS}/fahrer/an-1/avatar", headers=h, files={"file": ("a.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200 and r.json()["avatar_url"], r.text
    assert client.get(f"{BASIS}/fahrer/an-1/einstellungen", headers=rest["h2"]).status_code == 404
    # von aussen bleiben die Web-Routen auf dem kopflosen Knoten zu
    from app.security import create_access_token
    assert client.get("/api/settings", headers={"Authorization": f"Bearer {create_access_token(uid)}"}).status_code == 401


# ------------------------------------------------------------------ L11: Plattform-Kennung
def test_plattformen(client, rest):
    from app.federation.modelle import FedPartner
    db = rest["db"]
    p = db.query(FedPartner).filter_by(instanz="plattform.test").first()
    if p is None:
        p = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="plattform.test", basis_url="https://plattform.test",
                       schluessel="z" * 44, stufe_max=1)
        db.add(p)
    p.aktiv = True
    p.plattform_json = json.dumps({"bezeichnung": "Testplattform App", "url": "https://app.example.org",
                                   "logo": "/media/fed-plattform/l.webp", "icon": "/media/fed-plattform/i.webp",
                                   "werbung": "/media/fed-plattform/w.webp", "werbung_breit": "/media/fed-plattform/wb.webp",
                                   "werbung_alt": "Unsere App"})
    db.commit()
    r = client.get(f"{BASIS}/netz/plattformen", headers=rest["h"])
    assert r.status_code == 200
    x = next(e for e in r.json() if e["instanz"] == "plattform.test")
    assert x["bezeichnung"] == "Testplattform App" and x["werbung_alt"] == "Unsere App" and x["eigener"] is False
    assert x["werbung_breit"].startswith("http") and x["werbung_breit"].endswith("/media/fed-plattform/wb.webp")
    p.plattform_json = None
    db.commit()
    assert all(e["instanz"] != "plattform.test" for e in client.get(f"{BASIS}/netz/plattformen", headers=rest["h"]).json())


# ------------------------------------------------------------------ L14: aenderung.session
def test_aenderung_session_ereignis(client, rest):
    from app.federation import ereignisse as E, kennung, stufe1
    from app.federation.modelle import FedFremdSession, FedPartner
    E._ANBIETER_DA[0] = 0.0
    db = rest["db"]
    p = db.query(FedPartner).filter_by(instanz="ae.test").first()
    if p is None:
        p = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="ae.test", basis_url="https://ae.test",
                       schluessel="w" * 44, stufe_max=1)
        db.add(p); db.commit()
    k = "k" + secrets.token_hex(13) + kennung._heimat_teil("ae.test")
    assert kennung.gehoert(k, "ae.test")
    start = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    d = {"nutzer": "5", "start": start, "sport": "pumpfoil", "ort": "Kiel", "spot": "3", "num_runs": 4}
    stand = client.get(f"{BASIS}/ereignisse?since=0&limit=500", headers=rest["h"]).json()["bis"]
    stufe1._session(db, p, k, dict(d)); db.commit()
    stufe1._session(db, p, k, dict(d)); db.commit()                       # gleich: kein Ereignis
    stufe1._session(db, p, k, {**d, "ort": None, "spot": None}); db.commit()
    ev = [e for e in client.get(f"{BASIS}/ereignisse?since={stand}&limit=500", headers=rest["h"]).json()["ereignisse"]
          if e["art"] == "aenderung.session"]
    assert len(ev) == 1 and ev[0]["session_uuid"] == k and ev[0]["heimat"] == "ae.test" and ev[0]["felder"] == ["ort", "spot"]
    db.query(FedFremdSession).filter_by(session_uuid=k).delete(); db.commit()


# ------------------------------------------------------------------ Doku
def test_doku_nennt_alle_neuen_endpunkte(client, rest):
    from app.federation import rest_stufen
    t = client.get(f"{BASIS}/doku.md", headers=rest["h"]).text
    for route in rest_stufen.router.routes:
        pfad = route.path.split("{")[0].rstrip("/")
        assert pfad in t, f"{route.path} fehlt in rest_doku.md"
    for wort in ("aenderung.session", "knoten_gesperrt", "altersgruppe", "netz_privat", "bausteine", "werbung_breit"):
        assert wort in t, wort
