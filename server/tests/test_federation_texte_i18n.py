"""Federation-Texte in allen App-Sprachen (06.12.2026): Woerterbuecher des Webs und Server-Abschrift.

Web: web/src/federation/i18n/<sprache>.ts (de = Quelle, en vollstaendig, andere mit Luecken). Server:
server/app/federation/texte/<sprache>.json (Zustimmungstexte, scripts/federation/fed-texte-sync.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
WEB = WURZEL / "web/src/federation/i18n"
SERVER = WURZEL / "server/app/federation/texte"
APP_LOCALES = WURZEL / "web/src/i18n/locales"
PLATZ = re.compile(r"\{(\w+)\}")


def web_woerter(datei: Path) -> dict[str, str]:
    s = datei.read_text(encoding="utf-8")
    m = re.search(r"^const \w+(?:: [^=\n]+)? = (\{\n.*?\n\});$", s, re.S | re.M)
    assert m, f"{datei.name}: Format (reines JSON zwischen „= {{“ und „}};“)"
    return json.loads(m.group(1))


def _alle_web() -> dict[str, dict[str, str]]:
    return {p.stem: web_woerter(p) for p in sorted(WEB.glob("*.ts"))}


def test_de_und_en_haben_dieselben_schluessel():
    w = _alle_web()
    de, en = w["de"], w["en"]
    assert set(de) == set(en), {"nur_de": sorted(set(de) - set(en)), "nur_en": sorted(set(en) - set(de))}
    assert len(de) > 500
    for k in de:
        assert de[k].strip() and en[k].strip(), k
        assert set(PLATZ.findall(de[k])) == set(PLATZ.findall(en[k])), k
        assert de[k].count("**") % 2 == 0 and de[k].count("**") == en[k].count("**"), k


def test_weitere_sprachen_nur_bekannte_schluessel_und_platzhalter():
    """Uebersetzungen duerfen Luecken haben (Rueckfall en bzw. de), aber keine fremden Schluessel und keine anderen
    Platzhalter; Mundarten (gsw, de-AT) uebersetzen keine Zustimmungstexte — dort gilt der deutsche Text."""
    w = _alle_web()
    app = {p.stem for p in APP_LOCALES.glob("*.ts")}
    for spr, d in w.items():
        assert spr in app, f"{spr}.ts: keine App-Sprache"
        if spr in ("de", "en"):
            continue
        assert set(d) <= set(w["de"]), (spr, sorted(set(d) - set(w["de"]))[:10])
        for k, v in d.items():
            assert set(PLATZ.findall(v)) == set(PLATZ.findall(w["de"][k])), (spr, k)
            assert v.count("**") == w["de"][k].count("**"), (spr, k)
        if spr in ("gsw", "de-AT"):
            assert not [k for k in d if k.startswith(("consent.", "event.b."))], spr


def test_server_abschrift_wortgleich():
    """Jede Server-Datei hat genau die geteilten Schluessel ihrer Web-Datei (wortgleich) plus `rest.*`; de/en alle."""
    from app.federation import texte as T
    w = _alle_web()
    geteilt_de = {k for k in w["de"] if k.startswith(T.GETEILT)}
    assert {"consent.netzweit.haken", "consent.detailsNetzweit", "consent.teamNetz", "event.b.daten"} <= geteilt_de
    rest_de = None
    for p in sorted(SERVER.glob("*.json")):
        spr = p.stem
        s = json.loads(p.read_text(encoding="utf-8"))
        assert spr in w, f"Server-Sprache {spr} ohne Web-Datei"
        web = {k: v for k, v in w[spr].items() if k.startswith(T.GETEILT)}
        assert {k: v for k, v in s.items() if not k.startswith("rest.")} == web, \
            f"{spr}: Abschrift veraltet — python3 scripts/federation/fed-texte-sync.py"
        rest = {k for k in s if k.startswith("rest.")}
        if spr == "de":
            rest_de = rest
            assert set(web) == geteilt_de
        assert rest <= (rest_de or rest), spr
        for k in rest:
            if rest_de and spr != "de":
                de = json.loads((SERVER / "de.json").read_text(encoding="utf-8"))[k]
                assert set(PLATZ.findall(s[k])) == set(PLATZ.findall(de)), (spr, k)
    assert {"de", "en"} <= set(T.SPRACHEN)
    en = json.loads((SERVER / "en.json").read_text(encoding="utf-8"))
    assert {k for k in en if k.startswith("rest.")} == rest_de


def test_sprachwahl_und_rueckfall():
    from app.federation import texte as T
    assert T.sprache(None) == "de" and T.sprache("") == "de" and T.sprache("EN") == "en"
    assert T.sprache("de-at") == "de-AT" and T.sprache("de-CH") == "gsw" and T.sprache("pt-PT") == "pt-PT"
    assert T.sprache("pt-BR") == "pt" and T.sprache("nn-NO") == "nb" and T.sprache("xx") == "en"
    assert T.kette("gsw") == ["gsw", "de"] and T.kette("fr") == ["fr", "en", "de"]
    assert T.aus_kopf("fr-CH, fr;q=0.9, en;q=0.8") == "fr-CH" and T.aus_kopf("*") is None and T.aus_kopf(None) is None
    # Mundarten ohne eigene Datei: Deutsch; andere Sprachen ohne Datei: Englisch
    if "gsw" not in T.SPRACHEN:
        assert T.tx("gsw", "consent.netzweit.haken") == T.tx("de", "consent.netzweit.haken")
    if "ja" not in T.SPRACHEN:
        assert T.tx("ja", "consent.netzweit.haken") == T.tx("en", "consent.netzweit.haken")
    # **fett** nur im Web, Platzhalter eingesetzt
    g = T.tx("de", "consent.netzweit.genau2", instanz="a.test", instanzDativ="a.test")
    assert "**" not in g and "{" not in g and g.count("a.test") == 2
    assert T.tx("de", "gibt.es.nicht") == "gibt.es.nicht"


def test_baustein_text_in_jeder_sprache_ohne_platzhalter():
    from app.federation import texte as T
    bs = [{"schluessel": "zeitraum", "parameter": {"start": "2026-12-01T10:00:00Z", "ende": "2026-12-02T10:00:00Z",
                                                   "zeitzone": "Europe/Berlin"}},
          {"schluessel": "empfaenger", "parameter": {"netz": True, "knoten": ["n1.test"]}},
          {"schluessel": "abschluss", "parameter": {"grace_min": 60}}, {"schluessel": "team", "parameter": {}},
          {"schluessel": "beschraenkung", "parameter": {"spots": ["A"], "ohne_dateien": True}}]
    for spr in T.APP_SPRACHEN:
        for b in bs:
            t = T.baustein_text(b, spr)
            assert t and "{" not in t and "event.b." not in t, (spr, b, t)
    assert T.baustein_text(bs[2], "de").startswith("Das Ergebnis wird 1 Stunde nach")
    assert T.baustein_text(bs[2], "en").startswith("The result becomes final automatically 1 hour after")


def test_web_nutzt_keine_sprachweichen_mehr_in_fahrer_dateien():
    """Fahrer-Seiten holen ihre Texte aus dem Woerterbuch (useFt); de/en-Weichen nur noch in Admin-Teilen."""
    fed = WURZEL / "web/src/federation"
    fahrer = ["EinSatz", "FedAnmelden", "FedEinstellungen", "FedErsatzbild", "FedFoiler", "FedGlobalAbfrage",
              "FedGlobalEtikett", "FedLogin", "FedMeineDaten", "FedNennung", "FedNetzweitBeenden", "FedPerformanceTor",
              "FedSchaufenster", "FedStufen", "FedTeamNetz", "Interaktion", "NameVerfuegbar", "NetzweitWahl", "Plattform",
              "InstImpressum"]
    for n in fahrer:
        s = (fed / f"{n}.tsx").read_text(encoding="utf-8")
        assert not re.search(r"\b(de|fedDe) \? [\"'`(<]", s) and "useFedDe" not in s, n
    assert "useFedT" not in (fed / "fed.ts").read_text(encoding="utf-8")
