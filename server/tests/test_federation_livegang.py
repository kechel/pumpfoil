"""Livegang-Vorbereitung (02.12.2026, Livegang-Schritte 1–3, Review C 11/19).

1 FED_ABFRAGE: Vorgabe aus (kein Login-Dialog; Performance-Board weiter nur mit Ja), 1 = Login-Dialog · 2 „verbunden" aus der
Partnerliste (Hinweis „noch kein Server verbunden") · 3 Text wortgleich Web/Server, Fassung hochgezaehlt ·
4 „Wo liegen meine Daten" mit „zuletzt uebertragen" · 5 Impressum: eingebaut ohne Federation bzw. mit
FED_IMPRESSUM_EINGEBAUT=1, sonst das des Instanz-Auftritts."""
import re
from pathlib import Path

from fed_hilfe import _konto, _signiert, fed, fk  # noqa: F401

WEB = Path(__file__).resolve().parents[2] / "web" / "src" / "federation"


# ------------------------------------------------------------------ 1 FED_ABFRAGE
def test_abfrage_vorgabe_aus_und_schalter(client, fed, monkeypatch):  # noqa: F811
    _, h = _konto(client, "lg-abfrage@example.org", "LgAbfrage")
    monkeypatch.delenv("FED_ABFRAGE", raising=False)
    g = client.get("/api/fed/global", headers=h).json()
    assert g["abfrage"] is False and g["fed_global"] is None        # noch nicht entschieden — trotzdem kein Dialog
    monkeypatch.setenv("FED_ABFRAGE", "0")
    assert client.get("/api/fed/global", headers=h).json()["abfrage"] is False
    monkeypatch.setenv("FED_ABFRAGE", "1")
    assert client.get("/api/fed/global", headers=h).json()["abfrage"] is True
    # selbst zustimmen geht in beiden Faellen (Einstellungen › Federation)
    monkeypatch.setenv("FED_ABFRAGE", "0")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    assert client.get("/api/fed/global", headers=h).json()["fed_global"] is True


def test_abfrage_im_web_login_dialog_und_performance_tor():
    """Der Schalter steuert nur den Login-Dialog; die Board-Sperre gilt immer ohne Stufe-1-Ja (Jan 02.12.2026)."""
    abfrage = (WEB / "FedGlobalAbfrage.tsx").read_text(encoding="utf-8")
    assert "stand.abfrage !== true) return null" in abfrage          # fehlt das Feld: kein Dialog (06.12.2026)
    tor = (WEB / "FedPerformanceTor.tsx").read_text(encoding="utf-8")
    # Board-Sperre unabhaengig von FED_ABFRAGE (Jan 02.12.2026): nur mit Stufe-1-Ja, egal ob Partner verbunden sind
    # 19.12.2026: dazu FED_PERFORMANCE_TOR — false oeffnet das Board ohne Ja; fehlt das Feld, bleibt das Tor
    assert "if (s.gast || s.fed_global === true || s.performance_tor === false) return <>{children}</>;" in tor
    assert "abfrage" not in tor.split("function Tor")[1]


def test_performance_tor_schalter(client, fed, monkeypatch):  # noqa: F811
    """FED_PERFORMANCE_TOR: Vorgabe 1 (Board nur mit Ja), 0 = Board ohne Zustimmung (Jan 19.12.2026)."""
    _, h = _konto(client, "lg-perftor@example.org", "LgPerfTor")
    monkeypatch.delenv("FED_PERFORMANCE_TOR", raising=False)
    assert client.get("/api/fed/global", headers=h).json()["performance_tor"] is True
    monkeypatch.setenv("FED_PERFORMANCE_TOR", "0")
    assert client.get("/api/fed/global", headers=h).json()["performance_tor"] is False
    monkeypatch.setenv("FED_PERFORMANCE_TOR", "1")
    assert client.get("/api/fed/global", headers=h).json()["performance_tor"] is True


def test_performance_board_ohne_ja_offen(client, fed, monkeypatch):  # noqa: F811
    """FED_ABFRAGE=0 meldet abfrage=false (nur fuer den Login-Dialog)."""
    monkeypatch.setenv("FED_ABFRAGE", "0")
    _, h = _konto(client, "lg-board@example.org", "LgBoard")
    r = client.get("/api/fed/global", headers=h).json()
    assert r["fed_global"] is None and r["abfrage"] is False


# ------------------------------------------------------------------ 2 verbunden
def test_verbunden_aus_partnerliste(client, fed):  # noqa: F811
    db, p = fed["db"], fed["partner"]
    _, h = _konto(client, "lg-verb@example.org", "LgVerb")
    assert client.get("/api/fed/global", headers=h).json()["verbunden"] == ["partner.test"]
    p.eigener_betreiber = True            # gleicher Betreiber (Hot Swap) ist kein Empfaenger im Sinne der Einwilligung
    db.commit()
    assert client.get("/api/fed/global", headers=h).json()["verbunden"] == []
    p.eigener_betreiber, p.aktiv = False, False
    db.commit()
    assert client.get("/api/fed/global", headers=h).json()["verbunden"] == []
    p.aktiv, p.nur_relay = True, True     # Relay-Herkunft: wir sprechen sie nie direkt an
    db.commit()
    assert client.get("/api/fed/global", headers=h).json()["verbunden"] == []


# ------------------------------------------------------------------ 3 Text wortgleich, Fassung
def test_ohne_partner_text_wie_im_web_und_fassung():
    import json
    import re
    from app.federation import texte
    from app.federation.register import FASSUNGEN
    src = (WEB / "transparenz.tsx").read_text(encoding="utf-8")
    for spr in ("de", "en"):      # seit 06.12.2026 im Federation-Woerterbuch (i18n/<sprache>.ts)
        w = (WEB / "i18n" / f"{spr}.ts").read_text(encoding="utf-8")
        web = json.loads(re.search(r"^const \w+(?:: [^=\n]+)? = (\{\n.*?\n\});$", w, re.S | re.M).group(1))
        assert web["consent.netzweit.ohnePartner"] == texte.tx(spr, "consent.netzweit.ohnePartner")
        assert "Bescheid" not in web["consent.netzweit.ohnePartner"]
    assert FASSUNGEN["netzweit"] == "netzweit-16" and 'netzweit: "netzweit-16"' in src
    assert 'ft("consent.netzweit.ohnePartner")' in (WEB / "NetzweitWahl.tsx").read_text(encoding="utf-8")
    assert texte.alle("hier.test", "en")["netzweit"]["ohne_partner"] == texte.tx("en", "consent.netzweit.ohnePartner")
    # kein fester Partnername im Hinweis
    de = texte.tx("de", "consent.netzweit.ohnePartner")
    assert "{" not in de and ".org" not in de


# ------------------------------------------------------------------ 4 Wo liegen meine Daten
def test_meine_daten_zuletzt_uebertragen_und_wartet(client, fed, monkeypatch):  # noqa: F811
    from app.federation import ausgabe, stufe1
    uid, h = _konto(client, "lg-daten@example.org", "LgDaten")
    u = fk(uid)
    stand = {"s": ({"lg-uuid-1": {"session_uuid": "lg-uuid-1", "nutzer": u, "foiling_distance_m": 900},
                    "lg-uuid-2": {"session_uuid": "lg-uuid-2", "nutzer": u, "foiling_distance_m": 400}},
                   {u: {"id": u, "name": "LgDaten"}})}
    monkeypatch.setattr(stufe1, "aktueller_stand", lambda db, nur=None, **kw: stand["s"])
    monkeypatch.setattr(ausgabe, "_voll_noetig", lambda db_: True)
    for f in ("namen_stand", "konten_stand", "spots_stand", "teams_stand", "spotnotizen_stand"):
        monkeypatch.setattr(stufe1, f, lambda db: {})

    ausgabe.aktualisieren(fed["db"])
    d = client.get("/api/fed/meine-daten", headers=h).json()
    p = d["partner"][0]
    assert p["instanz"] == "partner.test" and p["zuletzt"] is None and p["sessions"] == 0 and not p["profil"]
    assert p["wartet"] == 3                                         # Nutzer + 2 Sessions, noch nicht abgeholt

    pfad = "/fed/v1/changes?since=0&limit=500"
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    d = client.get("/api/fed/meine-daten", headers=h).json()
    p = d["partner"][0]
    assert p["profil"] is True and p["sessions"] == 2 and p["wartet"] == 0 and p["zuletzt"]
    assert p["quittiert_bis_aktuell"] is False                      # erst die naechste Abfrage quittiert

    # Aenderung, noch nicht abgeholt: liegt weiter dort (alte Fassung), eine wartet
    stand["s"] = ({"lg-uuid-1": {"session_uuid": "lg-uuid-1", "nutzer": u, "foiling_distance_m": 950},
                   "lg-uuid-2": {"session_uuid": "lg-uuid-2", "nutzer": u, "foiling_distance_m": 400}},
                  {u: {"id": u, "name": "LgDaten"}})
    ausgabe.aktualisieren(fed["db"])
    p = client.get("/api/fed/meine-daten", headers=h).json()["partner"][0]
    assert p["sessions"] == 2 and p["wartet"] == 1

    p2 = f"/fed/v1/changes?since={r['bis']}&limit=500"
    r2 = client.get(p2, headers=_signiert(fed["key"], "GET", p2)).json()
    p = client.get("/api/fed/meine-daten", headers=h).json()["partner"][0]
    assert p["wartet"] == 0 and p["quittiert_bis_aktuell"] is False and p["sessions"] == 2
    p3 = f"/fed/v1/changes?since={r2['bis']}&limit=500"            # naechste Abfrage quittiert die Aenderung
    client.get(p3, headers=_signiert(fed["key"], "GET", p3))
    assert client.get("/api/fed/meine-daten", headers=h).json()["partner"][0]["quittiert_bis_aktuell"] is True


def test_meine_daten_andere_nutzer_zaehlen_nicht(client, fed):  # noqa: F811
    _, h = _konto(client, "lg-leer@example.org", "LgLeer")
    d = client.get("/api/fed/meine-daten", headers=h).json()
    assert d["gast"] is False and d["stufe"] == 0 and d["weitere"] == []
    assert [(p["instanz"], p["sessions"], p["profil"], p["zuletzt"]) for p in d["partner"]] == [("partner.test", 0, False, None)]


# ------------------------------------------------------------------ 5 Impressum eingebaut
def test_impressum_eingebaut_ohne_federation_und_auf_pumpfoil_org(client, monkeypatch):
    monkeypatch.delenv("FED_INSTANZ", raising=False)
    monkeypatch.delenv("FED_IMPRESSUM_EINGEBAUT", raising=False)
    assert client.get("/api/inst/auftritt").json()["impressum_eingebaut"] is True       # nach dem Merge: wie heute
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    assert client.get("/api/inst/auftritt").json()["impressum_eingebaut"] is False      # fremder Knoten: eigenes
    monkeypatch.setenv("FED_IMPRESSUM_EINGEBAUT", "1")
    assert client.get("/api/inst/auftritt").json()["impressum_eingebaut"] is True       # pumpfoil.org + Ersatz
    wahl = (WEB / "Wahl.tsx").read_text(encoding="utf-8")
    assert "a && !a.impressum_eingebaut ? <InstImpressum />" in wahl
