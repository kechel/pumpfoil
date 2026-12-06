"""Zustimmungstexte fuer REST-Anbieter (01.12.2026; alle App-Sprachen seit 06.12.2026).

Jan, 01.12.2026: „die rest-api muss lvl1 und lvl2 vollstaendig abdecken" — ein Anbieter muss seinen Fahrern GENAU die
Texte zeigen koennen, denen ein Web-Fahrer zustimmt; bisher lieferte /info nur die Fassungs-Kennungen (Audit REST L7/D17).

Quelle bleibt das Web: die Federation-Woerterbuecher web/src/federation/i18n/<sprache>.ts (Schluessel consent.*,
event.b.*). Hier liegt je Sprache eine wortgleiche Abschrift in texte/<sprache>.json, weil ein Knoten ohne
Web-Quelltext laufen kann — erzeugt mit scripts/federation/fed-texte-sync.py, geprueft von
tests/test_federation_texte_i18n.py. Nur der Server kennt die Schluessel `rest.*`. `{instanz}`/`{instanzDativ}` = Name
dieses Knotens; `**…**` (fett im Web) wird hier entfernt.

RECHTLICHE FASSUNG (06.12.2026, Jan: „bitte jetzt alles in alle Sprachen übersetzen"): Die Textfassungen
(register.FASSUNGEN, im Register je Zustimmung gespeichert) sind ueber den DEUTSCHEN Text definiert, der massgeblich ist;
der englische wird bei jeder Aenderung gleich mitgefuehrt (FASSUNG_SPRACHEN). Alle weiteren Sprachen sind Lesehilfen
(„Uebersetzung zur Information — massgeblich ist der deutsche Text", consent.uebersetzungHinweis): sie aendern keine
Fassung, und eine neue oder verbesserte Uebersetzung zaehlt keine Fassung hoch. Die Fassung zaehlt nur hoch, wenn sich
der Inhalt des deutschen Textes aendert — dann werden alle Uebersetzungen nachgezogen. Es gibt keinen Hash ueber den
Text: das Register speichert die Fassungs-Kennung; der Event-Hash (bedingungen.hash_von) laeuft ueber die Bausteine
(Schluessel + Parameter), nicht ueber ihren Text, und ist damit sprachunabhaengig.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .register import FASSUNGEN

_ORDNER = Path(__file__).with_name("texte")
MASSGEBLICH = "de"
FASSUNG_SPRACHEN = ("de", "en")
# Praefixe der Schluessel, die aus dem Web kommen (gleich in scripts/federation/fed-texte-sync.py)
GETEILT = ("consent.netzweit.", "consent.wahl", "consent.detailsNetzweit", "consent.netz.", "consent.teamNetz",
           "consent.uebersetzungHinweis", "event.b.")
# Sprachen der App (web/src/i18n LANGS); de-AT und gsw sind Mundarten des Deutschen
APP_SPRACHEN = ("de", "gsw", "de-AT", "en", "fr", "it", "es", "fi", "nl", "cs", "pl", "pt", "pt-PT", "ja", "zh", "ru", "id",
                "nb", "hr", "da", "sv", "hu")
SPRACHEN = tuple(sorted(p.stem for p in _ORDNER.glob("*.json")))


@lru_cache(maxsize=None)
def _woerter(spr: str) -> dict[str, str]:
    p = _ORDNER / f"{spr}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def kette(spr: str) -> list[str]:
    """Rueckfall je Schluessel wie im Web (i18n/index.tsx fedKette), zuletzt Deutsch."""
    if spr == "de":
        return ["de"]
    if spr in ("de-AT", "gsw"):
        return [spr, "de"]
    if spr == "en":
        return ["en", "de"]
    return [spr, "en", "de"]


def sprache(s: str | None) -> str:
    """Gewuenschte Sprache -> Sprache der App (ohne Angabe Deutsch, wie bisher). Unbekannte Sprachen -> Englisch."""
    s = (s or "").strip().replace("_", "-")
    if not s:
        return "de"
    for a in APP_SPRACHEN:
        if a.lower() == s.lower():
            return a
    kl = s.lower()
    if kl.startswith("de-ch"):
        return "gsw"
    if kl.startswith("de-at"):
        return "de-AT"
    if kl.startswith("pt-pt"):
        return "pt-PT"
    basis = kl.split("-")[0]
    if basis in ("nn", "no"):
        basis = "nb"
    return basis if basis in APP_SPRACHEN else "en"


def aus_kopf(accept_language: str | None) -> str | None:
    """Erste Sprache aus einem Accept-Language-Kopf (ohne Gewichtung), oder None."""
    for teil in (accept_language or "").split(","):
        t = teil.split(";")[0].strip()
        if t and t != "*":
            return t
    return None


def wirksam(spr: str) -> str:
    """Sprache, deren Datei wirklich liefert (erste vorhandene der Kette)."""
    return next((x for x in kette(spr) if _woerter(x)), "de")


def tx(spr: str, key: str, **v) -> str:
    """Text zu `key` in `spr` mit Rueckfall; {name} aus v eingesetzt (unbekannte Platzhalter bleiben stehen)."""
    roh = next((w[key] for w in (_woerter(x) for x in kette(spr)) if key in w), key)
    roh = roh.replace("**", "")
    return re.sub(r"\{(\w+)\}", lambda m: str(v[m.group(1)]) if m.group(1) in v else m.group(0), roh)


def _alle_einer(instanz: str, spr: str, kn: dict) -> dict:
    def t(k: str, **v) -> str:
        return tx(spr, k, **v)
    felder = []
    for feld in ("ort", "uhrzeit", "puls"):
        f = {"feld": feld, "was": t(f"consent.netz.{feld}.was"), "lokal": t(f"consent.netz.{feld}.lokal"),
             "netzAus": t(f"consent.netz.{feld}.netzAus")}
        if feld == "puls":
            f["netzAn"] = t("consent.netz.puls.netzAn")
        felder.append({**f, "knoten_gesperrt": not kn.get(feld, True)})
    uebersetzung = spr not in FASSUNG_SPRACHEN
    return {
        "sprache": wirksam(spr),
        "massgeblich": MASSGEBLICH,
        "fassung_sprachen": list(FASSUNG_SPRACHEN),
        "uebersetzung": uebersetzung,
        **({"uebersetzung_hinweis": t("consent.uebersetzungHinweis")} if uebersetzung else {}),
        "fassungen": dict(FASSUNGEN),
        "netzweit": {"fassung": FASSUNGEN["netzweit"], "titel": t("consent.netzweit.titel"), "text": t("consent.netzweit.text"),
                     "haken": t("consent.netzweit.haken"), "ohne": t("consent.netzweit.ohne"),
                     "genau": [t(f"consent.netzweit.genau{i}", instanz=instanz, instanzDativ=instanz) for i in range(1, 6)],
                     "wahl": {"1": t("consent.wahl1"), "2": t("consent.wahl2")},
                     "ohne_partner": t("consent.netzweit.ohnePartner")},
        "details_netzweit": {"fassung": FASSUNGEN["details_netzweit"], "text": t("consent.detailsNetzweit")},
        "netz": {"fassung": FASSUNGEN["netz"], "titel": t("consent.netz.titel"), "gesperrt": t("consent.netz.gesperrt"),
                 "felder": felder,
                 "fahrtbild": {"feld": "fahrtbild", "was": t("rest.fahrtbild.was"), "netzAn": t("rest.fahrtbild.netzAn"),
                               "netzAus": t("rest.fahrtbild.netzAus"), "vorgabe": _fahrtbild_vorgabe()}},
        "team_netz": {"fassung": FASSUNGEN["team_netz"], "text": t("consent.teamNetz")},
        "event": {"fassung": FASSUNGEN["event"], "hinweis": t("rest.eventHinweis")},
    }


def alle(instanz: str, spr: str = "de", knoten: dict | None = None) -> dict:
    """Alle Zustimmungstexte in einer Sprache, mit Fassung — so, wie das Web sie zeigt. `knoten` = Netz-Privatsphaere des
    Knotens (gesperrte Felder sind fuer Fahrer sichtbar, aber nicht waehlbar). `spr="alle"`: jede vorhandene Sprache."""
    kn = knoten or {}
    if (spr or "").lower() == "alle":
        return {"sprachen": list(SPRACHEN), "massgeblich": MASSGEBLICH, "fassung_sprachen": list(FASSUNG_SPRACHEN),
                "fassungen": dict(FASSUNGEN), "texte": {s: _alle_einer(instanz, s, kn) for s in SPRACHEN}}
    return _alle_einer(instanz, sprache(spr), kn)


# ------------------------------------------------------------------ Event-Bausteine (FedEventTeilnahme.bausteinText)
def _zeit(iso, de: bool) -> str:
    if not isinstance(iso, str) or not iso:
        return "?"
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    return t.strftime("%d.%m.%Y %H:%M UTC" if de else "%d %b %Y %H:%M UTC") if t.tzinfo else iso


def _stunden(m: int, spr: str) -> str:
    if m % 60 == 0:
        h = m // 60
        return tx(spr, "event.b.stunde" if h == 1 else "event.b.stunden", n=h)
    return tx(spr, "event.b.minuten", n=m)


def baustein_text(b: dict, spr: str = "de") -> str:
    """Klartext eines Bausteins wie im Web (FedEventTeilnahme.bausteinText). Zeiten in UTC, Kennzahl- und Sportart-Namen
    als Schluessel (das Web uebersetzt sie). Unbekannte Bausteine roh — nie stumm weglassen."""
    spr = sprache(spr)
    de = spr in ("de", "de-AT", "gsw")

    def t(k: str, **v) -> str:
        return tx(spr, k, **v)
    p = b.get("parameter") or {}
    k = b.get("schluessel")
    if k == "opt_in":
        return t("event.b.optIn")
    if k == "zeitraum":
        tz = t("event.b.zeitzone", zone=p["zeitzone"]) if p.get("zeitzone") else ""
        return t("event.b.zeitraum", start=_zeit(p.get("start"), de), ende=_zeit(p.get("ende"), de), zeitzone=tz)
    if k == "wertungen":
        teile = []
        for x in p.get("tafeln") or []:
            s = f"{x.get('kennzahl')} · {x.get('sportart')}"
            if x.get("nur_brett"):
                s += t("event.b.nurBrett")
            if x.get("foil_band") and x.get("foil_band") != "all":
                s += f" · {x['foil_band']}"
            teile.append(s)
        return t("event.b.wertungen", liste="; ".join(teile) or t("event.b.keine"))
    if k == "beschraenkung":
        spots = p.get("spots") or []
        teile = [x for x in (t("event.b.nurSpots", spots=", ".join(spots)) if spots else "",
                             t("event.b.ohneDateien") if p.get("ohne_dateien") else "") if x]
        return t("event.b.einschraenkung", teile="; ".join(teile))
    if k == "daten":
        return t("event.b.daten")
    if k == "veroeffentlicht":
        return t("event.b.veroeffKarte" if p.get("karte") else "event.b.veroeff")
    if k == "empfaenger":
        kn = p.get("knoten") or []
        bekannt = t("event.b.bekannt", knoten=", ".join(kn)) if kn else ""
        if p.get("netz"):
            # 01.12.2026 (Fassung event-bausteine-3, Review B10 / Audit B-L6): so verteilt events.py seit 27.11.
            return t("event.b.empfaengerNetz", bekannt=bekannt)
        if p.get("s2"):
            return t("event.b.empfaengerS2", bekannt=bekannt)
        return t("event.b.empfaenger", bekannt=bekannt)
    if k == "dauerhaft":
        return t("event.b.dauerhaftWartezeit" if p.get("bis_ende_wartezeit") else "event.b.dauerhaft")
    if k == "name_nach_loeschung":
        if p.get("ergebnis_bleibt"):
            return t("event.b.ergebnisBleibt")
        return t("event.b.nameBleibt" if p.get("name_bleibt") else "event.b.nameEntfernt")
    if k == "automatisch":
        return t("event.b.automatischReferee" if p.get("referee") else "event.b.automatisch")
    if k == "abschluss":
        try:
            m = int(p.get("grace_min") or 0)
        except (TypeError, ValueError):
            m = 0
        return t("event.b.abschluss", dauer=_stunden(m, spr))
    if k == "team":
        return t("event.b.team", n=p.get("n") or t("event.b.alle"))
    if k == "zusatz":
        return t("event.b.zusatz", text=str(p.get("text") or ""))
    return f"{k}: {json.dumps(p, ensure_ascii=False)}"


def mit_texten(bausteine: list[dict] | None, spr: str = "de") -> list[dict]:
    return [{**b, "text": baustein_text(b, spr)} for b in bausteine or []]


def _fahrtbild_vorgabe() -> bool:
    from ..db import SessionLocal
    from .formbild import knoten_vorgabe
    with SessionLocal() as db:
        return knoten_vorgabe(db)
