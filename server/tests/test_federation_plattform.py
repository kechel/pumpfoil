"""Plattform-Kennung (27.11.2026): Logo, Icon, Bezeichnung und Link der Heimat auf der Foiler-Seite ihrer Fahrer
bei Partnern — nur mit Schalter des Betreibers, signiert verteilt, Bilder per Hash geprueft und lokal kopiert."""
import base64
import hashlib
import io
import json
import secrets

import httpx
from fed_hilfe import PARTNER, _konto, _signiert, einspielen, fed  # noqa: F401  (Fixture)


def _png(farbe=(255, 0, 0), kante=300) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (kante, kante), farbe).save(b, "PNG")
    return b.getvalue()


def _einstellen(db, wert: dict):
    from app.federation.auftritt import InstEinstellung
    from app.federation.plattform import pruefen
    e = db.get(InstEinstellung, "plattform") or InstEinstellung(schluessel="plattform", wert_json="null")
    e.wert_json = json.dumps(pruefen(wert))
    db.add(e)
    db.commit()
    from app.federation import plattform
    plattform._STAND["t"] = 0.0


def _datei(name: str, roh: bytes) -> str:
    from app.config import get_settings
    d = get_settings().media_dir / "inst"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(roh)
    return f"/media/inst/{name}"


def test_pruefen_nimmt_nur_saubere_werte():
    from app.federation.plattform import pruefen
    d = pruefen({"bezeichnung": "X" * 80, "url": "javascript:alert(1)", "logo": "/media/inst/../geheim.png",
                 "icon": "/media/inst/plattform_icon-ab12.png", "zeigen": 1, "fremd": "weg"})
    assert d == {"bezeichnung": "X" * 60, "url": "", "zeigen": True, "werbung_alt": "", "icon": "/media/inst/plattform_icon-ab12.png"}


def test_heimat_gibt_nur_mit_schalter_und_nur_signiert_heraus(client, fed):
    db = fed["db"]
    icon = _datei(f"plattform_icon-{secrets.token_hex(4)}.png", _png())
    _einstellen(db, {"bezeichnung": "Testplattform", "url": "https://plattform.example", "icon": icon, "zeigen": False})
    assert client.get("/fed/v1/info").json()["plattform"] is None             # Schalter aus: nichts geht hinaus
    _einstellen(db, {"bezeichnung": "Testplattform", "url": "https://plattform.example", "icon": icon, "zeigen": True})
    stand = client.get("/fed/v1/info").json()["plattform"]
    assert stand and len(stand) == 16
    pfad = "/fed/v1/plattform"
    assert client.get(pfad).status_code == 403
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
    assert r.status_code == 200 and r.headers.get("Fed-Antwort-Signatur")
    d = r.json()["plattform"]
    assert d["stand"] == stand and d["bezeichnung"] == "Testplattform" and "logo" not in d
    assert d["icon"] == {"pfad": icon, "sha256": hashlib.sha256(_png()).hexdigest()}
    # Update: neues Bild -> neuer Stand
    icon2 = _datei(f"plattform_icon-{secrets.token_hex(4)}.png", _png((0, 0, 255)))
    _einstellen(db, {"bezeichnung": "Testplattform", "url": "https://plattform.example", "icon": icon2, "zeigen": True})
    assert client.get("/fed/v1/info").json()["plattform"] not in (None, stand)


def _antwort(key, inhalt: dict, nonce="n1") -> httpx.Response:
    """Signierte Antwort des Partners auf GET /fed/v1/plattform (wie signatur.antwort_signieren)."""
    from app.federation.signatur import _antwort_text
    body = json.dumps(inhalt).encode()
    sig = base64.b64encode(key.sign(_antwort_text("/fed/v1/plattform", nonce, body))).decode()
    req = httpx.Request("GET", "https://partner.test/fed/v1/plattform", headers={"Fed-Nonce": nonce})
    return httpx.Response(200, content=body, headers={"Fed-Antwort-Signatur": sig}, request=req)


def test_partner_holt_prueft_zeigt_und_vergisst(client, fed, monkeypatch):
    from app.federation import plattform, signatur
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.protokoll = 8
    db.commit()
    roh = _png((0, 200, 0))
    sha = hashlib.sha256(roh).hexdigest()
    inhalt = {"instanz": PARTNER, "plattform": {"bezeichnung": "Partnerplattform", "url": "https://partner.example",
                                               "icon": {"pfad": "/media/inst/plattform_icon-aa.png", "sha256": sha},
                                               "logo": {"pfad": "/media/inst/plattform_logo-bb.png", "sha256": "0" * 64},
                                               "stand": "abcdef0123456789"}}
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _antwort(key, inhalt))
    geholt = []
    monkeypatch.setattr(httpx, "get", lambda url, **k: geholt.append(url) or httpx.Response(200, content=roh))
    assert plattform.holen(db, p, "abcdef0123456789")
    a = plattform.anzeige(p)
    assert a["bezeichnung"] == "Partnerplattform" and a["url"] == "https://partner.example"
    assert a["icon"].startswith("/media/fed-plattform/") and a["logo"] is None   # Logo: Hash passt nicht -> verworfen
    assert json.loads(p.plattform_json)["stand"] == ""                           # unvollstaendig -> naechstes Mal erneut
    # Foiler-Seite eines Partner-Fahrers traegt die Kennung (auch fuer Nicht-Admins), die Instanz weiter nicht
    from app.federation.modelle import FedFremdNutzer
    einspielen(key, db, p, [{"art": "nutzer", "schluessel": "77", "daten": {"id": "77", "name": "Plattformfahrer"}}])
    db.commit()
    n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="77").one()
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: httpx.Response(404, request=httpx.Request("GET", "https://x")))
    _, h = _konto(client, "plattform-leser@example.org", "PlattformLeser")
    s = client.get(f"/api/fed/foiler/{n.id}", headers=h).json()
    assert s["plattform"]["bezeichnung"] == "Partnerplattform" and "heimat" not in s
    # Betreiber schaltet ab: Stand null -> vergessen
    assert plattform.holen(db, p, None) and plattform.anzeige(p) is None


def test_schaufenster_web_mass_verteilung_und_mesh(client, fed, monkeypatch):
    """Werbebild (01.12.2026): Upload auf 1600 px/WebP/<=1 MB ohne EXIF, reist in der Kennung, Partner legt Kopie ab,
    Mesh-Ansicht zeigt es je Knoten."""
    from PIL import Image
    from app.federation import plattform, signatur
    db, p, key = fed["db"], fed["partner"], fed["key"]
    # Web-Mass beim Upload
    b = io.BytesIO()
    exif = Image.Exif()
    exif[0x8825] = {2: (48.0, 1.0, 0.0)}                                  # GPS-Block
    Image.new("RGB", (3000, 4000), (10, 20, 30)).save(b, "JPEG", exif=exif.tobytes())
    w = plattform.werbung_web(b.getvalue())
    bild = Image.open(io.BytesIO(w))
    assert bild.format == "WEBP" and max(bild.size) == 1600 and len(w) <= plattform.WERBUNG_MAX
    assert not bild.getexif()
    q = Image.open(io.BytesIO(plattform.werbung_web(b.getvalue(), plattform.KANTEN["werbung_breit"])))
    assert max(q.size) == 1920                                             # Querformat (Desktop): 1920 px
    # Heimat: Werbebild + Beschreibung in der Kennung
    werbung = _datei(f"plattform_werbung-{secrets.token_hex(4)}.webp", w)
    _einstellen(db, {"bezeichnung": "Testplattform", "werbung": werbung, "werbung_alt": "Apps und Uhren", "zeigen": True})
    e = plattform.eigene(db)
    assert e["werbung"]["pfad"] == werbung and e["werbung_alt"] == "Apps und Uhren"
    # Partner holt und legt eine Kopie ab
    p.protokoll = 8
    db.commit()
    sha = hashlib.sha256(w).hexdigest()
    inhalt = {"instanz": PARTNER, "plattform": {"bezeichnung": "Partnerplattform", "werbung_alt": "Schaufenster",
                                               "werbung": {"pfad": "/media/inst/plattform_werbung-cc.webp", "sha256": sha},
                                               "stand": "0123456789abcdef"}}
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _antwort(key, inhalt))
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(200, content=w))
    assert plattform.holen(db, p, "0123456789abcdef")
    a = plattform.anzeige(p)
    assert a["werbung"].startswith("/media/fed-plattform/") and a["werbung_alt"] == "Schaufenster"
    # Mesh-Ansicht: Schaufenster je Knoten (eigener + Partner)
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: httpx.Response(404, request=httpx.Request("GET", "https://x")))
    from app.federation import api as fapi
    n = fapi._netz(db)
    k = {x["instanz"]: x for x in n["knoten"]}
    assert k[PARTNER]["plattform"]["werbung"] == a["werbung"]
    assert k[n["ich"]]["plattform"]["werbung"] == werbung


def test_unsignierte_antwort_wird_verworfen(fed, monkeypatch):
    from app.federation import plattform, signatur
    db, p = fed["db"], fed["partner"]
    body = json.dumps({"instanz": PARTNER, "plattform": {"bezeichnung": "Falsch", "stand": "1111111111111111"}}).encode()
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: httpx.Response(
        200, content=body, request=httpx.Request("GET", "https://partner.test/fed/v1/plattform")))
    assert not plattform.holen(db, p, "1111111111111111") and plattform.anzeige(p) is None


def test_relay_herkunft_zeigt_kennung(fed):
    """Federationsweit (27.11.2026): auch eine Relay-Herkunft zeigt ihre Kennung."""
    from app.federation.plattform import anzeige
    p = fed["partner"]
    p.plattform_json = json.dumps({"bezeichnung": "X", "stand": "1"})
    p.nur_relay = True
    assert anzeige(p)["bezeichnung"] == "X"


def test_kennung_reist_ueber_relay(client, fed, monkeypatch):
    """Heimat: EIN Beleg je Stand (Antwort /fed/v1/plattform = Relay-Log); direkter Partner reicht weiter; Relay-
    Herkunft bekommt Kennung + Bild (Hash geprueft); Rueckzug mit Beleg der Heimat; gefaelschter Beleg verworfen."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fed_hilfe import _pub_b64, eintrag
    from app.federation import events as fev, plattform, relay2, signatur
    from app.federation.modelle import FedPartner
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern-pl.test").delete()
    db.commit()
    # Heimat (wir): Kennung an -> genau ein Relay-Eintrag, gleicher Beleg wie in der Antwort
    icon = _datei(f"plattform_icon-{secrets.token_hex(4)}.png", _png((9, 9, 9)))
    _einstellen(db, {"bezeichnung": "Eigene", "url": "https://eigen.example", "icon": icon, "zeigen": True})
    assert plattform.relay_ausgeben(db) and not plattform.relay_ausgeben(db)
    pfad = "/fed/v1/plattform"
    j = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    eig = [e for e in relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"] if e["art"] == "plattform"]
    assert eig[-1]["daten"]["beleg"] == j["beleg"] and eig[-1]["daten"]["bezeichnung"] == "Eigene"
    _einstellen(db, {"bezeichnung": "Eigene", "url": "https://eigen.example", "icon": icon, "zeigen": False})
    assert plattform.relay_ausgeben(db)
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"][-1]["art"] == "loeschung_plattform"
    db.query(relay2.FedRelayLog).delete()
    db.commit()
    # direkter Partner: Antwort mit Beleg -> weitergereicht
    roh = _png((0, 0, 200))
    sha = hashlib.sha256(roh).hexdigest()
    kenn = {"bezeichnung": "Partner", "url": "https://partner.example",
            "icon": {"pfad": "/media/inst/plattform_icon-cc.png", "sha256": sha}, "stand": "0123456789abcdef"}
    b = eintrag(key, "plattform", "plattform", kenn)["daten"]["beleg"]
    p.protokoll = 8
    db.commit()
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _antwort(key, {"instanz": PARTNER, "plattform": kenn, "beleg": b}))
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(200, content=roh))
    assert plattform.holen(db, p, "0123456789abcdef")
    aus = relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]
    assert [(e["herkunft"], e["art"]) for e in aus] == [(PARTNER, "plattform")] and aus[0]["daten"]["beleg"] == b
    # Relay-Herkunft zwei Schritte weiter
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern-pl.test" else None)
    falsch = eintrag(key, "plattform", "plattform", {**kenn, "bezeichnung": "Falsch"}, heimat="fern-pl.test", herkunft=True)
    assert relay2.einspielen(db, [{**falsch, "daten": {**falsch["daten"], "netzweit": True}}]) == 0
    e = eintrag(fern, "plattform", "plattform", {**kenn, "bezeichnung": "Fernplattform"}, heimat="fern-pl.test", herkunft=True)
    assert relay2.einspielen(db, [{**e, "daten": {**e["daten"], "netzweit": True}}]) == 1
    r = db.query(FedPartner).filter_by(instanz="fern-pl.test").one()
    a = plattform.anzeige(r)
    assert r.nur_relay and a["bezeichnung"] == "Fernplattform" and a["icon"].startswith("/media/fed-plattform/")
    assert relay2.einspielen(db, [eintrag(fern, "loeschung_plattform", "plattform", heimat="fern-pl.test", herkunft=True)]) == 1
    db.refresh(r)
    assert plattform.anzeige(r) is None
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"][-1]["art"] == "loeschung_plattform"


def test_profilseite_einer_relay_herkunft(client, fed, monkeypatch):
    """Federationsweit (27.11.2026): Fahrer einer Relay-Herkunft haben eine Profilseite aus der lokalen Kopie (vorher
    404) — ohne Anfrage bei der Heimat, mit Plattform-Kennung, ohne Freundschaftsknopf."""
    from app.federation import signatur
    from app.federation.modelle import FedFremdNutzer, FedPartner
    db = fed["db"]
    r = db.query(FedPartner).filter_by(instanz="relay-profil.test").first() or FedPartner(
        instanz="relay-profil.test", basis_url="https://relay-profil.test", schluessel="x", aktiv=True, nur_relay=True,
        stufe_max=1, interaktionen=False)
    r.plattform_json = json.dumps({"bezeichnung": "Relayplattform", "stand": "1"})
    db.add(r)
    db.flush()
    n = FedFremdNutzer(partner_id=r.id, remote_id="5", display_name="Relayfahrer")
    db.add(n)
    db.commit()
    gefragt = []
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: gefragt.append(a) or None)
    _, h = _konto(client, "relay-profil@example.org", "RelayProfil")
    s = client.get(f"/api/fed/foiler/{n.id}", headers=h).json()
    assert s["name"] == "Relayfahrer" and s["plattform"]["bezeichnung"] == "Relayplattform" and s["weitergereicht"]
    assert not gefragt


def test_helle_fassungen_reisen_mit(client, fed):
    """03.12.2026: optionale helle Fassungen von Logo und Icon (logo_hell, icon_hell) — gleicher Weg wie Logo/Icon, mit
    Pruefsumme; ohne sie bleibt die Kennung wie bisher."""
    db = fed["db"]
    icon = _datei(f"plattform_icon-{secrets.token_hex(4)}.png", _png())
    hell = _datei(f"plattform_icon_hell-{secrets.token_hex(4)}.png", _png((240, 240, 240)))
    logo_hell = _datei(f"plattform_logo_hell-{secrets.token_hex(4)}.png", _png((250, 250, 250), 600))
    _einstellen(db, {"bezeichnung": "Hell", "icon": icon, "zeigen": True})
    ohne = client.get("/fed/v1/info").json()["plattform"]
    _einstellen(db, {"bezeichnung": "Hell", "icon": icon, "icon_hell": hell, "logo_hell": logo_hell, "zeigen": True})
    mit = client.get("/fed/v1/info").json()["plattform"]
    assert mit and mit != ohne
    pfad = "/fed/v1/plattform"
    d = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()["plattform"]
    assert d["icon_hell"] == {"pfad": hell, "sha256": hashlib.sha256(_png((240, 240, 240))).hexdigest()}
    assert d["logo_hell"]["pfad"] == logo_hell
