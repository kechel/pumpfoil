"""Gemeinsame Auswertung im Netz: Profil, Auswertungsstand, Fassungen, Gueltigkeit (27.11.2026).

Jan, 27.11.2026: „das muss hart vorgegeben sein und teil der federation-vereinbarung was/wie/wann/wo umgestellt werden
muss" — und „dann bau das bitte jetzt richtig fertig" (auch fuer den ersten Partner-Knoten). Anlass: `node-setup.sh` schrieb die
Schalter der Erkennung nicht; die Testknoten rechneten mit v1, pumpfoil.org mit v2 + v3 + pg-1.

1. **Profil erzwingen.** `anwenden()` laeuft beim ersten `get_settings()` (app/config.py), also in JEDEM Prozess (Dienst,
   Zeitgeber, Skripte). Im Netzbetrieb (`FED_INSTANZ`) gelten die Schalter aus `PROFIL`, eine abweichende `.env` wird
   ueberschrieben und geloggt.
2. **Auswertungsstand = Fingerabdruck des Codes**, der rechnet: Quellen und Modelle unter `app/analysis/` samt allem,
   was sie aus `app.*` importiert (Import-Huelle seit 03.12.2026, analysis/huelle.py), die Datentabellen der Auswertung, die Kuestendaten (Sportart-Regel) und das Profil. Ein Bugfix ohne neue Versionsnummer
   oder fehlende Geodaten aendern ihn — beides rechnet sonst still anders.
3. **Je Session merken, womit gerechnet wurde.** Jede gespeicherte Auswertung (AnalysisResult) bekommt beim Flush den
   aktuellen Fingerabdruck in `fed_auswertung_je_session`. Der Netz-Eintrag (Stufe 1) traegt ihn als `auswertung` — von
   der Heimat signiert, reist also auch weitergereicht mit.
4. **Fassungen** kuendigt der Aussteller an — seit 02.12.2026 als eigenes Dokument, signiert von einem Arbeitsschluessel
   mit Zweck „fassungen" aus der Wurzel-signierten Serverliste (serverliste.py, Abschnitt ARBEITSSCHLUESSEL):
   `{art: fassungen, v, auswertung: [{fassung, fingerabdruck, angekuendigt, gilt_ab, commit}]}`. Gueltig ist eine Fassung ab `angekuendigt` (Vorlauf: Knoten duerfen
   schon umstellen) bis 30 Tage nach `gilt_ab` der NAECHSTEN Fassung (Nachzuegler, KONZEPT Entscheidung 19).
   Seit 02.12.2026 kuendigt das Freigabe-Skript des Netzes (serverliste.py fassung-auto) eine neue Fassung beim Ausrollen
   selbst an, sobald sich der Fingerabdruck aendert, und jeder Knoten rechnet seine eigenen Sessions selbst nach
   (nachrechnen.py, Abgleich-Takt; erst ab gilt_ab — bis dahin Schattenkopie —, nie in laufenden Events).
5. **Wertung:** Partner-Eintraege zaehlen in gemeinsamen Bestenlisten nur mit gueltigem Fingerabdruck (`zaehlt`); bei
   Events gilt der Stand zum Event-Beginn (nie eine Umstellung mitten im Event). Solange keine Fassung angekuendigt ist,
   wird nichts ausgeschlossen (nur angezeigt).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

# Das Profil der gemeinsamen Auswertung. Aendern NUR als angekuendigte neue Fassung, nie still.
PROFIL: dict[str, str] = {
    "DETECTOR_V2": "1",        # Laeufe/Zeitachse/Zuschnitt v2 (analysis/detect_v2.py)
    "DETECTOR_V3": "1",        # Laeufe + Sportart aus dem v3-Modell (analysis/v3/nachbearbeitung.py)
    "PUMPGLEIT_ANZEIGE": "1",  # Pumps/Gleiten aus pg-1 statt der alten Zaehlung (app/pumpgleit_anzeige.py)
}
NACHZUEGLER_TAGE = 30
_ANGEWENDET = False
_APP = Path(__file__).resolve().parents[1]          # server/app


def im_netz() -> bool:
    return bool((os.environ.get("FED_INSTANZ") or "").strip())


# ------------------------------------------------------------------ 1. Profil
def anwenden() -> None:
    """Profil im Netzbetrieb erzwingen und das Merken je Session einschalten (idempotent)."""
    global _ANGEWENDET
    if not im_netz():
        return
    for k, v in PROFIL.items():
        alt = os.environ.get(k)
        if alt != v:
            if not _ANGEWENDET and alt not in (None, ""):
                log.warning("netzprofil: %s=%r in der Umgebung ueberschrieben mit %r (gemeinsame Auswertung)", k, alt, v)
            os.environ[k] = v
    if not _ANGEWENDET:
        _merken_einschalten()
    _ANGEWENDET = True


# ------------------------------------------------------------------ 2. Fingerabdruck
def _geo() -> str:
    try:
        from ..analysis import sportregel
        for p in (sportregel.KUESTE_NPY, sportregel.KUESTE_GEOJSON):
            if p.exists():
                return p.name + ":" + hashlib.sha256(p.read_bytes()).hexdigest()[:12]
    except Exception:                       # pragma: no cover
        pass
    return "fehlt"


# Import-Huelle (03.12.2026, Auswertungs-Bausteine Schritt 0): die Analyse importiert auch Code
# ausserhalb von analysis/ (ml/pumps.py, sportarten.py, places.py …) — alles davon zaehlt mit. Die Huelle selbst steht im
# oeffentlichen Teil (analysis/huelle.py, auch Grundlage der Freigabeliste); hier per Pfad geladen, damit Werkzeuge
# (serverliste.py) nicht das ganze Analyse-Paket samt Datenbank laden muessen.
def _modul_per_pfad(name: str, pfad: Path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@lru_cache(maxsize=1)
def _huelle():
    return _modul_per_pfad("_fed_huelle", _APP / "analysis" / "huelle.py")


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


@lru_cache(maxsize=1)
def rechenweg_ids() -> list[str]:
    """Rechenwege = Dateien analysis/rechenwege/<id>.py (je Sportart aus sportarten.json, test_rechenwege erzwingt es)."""
    return sorted(p.stem for p in (_APP / "analysis" / "rechenwege").glob("*.py") if p.stem != "__init__")


@lru_cache(maxsize=None)
def rechenweg_datei(rw: str) -> dict:
    """{"bausteine": {...}, "beschreibung": {...}} einer Rechenweg-Datei (per Pfad, ohne das Analyse-Paket)."""
    m = _modul_per_pfad(f"_fed_rw_{rw}", _APP / "analysis" / "rechenwege" / f"{rw}.py")
    return {"bausteine": dict(getattr(m, "BAUSTEINE", {}) or {}), "beschreibung": dict(getattr(m, "BESCHREIBUNG", {}) or {})}


@lru_cache(maxsize=None)
def baustein_datei(name: str) -> dict:
    """{"beschreibung", "aenderungen"} einer Bausteindatei analysis/bausteine/<name>.py."""
    try:
        m = _modul_per_pfad(f"_fed_bs_{name}", _APP / "analysis" / "bausteine" / f"{name}.py")
    except (OSError, SyntaxError, ImportError):   # pragma: no cover
        return {}
    return {"beschreibung": dict(getattr(m, "BESCHREIBUNG", {}) or {}),
            "aenderungen": dict(getattr(m, "AENDERUNGEN", {}) or {})}


def rechenweg_fuer(sport_class: str | None) -> str:
    """Wie analysis.rechenwege.fuer: None -> pumpfoil, Sportart ohne Rechenweg (Altwert) -> other."""
    s = sport_class or "pumpfoil"
    return s if s in _rechenweg_menge() else "other"


@lru_cache(maxsize=1)
def _rechenweg_menge() -> frozenset:
    return frozenset(rechenweg_ids())


def code_teile_statisch() -> dict:
    """Die Teile, die allein aus dem Code folgen (ohne etwas zu importieren, das die Auswertung laedt) — auch fuer
    scripts/federation/serverliste.py (_code_teile_lokal) im Arbeitsbaum."""
    H = _huelle()
    s001 = H.stand_001()
    return {
        "quellen": _h({k: v for k, v in s001.items() if k.endswith(".py")}),
        "api": _h({k: v for k, v in s001.items() if k.startswith("app.api")}),
        "modelle": _h({k: v for k, v in s001.items() if k.endswith(".pkl")}),
        "tabellen": _h({k: v for k, v in s001.items() if k.startswith("data/")}),
        "rechenwege": _h({rw: rechenweg_datei(rw)["bausteine"] for rw in rechenweg_ids()}
                         | {"__init__": H.datei_hash(_APP / "analysis" / "rechenwege" / "__init__.py")}),
        "bausteine": _h(H.stand_bausteine()),
    }


@lru_cache(maxsize=1)
def _teile_code() -> dict:
    teile = {**code_teile_statisch(), "geo": _geo()}
    teile.update(_versionen())
    return teile


def rechenweg_fingerabdruecke() -> dict[str, str]:
    """{rechenweg: Fingerabdruck (16 Hex)} — je Sportart NUR, was sie rechnet (03.12.2026, Auswertungs-Bausteine):
    Fassung 001 (Code samt Huelle, Modelle, api-Funktionen, sportart-uebergreifender Teil von sportarten.json), der
    EIGENE sportarten.json-Eintrag, die eigenen Bausteine samt Huelle (BAUSTEINE, nicht die Beschreibungstexte), Profil,
    Geodaten, Bausteinversionen. Eine neue Sportart oder ein Snowboard-Baustein aendert keinen anderen Rechenweg."""
    # live: ein abweichendes Profil aendert den Stand sofort (Zwischenspeicher je Profil, 03.12.2026: fp_fuer() laeuft je
    # Session — auf 1-vCPU-Knoten kostete das Neurechnen der 21 Hashes je Aufruf spuerbar Zeit)
    return dict(_rw_fps(tuple(os.environ.get(k, "") for k in PROFIL)))


@lru_cache(maxsize=8)
def _rw_fps(profil_werte: tuple) -> tuple:
    profil = dict(zip(PROFIL, profil_werte))
    return tuple((rw, hashlib.sha256(json.dumps({**t, "profil": profil}, sort_keys=True).encode()).hexdigest()[:16])
                 for rw, t in _rechenweg_teile().items())


@lru_cache(maxsize=1)
def _rechenweg_teile() -> dict[str, dict]:
    """Die festen (aus dem Code folgenden) Teile je Rechenweg — einmal je Prozess."""
    H = _huelle()
    s001 = H.stand_001()
    eintraege = {k.split(":", 1)[1]: v for k, v in s001.items()
                 if k.startswith("data/sportarten.json:") and k != "data/sportarten.json:*"}
    basis = {k: v for k, v in s001.items() if not (k.startswith("data/sportarten.json:") and k != "data/sportarten.json:*")}
    basis["rechenwege/__init__.py"] = H.datei_hash(_APP / "analysis" / "rechenwege" / "__init__.py")
    gemeinsam = {"basis": _h(basis), "geo": _geo(), "versionen": _versionen()}
    out: dict[str, dict] = {}
    for rw in rechenweg_ids():
        bs = rechenweg_datei(rw)["bausteine"]
        dateien = [_APP / "analysis" / "bausteine" / f"{d}.py" for eintr in bs.values() for d, _ab in eintr]
        b_dateien, b_api = H.huelle([d for d in dateien if d.exists()]) if dateien else ([], {})
        teile = {**gemeinsam, "eintrag": eintraege.get(rw), "bausteine": bs,
                 "baustein_code": _h({str(x.relative_to(_APP)): H.datei_hash(x) for x in b_dateien} | H.api_quelltexte(b_api))}
        out[rw] = teile
    return out


def fp_fuer(sport_class: str | None) -> str:
    """Fingerabdruck, mit dem eine Session dieser Sportart JETZT gerechnet wird."""
    return rechenweg_fingerabdruecke()[rechenweg_fuer(sport_class)]


def rechenwege_anzeige() -> list[dict]:
    """Admin › Auswertung: je Rechenweg Name, Kurzbeschreibung, Fingerabdruck und eingetragene Bausteine (mit Beschreibung
    und Changelog gegenueber der vorigen Fassung)."""
    try:
        d = json.loads((_APP / "data" / "sportarten.json").read_text(encoding="utf-8"))
        namen = {e["id"]: e.get("namen") or {} for e in d.get("sportarten") or d.get("eintraege") or []}
    except (OSError, ValueError):           # pragma: no cover
        namen = {}
    fps = rechenweg_fingerabdruecke()
    out = []
    for rw in rechenweg_ids():
        datei = rechenweg_datei(rw)
        bs = []
        for modul, eintraege in sorted(datei["bausteine"].items()):
            for name, ab in eintraege:
                bs.append({"modul": modul, "datei": name, "ab": ab, **baustein_datei(name)})
        out.append({"id": rw, "name": {"de": (namen.get(rw) or {}).get("de") or rw, "en": (namen.get(rw) or {}).get("en") or rw},
                    "beschreibung": datei["beschreibung"], "fingerabdruck": fps.get(rw), "bausteine": bs})
    return out


def code_fingerabdruck() -> str:
    """Fingerabdruck des ganzen Code-Stands (16 Hex) = aus allen Rechenwegen; kennzeichnet Fassungen."""
    return hashlib.sha256(json.dumps({"rechenwege": rechenweg_fingerabdruecke()}, sort_keys=True).encode()).hexdigest()[:16]


def _versionen() -> dict:
    out: dict[str, str] = {}
    for name, holen in (("gps", lambda: __import__("app.analysis.gps", fromlist=["x"]).ALGO_VERSION),
                        ("v2", lambda: __import__("app.analysis.detect_v2", fromlist=["x"]).ALGO_VERSION),
                        ("v3", lambda: __import__("app.analysis.v3.nachbearbeitung", fromlist=["x"]).VERSION),
                        ("pg", lambda: __import__("app.analysis.pumpgleit", fromlist=["x"]).VERSION)):
        try:
            out[name] = str(holen())
        except Exception:                   # pragma: no cover
            pass
    return out


# ------------------------------------------------------------------ 3. je Session merken
TABELLE = "fed_auswertung_je_session"
# Sessions ohne GPS-Rohdaten koennen nicht neu gerechnet werden (auswertung-nachziehen.py markiert sie so): sie zaehlen
# nicht als „offen", ihr Netz-Eintrag gehoert aber zu keiner Fassung und zaehlt bei Partnern nicht mehr mit.
OHNE_ROHDATEN = "ohne-rohdaten"


def _merken_einschalten() -> None:
    """Beim Flush jeder Auswertung den Fingerabdruck festhalten (alle Sessions der App, auch Skripte/Zeitgeber)."""
    from sqlalchemy import event, text
    from sqlalchemy.orm import Session as OrmSession

    def vorher(sess, ctx, inst):
        ids = {getattr(o, "session_id", None) for o in list(sess.new) + list(sess.dirty)
               if type(o).__name__ == "AnalysisResult"}
        ids.discard(None)
        if ids:
            sess.info.setdefault("fed_fp_ids", set()).update(ids)

    def nachher(sess, ctx):
        ids = sess.info.pop("fed_fp_ids", None)
        if not ids:
            return
        try:
            jetzt = datetime.now(timezone.utc)
            conn = sess.connection()
            fps = _fps_je_session(conn, ids)
            # SAVEPOINT: scheitert das Merken (z. B. Tabelle fehlt), bleibt die Transaktion der Auswertung heil
            with conn.begin_nested():
                conn.execute(text(
                    f"INSERT INTO {TABELLE} (session_id, fingerabdruck, at) VALUES (:s, :f, :t) "
                    "ON CONFLICT (session_id) DO UPDATE SET fingerabdruck = EXCLUDED.fingerabdruck, at = EXCLUDED.at"),
                    [{"s": i, "f": fps[i], "t": jetzt} for i in sorted(ids)])
        except Exception:                   # noqa: BLE001 — Merken darf eine Auswertung nie kosten
            log.exception("netzprofil: Fingerabdruck je Session nicht gespeichert")

    event.listen(OrmSession, "before_flush", vorher)
    event.listen(OrmSession, "after_flush", nachher)


def _fps_je_session(conn, ids) -> dict[int, str]:
    """Je Session der Fingerabdruck IHRES Rechenwegs: waehrend run_analysis der dort gewaehlte (haelt fuer den ganzen Lauf,
    auch wenn die Sportart-Automatik die Sportart unterwegs aendert), sonst aus sessions.sport_class."""
    from sqlalchemy import text
    try:
        from ..analysis.rechenwege import _AKTIV
        aktiv = _AKTIV.get()
    except Exception:                       # noqa: BLE001
        aktiv = None
    rw = rechenweg_fingerabdruecke()
    if aktiv is not None and len(ids) == 1:
        return {i: rw.get(aktiv[0], rw[rechenweg_fuer(None)]) for i in ids}
    sc = dict(conn.execute(text("SELECT id, sport_class FROM sessions WHERE id = ANY(:i)"), {"i": sorted(ids)}).all())
    return {i: fp_fuer(sc.get(i)) for i in ids}


def je_session(db, session_ids) -> dict[int, str]:
    from sqlalchemy import text
    ids = sorted({int(i) for i in session_ids})
    if not ids:
        return {}
    out = {}
    for i in range(0, len(ids), 5000):
        for sid, fp in db.execute(text(f"SELECT session_id, fingerabdruck FROM {TABELLE} WHERE session_id = ANY(:i)"),
                                  {"i": ids[i:i + 5000]}):
            out[sid] = fp
    return out


def eigener_stand(db) -> dict:
    """Wie viele eigene (nicht geloeschte) Auswertungen mit dem aktuellen Stand IHRES Rechenwegs gerechnet sind — gesamt
    und je Rechenweg (Admin › Auswertung). Ein aelterer Stand, den keine spaetere Fassung fuer diese Session aendert
    (Stichtag oder anderer Rechenweg, dauerhaft_gueltig), zaehlt als „unveraendert", nicht als offen."""
    from sqlalchemy import text
    fp = code_fingerabdruck()
    passend = [f for f in fassungen() if f.get("fingerabdruck") == fp]
    w = wirkt_ab(passend[-1]) if passend else None
    fs = fassungen()
    zeilen = db.execute(text(
        f"SELECT s.sport_class, j.fingerabdruck, s.started_at FROM analysis_results a JOIN sessions s ON s.id = a.session_id "
        f"LEFT JOIN {TABELLE} j ON j.session_id = a.session_id WHERE s.deleted = false")).all()
    je: dict[str, dict] = {}
    gueltig_cache: dict = {}
    for sc, jfp, start in zeilen:
        rw = rechenweg_fuer(sc)
        z = je.setdefault(rw, {"gesamt": 0, "aktuell": 0, "ohne_rohdaten": 0, "unveraendert": 0})
        if jfp == OHNE_ROHDATEN:
            z["ohne_rohdaten"] += 1
            continue
        if jfp == fp_fuer(sc):
            z["gesamt"] += 1
            z["aktuell"] += 1
            continue
        st = start if start is None or start.tzinfo else start.replace(tzinfo=timezone.utc)
        k = (jfp, rw, stichtag_lage(st, fs))
        if k not in gueltig_cache:
            gueltig_cache[k] = dauerhaft_gueltig(jfp, st, fs, sc)
        if gueltig_cache[k]:
            z["unveraendert"] += 1
        else:
            z["gesamt"] += 1                # offen: noch mit dem neuen Stand zu rechnen
    summe = {k: sum(z[k] for z in je.values()) for k in ("gesamt", "aktuell", "ohne_rohdaten", "unveraendert")}
    out = {"gesamt": summe["gesamt"], "aktuell": summe["aktuell"], "fertig": summe["gesamt"] == summe["aktuell"],
           "ohne_rohdaten": summe["ohne_rohdaten"], "je_rechenweg": je, "unveraendert": summe["unveraendert"]}
    if w is not None:
        out["wirkt_ab"] = w.strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


# ------------------------------------------------------------------ 4. Fassungen + Gueltigkeit
def _zeit(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def fassungen() -> list[dict]:
    """Angekuendigte Fassungen, nach gilt_ab sortiert (nur gueltige Eintraege). Seit 02.12.2026 aus dem eigenen, vom
    Arbeitsschluessel signierten Dokument (art fassungen, serverliste.fassungen_roh); entzogener Schluessel = keine
    Fassungen (nichts ausgeschlossen). Bis zum Livegang ersatzweise das alte Feld `auswertung` der Serverliste."""
    try:
        from . import serverliste
        roh = serverliste.fassungen_roh()
    except Exception:                       # pragma: no cover
        roh = []
    out = []
    for f in roh:
        if isinstance(f, dict) and f.get("fingerabdruck") and _zeit(f.get("gilt_ab")):
            out.append(f)
    return sorted(out, key=lambda f: _zeit(f["gilt_ab"]))


def gueltige(t: datetime | None = None, liste: list[dict] | None = None) -> set[str] | None:
    """Gueltige Fingerabdruecke zum Zeitpunkt t; None = keine Fassung angekuendigt (nichts ausschliessen)."""
    fs = fassungen() if liste is None else liste
    if not fs:
        return None
    t = t or datetime.now(timezone.utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    ok: set[str] = set()
    for i, f in enumerate(fs):
        start = _zeit(f.get("angekuendigt")) or _zeit(f["gilt_ab"])
        ende = (_zeit(fs[i + 1]["gilt_ab"]) + timedelta(days=NACHZUEGLER_TAGE)) if i + 1 < len(fs) else None
        if start <= t and (ende is None or t < ende):
            ok.add(f["fingerabdruck"])
            ok.update(fps_der_fassung(f))
    if not ok and t < (_zeit(fs[0].get("angekuendigt")) or _zeit(fs[0]["gilt_ab"])):
        return None                         # vor der ersten Ankuendigung: noch keine Regel
    return ok


def stichtag_lage(start: datetime | None, fs: list[dict]) -> tuple:
    """Wo liegt ein Session-Start relativ zu allen wirkt_ab der Fassungen? Gleiche Lage = gleiches Ergebnis von
    dauerhaft_gueltig (fuer Zwischenspeicher je Session-Gruppe statt je Session)."""
    if start is None:
        return (None,)
    return tuple(start >= w for w in (wirkt_ab(f) for f in fs) if w is not None)


def fps_der_fassung(f: dict) -> set[str]:
    """Alle Fingerabdruecke einer Fassung: je Rechenweg (seit 03.12.2026, Feld `rechenwege`) — Sessions tragen den ihres
    Rechenwegs."""
    rw = f.get("rechenwege")
    return {v for v in rw.values() if isinstance(v, str)} if isinstance(rw, dict) else set()


def auch_laufende_fps(jetzt: datetime | None = None) -> set[str]:
    """Staende geltender Fassungen mit `auch_laufende_events` (Schalter beim Ankuendigen; Notfall nur ohne Vorlauf):
    sie zaehlen auch in laufenden Events, die sonst den Stand zum Event-Beginn nehmen. Die EINZIGE Ausnahme fuer
    laufende Events (Jan 03.12.2026: „es muss immer die erlaubte version benutzt werden, auch emergency muss den
    gleichen weg nehmen")."""
    jetzt = jetzt or datetime.now(timezone.utc)
    out: set[str] = set()
    for f in fassungen():
        if f.get("auch_laufende_events") and umschalt_ab(f) <= jetzt:
            out.add(f["fingerabdruck"])
            out.update(fps_der_fassung(f))
    return out


VORLAUF_TAGE = 7                             # Vereinbarung: Fassungen gelten fruehestens 7 Tage nach Ankuendigung


def wirkt_ab(f: dict) -> datetime | None:
    """Ab welchem SESSION-Start rechnet diese Fassung anders als die vorige (analysis/stichtage.py)? None = alle
    (rueckwirkend; auch aeltere Fassungen ohne das Feld)."""
    return _zeit(f.get("wirkt_ab")) if f.get("wirkt_ab") else None


def notfall_gueltig(f: dict) -> bool:
    """Notfall-Fassung (sofort, ohne Vorlauf) — nur mit Beleg, den die WURZEL signiert hat (2-von-3; vor dem Livegang auch
    die Test-Wurzel). Der Arbeitsschluessel allein kann den Vorlauf nicht aushebeln (Memory federation-wurzelschluessel)."""
    if not f.get("notfall"):
        return False
    try:
        from . import serverliste
        b = serverliste.pruefen(f.get("notfall_beleg") or {})
    except Exception:                       # noqa: BLE001
        return False
    if not isinstance(b, dict) or b.get("art") != "notfall-fassung":
        return False
    return (all(b.get(k) == f.get(k) for k in ("fassung", "fingerabdruck", "gilt_ab", "wirkt_ab"))
            and bool(b.get("auch_laufende_events")) == bool(f.get("auch_laufende_events")))


def umschalt_ab(f: dict) -> datetime:
    """Ab wann stellen die Knoten auf diese Fassung um? gilt_ab — nach dem Livegang (ausser im Testnetz) aber fruehestens
    7 Tage nach der Ankuendigung, ausser bei einer gueltigen Notfall-Fassung (die Knoten pruefen den Vertrag selbst)."""
    ab = _zeit(f["gilt_ab"])
    try:
        from . import serverliste
        vor = serverliste.lockerungen()     # vor dem Livegang oder Testnetz (FED_TESTNETZ): kein 7-Tage-Vorlauf
    except Exception:                       # noqa: BLE001
        vor = False
    if vor or notfall_gueltig(f):
        return ab
    an = _zeit(f.get("angekuendigt")) or ab
    return max(ab, an + timedelta(days=VORLAUF_TAGE))


def _start(eintrag: dict) -> datetime | None:
    return _zeit(eintrag.get("start")) if eintrag.get("start") else None


def _rechenweg_des_fp(fp: str, f: dict) -> str | None:
    rw = f.get("rechenwege")
    if isinstance(rw, dict):
        for k, v in rw.items():
            if v == fp:
                return k
    return None


def dauerhaft_gueltig(fp: str | None, start: datetime | None, fs: list[dict], sport: str | None = None) -> bool:
    """Bleibt ein Ergebnis mit dem Stand `fp` fuer eine Session mit diesem Start dauerhaft gueltig? Ja, wenn JEDE spaeter
    angekuendigte Fassung fuer diese Session nicht anders rechnet: entweder aendert sie den Rechenweg der Session gar
    nicht (gleicher Fingerabdruck dieses Rechenwegs wie die Fassung des Ergebnisses, seit 03.12.2026), oder sie rechnet
    erst fuer neuere Sessions anders (Start vor ihrem wirkt_ab; Jan 02.12.2026: Aenderungen „erst ab datum x.y.").
    `sport`: Sportart der Session (fuer Ergebnisse mit dem alten, globalen Fingerabdruck)."""
    if not fp:
        return False
    idx = [i for i, f in enumerate(fs) if f.get("fingerabdruck") == fp or fp in fps_der_fassung(f)]
    if not idx:
        return False
    eigene = fs[idx[0]]
    rw = _rechenweg_des_fp(fp, eigene) or (rechenweg_fuer(sport) if sport is not None or fp == eigene.get("fingerabdruck") else None)
    spaeter = fs[idx[0] + 1:]
    if not spaeter:
        return False
    vorher_rw = (eigene.get("rechenwege") or {}).get(rw) if rw else None
    for f in spaeter:
        jetzt_rw = (f.get("rechenwege") or {}).get(rw) if rw else None
        if vorher_rw and jetzt_rw == vorher_rw:
            continue                        # diese Fassung aendert den Rechenweg der Session nicht
        w = wirkt_ab(f)
        if w is None or start is None or start >= w:
            return False
        vorher_rw = jetzt_rw or vorher_rw
    return True


def zaehlt(eintrag: dict | None, t: datetime | None = None, liste: list[dict] | None = None,
           extra: set[str] | None = None) -> bool:
    """Darf dieser Netz-Eintrag (Stufe-1-Block) in gemeinsame Wertungen? Ohne Fassung: ja. `extra`: zusaetzlich gueltige
    Staende (laufende Events: geltende Fassungen mit auch_laufende_events, wechsel.extra_fps)."""
    g = gueltige(t, liste)
    fp = (eintrag or {}).get("auswertung")
    if g is None or fp in g or (extra and fp in extra):
        return True
    fs = fassungen() if liste is None else liste
    return dauerhaft_gueltig(fp, _start(eintrag or {}), fs, (eintrag or {}).get("sport"))


def historie() -> list[dict]:
    """Federation-Admin › Auswertung: alle Fassungen, neueste oben, mit Optionen und Erklaerung."""
    try:
        from . import serverliste
        signierer = serverliste.signiert_von(serverliste.dokument_paket("fassungen"), "fassungen")
    except Exception:                       # noqa: BLE001
        signierer = None
    out = []
    for f in reversed(fassungen()):
        out.append({k: f.get(k) for k in ("fassung", "fingerabdruck", "angekuendigt", "gilt_ab", "wirkt_ab", "commit",
                                           "auch_laufende_events", "erklaerung", "stichtage", "rechenwege", "geaendert")}
                   | {"notfall": bool(f.get("notfall")), "notfall_gueltig": notfall_gueltig(f),
                      "umschalt_ab": umschalt_ab(f).strftime("%Y-%m-%dT%H:%M:%SZ"), "signiert": signierer})
    return out


def stand(db=None) -> dict:
    """Fuer /fed/v1/info und den Admin: Profil, Teile, Fingerabdruck, Fortschritt, aktuelle/naechste Fassung."""
    profil = {k: os.environ.get(k, "") for k in PROFIL}
    fp = code_fingerabdruck()
    out = {"profil": profil, "teile": _teile_code(), "fingerabdruck": fp, "erzwungen": im_netz(),
           "rechenwege": rechenweg_fingerabdruecke()}
    fs = fassungen()
    if fs:
        jetzt = datetime.now(timezone.utc)
        g = gueltige(jetzt, fs) or set()
        akt = [f for f in fs if _zeit(f["gilt_ab"]) <= jetzt]
        neu = [f for f in fs if _zeit(f["gilt_ab"]) > jetzt]
        out["fassung"] = {"aktuell": akt[-1].get("fassung") if akt else None,
                          "naechste": ({"fassung": neu[0].get("fassung"), "gilt_ab": neu[0]["gilt_ab"],
                                        "fingerabdruck": neu[0]["fingerabdruck"]} if neu else None),
                          "gueltig": fp in g}
    if db is not None:
        try:
            out["eigene"] = eigener_stand(db)
        except Exception:                   # noqa: BLE001
            db.rollback()
    return out
