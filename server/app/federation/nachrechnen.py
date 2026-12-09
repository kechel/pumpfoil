"""Eigene Sessions mit dem aktuellen Auswertungsstand nachrechnen (02.12.2026).

Jan, 02.12.2026: „aber warum merken die nodes das nicht selber? kann ja nicht sein das wir das manuell anstossen
muessen". Bisher rechnete nur `scripts/federation/auswertung-nachziehen.py` (von Hand) die eigenen Sessions nach einem
Update der gemeinsamen Auswertung nach — node1 hatte danach 1 von 1016 Sessions mit dem neuen Stand. Jetzt:

* **gemeinsamer Code** fuer beide Wege: `offene()` (welche eigenen Sessions sind noch nicht mit dem aktuellen
  Fingerabdruck gerechnet, `fed_auswertung_je_session`), `aufteilen()` (nur Sessions mit GPS-Rohdaten werden gerechnet,
  die anderen als `ohne-rohdaten` markiert — sie lieferten ein leeres Ergebnis), `eine()` (run_analysis, committet
  selbst). Das Hand-Skript nutzt dieselben Funktionen.
* **Abgleich-Takt** (sync.py, Schritt `nachrechnen`): `schritt()` rechnet je Takt eine kleine Portion
  (`FED_NACHRECHNEN_BUDGET` = 15 s, hoechstens `FED_NACHRECHNEN_PORTION` = 100 Sessions; mindestens eine) mit
  niedriger Prioritaet (nice) — der Takt laeuft alle 20 s als eigener Prozess, 1.000 Sessions sind so in wenigen Stunden
  durch, ohne dass ein Takt die anderen Schritte lange aufhaelt.

Wann NICHT (konservativ, `freigabe()` sagt warum):

* nur Federation-Knoten (`konfig.aktiv()`), abschaltbar mit `FED_AUTO_NACHRECHNEN=0`;
* **erst ab `gilt_ab`** der Fassung, die den aktuellen Fingerabdruck traegt (Jan, 02.12.2026: sonst stellt ein Knoten,
  der frueh deployt, eine Woche vor den anderen alles um und die gemeinsamen Bestenlisten waeren gemischt); bis dahin
  Vorrechnen in die Schattenkopie. Neue Sessions rechnet der Knoten ohnehin mit dem aktuellen Code. Ohne passende
  Fassung: gar nicht. Gilt seit 02.12.2026 auch vor dem Livegang (dort nur ohne 7-Tage-Mindestvorlauf);
* **laufende Events**: Sessions, deren Start in den Zeitraum eines laufenden Events faellt (federationsweit begonnen und
  nicht endgueltig, `fedweit._laufende_pakete`; eigenes globales Event begonnen und nicht eingefroren, bis 2 Tage nach dem
  Ende), werden zurueckgestellt und folgen nach dessen Ende — nur sie koennen ein Event-Ergebnis verschieben. Alle anderen
  rechnet der Knoten sofort (Jan 02.12.2026: das vierwoechige Advents-Event hielt sonst das ganze Nachrechnen an);
* **Last**: Last-Mittel (1 min) je CPU ueber `FED_NACHRECHNEN_LAST` (Vorgabe 0,6 — die Grenze fuer pumpfoil.org; Testknoten
  duerfen 1.0 setzen) → dieser Takt rechnet nichts.

Sessions, die run_analysis nicht mit dem neuen Stand speichert (festgehaltene Auswertung `auswertung_fest`, Fehler),
kommen in `fed-nachrechnen-ausgelassen.json` (je Fingerabdruck) und werden fuer diesen Stand nicht wieder versucht —
sonst haengt der Schritt an einer kaputten Session fest. Admin › Federation › Uebersicht zeigt den Stand (`status()`).
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import konfig, netzprofil

log = logging.getLogger(__name__)

# Seit 02.12.2026 begrenzt das ZEITBUDGET, nicht die Stueckzahl (Jan: „warum ist das so langsam?" — mit 3 je Takt
# rechnete ein Knoten ~1,3 s je Session nur ~4 s und wartete dann ~18 s auf den naechsten Takt, 8 Sessions/min). Die
# Lastgrenze (FED_NACHRECHNEN_LAST) bleibt der Waechter.
PORTION = 100               # hoechstens so viele Sessions je Takt (FED_NACHRECHNEN_PORTION)
BUDGET_S = 15.0             # Sekunden je Takt (FED_NACHRECHNEN_BUDGET); die erste Session wird immer fertig gerechnet
LAST_JE_CPU = 0.6           # FED_NACHRECHNEN_LAST
SUCHE = 200                 # so viele offene Kandidaten je Takt ansehen (Rohdaten-Pruefung im Dateisystem)
NOTFALL_FAKTOR = 4          # Notfall-Fassung: so viel mehr je Takt (Last-Grenze bleibt, Memory federation-last-grenzen)
UMSCHALT_STAPEL = 300       # Schatten je Takt uebernehmen (je Session ein UPDATE — Sekunden, nicht Stunden)


def ziel_fassung(fp: str | None = None) -> dict | None:
    """Die Fassung, die den aktuellen Code-Stand traegt (die zuletzt angekuendigte mit diesem Fingerabdruck)."""
    fp = fp or netzprofil.code_fingerabdruck()
    passend = [f for f in netzprofil.fassungen() if f.get("fingerabdruck") == fp]
    return passend[-1] if passend else None


def _env_float(name: str, vorgabe: float) -> float:
    try:
        return float(os.environ.get(name, "") or vorgabe)
    except ValueError:
        return vorgabe


def eingeschaltet() -> bool:
    return (os.environ.get("FED_AUTO_NACHRECHNEN", "1") or "1").strip().lower() not in ("0", "aus", "false", "no", "nein")


# ------------------------------------------------------------------ gemeinsamer Kern (auch auswertung-nachziehen.py)
def _utc(t):
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# Garmin Connect (09.12.2026, app/garmin_teilbar.py): die ausgeblendete eigene Aufnahme in einer sichtbaren
# Garmin-Connect-Session wird mitgerechnet — aus ihr kommen die Netz-Daten (nur mit Schalter FED_GARMIN_NUR_EIGENE).
def _garmin_eigene_sql() -> str:
    from .. import garmin_teilbar
    if not garmin_teilbar.an():
        return ""
    return (" OR (s.merged_into IS NOT NULL AND s.session_uuid NOT LIKE 'garmin-%' AND EXISTS (SELECT 1 FROM sessions g "
            "WHERE g.id = s.merged_into AND g.deleted = false AND g.session_uuid LIKE 'garmin-%'))")


def offene(db, fp: str | None = None, limit: int | None = None, nur_ids=None, ohne_event: bool = False,
           nur_vor_wirkt_ab: bool = False) -> list[int]:
    """Eigene, nicht geloeschte Sessions mit Auswertung, die NICHT mit `fp` (Vorgabe: aktueller Stand) gerechnet sind und
    nicht als ohne Rohdaten markiert. Neueste zuerst (die zaehlen in Bestenlisten am ehesten). `nur_ids` = Tests.
    Seit 02.12.2026 nur Sessions ab `wirkt_ab` der Fassung dieses Stands: aeltere rechnet der neue Code genauso wie der
    alte (analysis/stichtage.py), sie bleiben mit ihrem Stand dauerhaft gueltig (netzprofil.dauerhaft_gueltig).
    Aeltere zaehlen aber DOCH als offen, wenn ihr Stand selbst nicht dauerhaft gueltig ist (Jan 02.12.2026: Sessions, die
    eine fruehere RUECKWIRKENDE Fassung noch nicht bekommen hatten — sonst blieben sie fuer immer auf dem uralten Stand).
    `nur_vor_wirkt_ab`: nur diese aelteren (`vorab()`)."""
    _GARMIN_EIGENE = _garmin_eigene_sql()
    fp = fp or netzprofil.code_fingerabdruck()
    f = ziel_fassung(fp)
    w = netzprofil.wirkt_ab(f) if f else None
    # Seit 03.12.2026 je Rechenweg (Sportart): offen ist eine Session, deren gespeicherter Stand nicht der aktuelle IHRES
    # Rechenwegs ist — eine Aenderung nur an Snowboard macht keine Pumpfoil-Session offen.
    sql = (f"SELECT s.id, s.started_at, j.fingerabdruck, s.sport_class FROM sessions s "
           f"JOIN analysis_results a ON a.session_id = s.id LEFT JOIN {netzprofil.TABELLE} j ON j.session_id = s.id "
           "WHERE (s.deleted = false" + _GARMIN_EIGENE + ") AND (j.fingerabdruck IS NULL OR j.fingerabdruck <> :o)")
    p: dict = {"o": netzprofil.OHNE_ROHDATEN}
    if nur_ids is not None:
        sql += " AND s.id = ANY(:n)"
        p["n"] = sorted({int(i) for i in nur_ids}) or [-1]
    sql += " ORDER BY s.id DESC"
    eigen_fp = fp == netzprofil.code_fingerabdruck()      # Tests geben einen eigenen Stand vor: dann global vergleichen
    zeilen = [z for z in db.execute(text(sql), p)
              if z[2] != (netzprofil.fp_fuer(z[3]) if eigen_fp else fp)]
    # Dauerhaft gueltig bleibt ein Ergebnis, wenn keine spaetere Fassung fuer diese Session anders rechnet — weil sie erst
    # fuer neuere Sessions gilt (wirkt_ab) ODER den Rechenweg der Session gar nicht aendert (03.12.2026). Immer pruefen,
    # auch bei rueckwirkenden Fassungen: sonst waere bei einer Snowboard-Fassung jede Pumpfoil-Session mit aelterem Stand offen.
    fs = netzprofil.fassungen()
    gueltig: dict = {}

    def _bleibt(z) -> bool:
        st = _utc(z[1]) if z[1] is not None else None
        k = (z[2], netzprofil.rechenweg_fuer(z[3]), netzprofil.stichtag_lage(st, fs))
        if k not in gueltig:
            gueltig[k] = netzprofil.dauerhaft_gueltig(z[2], st, fs, z[3])
        return gueltig[k]
    zeilen = [z for z in zeilen if not _bleibt(z)]
    if nur_vor_wirkt_ab:
        zeilen = [z for z in zeilen if w is not None and (z[1] is None or _utc(z[1]) < w)]
    if ohne_event:
        fenster = _event_fenster(db, fp) or []
        zeilen = [z for z in zeilen if not im_event(z[1], fenster)]
    ids = [z[0] for z in zeilen]
    return ids[:int(limit)] if limit else ids


def vorab(db, fp: str | None = None) -> list[int]:
    """Offene Sessions VOR wirkt_ab der Fassung dieses Stands, die SCHON JETZT endgueltig gerechnet werden duerfen: fuer sie
    rechnet der neue Code laut Fassung genauso wie die vorige — gilt die vorige schon, ist das Ergebnis sofort gueltig und
    wird von keiner angekuendigten Analyse mehr ueberschrieben (Jan 02.12.2026: „erst die neu rechnen die am laengsten
    nicht von einer neuen analyse ueberschrieben werden"). Gilt die vorige noch nicht: leer (dann Schatten wie alle)."""
    fp = fp or netzprofil.code_fingerabdruck()
    f = ziel_fassung(fp)
    if f is None or netzprofil.wirkt_ab(f) is None:
        return []
    fs = netzprofil.fassungen()
    i = next((k for k, x in enumerate(fs) if x is f or x.get("fassung") == f.get("fassung")), None)
    if i:
        if netzprofil.umschalt_ab(fs[i - 1]) > datetime.now(timezone.utc):
            return []
    weg = ausgelassen(fp)
    return [x for x in offene(db, fp, ohne_event=True, nur_vor_wirkt_ab=True) if x not in weg]


def hat_rohdaten(session_uuid: str | None) -> bool:
    from .. import storage
    try:
        d = storage.session_dir(session_uuid) / "gps"
    except (ValueError, TypeError):
        return False
    return d.is_dir() and any(d.iterdir())


def aufteilen(db, ids: list[int]) -> tuple[list[int], list[int]]:
    """-> (mit GPS-Rohdaten, ohne). Die ohne werden als `ohne-rohdaten` markiert (und committet): nie neu rechnen — ein
    leeres Ergebnis ueberschriebe einen gueltigen alten Stand (s. scripts/reanalyse-alle.py)."""
    if not ids:
        return [], []
    uuid = dict(db.execute(text("SELECT id, session_uuid FROM sessions WHERE id = ANY(:i)"), {"i": list(ids)}).all())
    mit, ohne = [], []
    for sid in ids:
        (mit if hat_rohdaten(uuid.get(sid)) else ohne).append(sid)
    if ohne:
        db.execute(text(f"INSERT INTO {netzprofil.TABELLE} (session_id, fingerabdruck, at) VALUES (:s, :f, now()) "
                        "ON CONFLICT (session_id) DO UPDATE SET fingerabdruck = EXCLUDED.fingerabdruck, at = now()"),
                   [{"s": s, "f": netzprofil.OHNE_ROHDATEN} for s in ohne])
        db.commit()
    return mit, ohne


def _rechnen(db, s) -> None:
    """Eine Session neu auswerten (Analyse-Pipeline unveraendert; run_analysis committet selbst, beim Flush merkt
    netzprofil den Fingerabdruck)."""
    from ..analysis import run_analysis
    run_analysis(db, s, final=True)
    db.commit()


def eine(sid: int, fp: str, sitzung=None) -> str:
    """Eine Session in eigener DB-Sitzung neu rechnen -> "ok" | "weg" | "nicht_gespeichert" | "fehler: ...".
    "nicht_gespeichert": run_analysis hat nichts mit dem Stand `fp` gespeichert (festgehaltene Auswertung, keine
    Rohdaten mehr) — gehoert auf die Ausgelassen-Liste."""
    from .. import models
    if sitzung is None:
        from ..db import SessionLocal as sitzung
    try:
        with sitzung() as db:
            s = db.get(models.Session, sid)
            if s is None:
                return "weg"
            if s.deleted:                   # eigene Aufnahme in einer Garmin-Connect-Session (garmin_teilbar)?
                from .. import garmin_teilbar
                g = garmin_teilbar.ziel_von_eigener(db, s) if garmin_teilbar.an() else None
                if g is None:
                    return "weg"
                garmin_teilbar.nachziehen(db, g)
                db.refresh(s)
                soll = netzprofil.fp_fuer(s.sport_class) if fp == netzprofil.code_fingerabdruck() else fp
                ist = netzprofil.je_session(db, [sid]).get(sid)
                return "ok" if ist in (soll, netzprofil.fp_fuer(s.sport_class)) else "nicht_gespeichert"
            soll = netzprofil.fp_fuer(s.sport_class) if fp == netzprofil.code_fingerabdruck() else fp
            _rechnen(db, s)
            ist = netzprofil.je_session(db, [sid]).get(sid)
            # die Sportart-Automatik kann die Sportart beim Rechnen aendern -> dann der Stand des neuen Rechenwegs
            return "ok" if ist in (soll, netzprofil.fp_fuer(s.sport_class)) else "nicht_gespeichert"
    except Exception as ex:                 # noqa: BLE001 — eine kaputte Session haelt den Rest nie auf
        log.exception("nachrechnen: Session %s fehlgeschlagen", sid)
        return f"fehler: {type(ex).__name__}: {ex}"


# ------------------------------------------------------------------ Ausgelassen-Liste (je Fingerabdruck)
def _ausgelassen_pfad():
    from ..config import get_settings
    return get_settings().data_dir / "fed-nachrechnen-ausgelassen.json"


def ausgelassen(fp: str) -> set[int]:
    try:
        d = json.loads(_ausgelassen_pfad().read_text())
        return {int(i) for i in d.get("ids") or []} if d.get("fp") == fp else set()
    except (OSError, ValueError, AttributeError):
        return set()


def _auslassen(fp: str, neu: set[int]) -> None:
    ids = ausgelassen(fp) | set(neu)
    p = _ausgelassen_pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fp": fp, "ids": sorted(ids)}))
    os.replace(tmp, p)


# ------------------------------------------------------------------ Freigabe (wann ueberhaupt)
def _zeit(s) -> datetime | None:
    return netzprofil._zeit(s)


def _event_fenster(db, fp: str | None = None) -> list[tuple[datetime, datetime]] | None:
    """Zeitraeume laufender Events: federationsweite (begonnen, nicht endgueltig) und eigene globale (begonnen, nicht
    eingefroren, bis 2 Tage nach dem Ende). None = nicht pruefbar (dann im Zweifel gar nicht nachrechnen).

    Jan 02.12.2026: das Advents-Event laeuft vier Wochen — eine globale Pause hielt das Nachrechnen so lange an. Seitdem
    werden NUR Sessions zurueckgestellt, die in den Zeitraum eines laufenden Events fallen (nur die koennen ein
    Event-Ergebnis verschieben); alle anderen rechnet der Knoten sofort nach."""
    from .. import models
    from . import fedweit
    out: list[tuple[datetime, datetime]] = []
    # Einzige Ausnahme (Jan 02./03.12.2026): eine signierte Fassung mit auch_laufende_events -> keine Event-Sperre. Einen
    # Knopf je Event gibt es nicht mehr — es gilt immer die erlaubte Fassung, auch im Notfall (dann nur ohne Vorlauf).
    f = ziel_fassung(fp) if fp else None
    if f and f.get("auch_laufende_events"):
        return []
    try:
        for _g, _eid, d in fedweit._laufende_pakete(db):
            a, b = _zeit(d.get("start")), _zeit(d.get("ende"))
            if a and b:
                out.append((a, b))
            else:
                return None
    except Exception:                       # noqa: BLE001 — im Zweifel: nicht pruefbar
        db.rollback()
        log.exception("nachrechnen: laufende Events nicht pruefbar")
        return None
    jetzt = datetime.now(timezone.utc)
    E = models.TeamEvent
    for e in db.query(E).filter(E.global_event.is_(True), E.geloescht_am.is_(None), E.eingefroren_am.is_(None),
                                E.start <= jetzt, E.ende >= jetzt - timedelta(days=2)):
        a = e.start if e.start.tzinfo else e.start.replace(tzinfo=timezone.utc)
        b = e.ende if e.ende.tzinfo else e.ende.replace(tzinfo=timezone.utc)
        out.append((a, b))
    return out


def im_event(started_at, fenster: list[tuple[datetime, datetime]]) -> bool:
    if started_at is None:
        return False
    t = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
    return any(a <= t <= b for a, b in fenster)


def _event_laeuft(db) -> bool:
    """Laufendes federationsweites Event (begonnen, nicht endgueltig) oder eigenes globales Event, das begonnen hat und
    noch nicht eingefroren ist (hoechstens bis 2 Tage nach dem Ende)."""
    from .. import models
    from . import fedweit
    try:
        if fedweit._laufende_pakete(db):
            return True
    except Exception:                       # noqa: BLE001 — im Zweifel: Event laeuft
        db.rollback()
        log.exception("nachrechnen: laufende Events nicht pruefbar")
        return True
    jetzt = datetime.now(timezone.utc)
    E = models.TeamEvent
    q = db.query(E).filter(E.global_event.is_(True), E.geloescht_am.is_(None), E.eingefroren_am.is_(None),
                           E.start <= jetzt, E.ende >= jetzt - timedelta(days=2))
    return bool(db.query(q.exists()).scalar())


# ------------------------------------------------------------------ Last: Anzeige + Regler (Admin › Federation)
# Jan 02.12.2026: „lass uns das genau an dieser stelle auch einstellbar machen und die systemauslastung anzeigen, und
# dann mit einem regler oder so hoch/runter stellen koennen" — „also ram & cpu last oder?". Zwei Grenzen je Knoten
# (data/fed-nachrechnen.json, vom Admin gesetzt; sonst .env): CPU (Last-Mittel 1 min je Kern, in %) und RAM (belegt in
# %). Der Takt rechnet nur darunter; das Zeitbudget je Takt waechst mit der CPU-Grenze. FED_NACHRECHNEN_CPU_MAX deckelt
# den Regler (pumpfoil.org: 60, Memory federation-last-grenzen; Testknoten duerfen 100).
RAM_PCT = 85


def _einstellung_pfad():
    from ..config import get_settings
    return get_settings().data_dir / "fed-nachrechnen.json"


def cpu_max() -> int:
    return int(min(100, max(10, _env_float("FED_NACHRECHNEN_CPU_MAX", 100))))


def einstellung() -> dict:
    """{cpu_pct, ram_pct, cpu_max, quelle: admin|vorgabe}."""
    cpu = round(_env_float("FED_NACHRECHNEN_LAST", LAST_JE_CPU) * 100)
    ram = round(_env_float("FED_NACHRECHNEN_RAM", RAM_PCT))
    quelle = "vorgabe"
    try:
        d = json.loads(_einstellung_pfad().read_text())
        cpu, ram, quelle = int(d.get("cpu_pct", cpu)), int(d.get("ram_pct", ram)), "admin"
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return {"cpu_pct": max(10, min(cpu, cpu_max())), "ram_pct": max(30, min(ram, 95)), "cpu_max": cpu_max(), "quelle": quelle}


def einstellung_setzen(cpu_pct: int, ram_pct: int) -> dict:
    pf = _einstellung_pfad()
    tmp = pf.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cpu_pct": max(10, min(int(cpu_pct), cpu_max())), "ram_pct": max(30, min(int(ram_pct), 95))}))
    os.replace(tmp, pf)
    return einstellung()


def _ram_pct() -> tuple[float, int] | None:
    try:
        m = {}
        for z in open("/proc/meminfo"):
            k, v = z.split(":", 1)
            m[k] = int(v.split()[0])
        return 100.0 * (m["MemTotal"] - m["MemAvailable"]) / m["MemTotal"], m["MemTotal"] // 1024
    except (OSError, KeyError, ValueError, ZeroDivisionError):
        return None


def system(db=None) -> dict:
    """Auslastung jetzt + Rechenrate der letzten 10 min (gerechnet + vorgerechnet je Minute)."""
    cpus = max(os.cpu_count() or 1, 1)
    out: dict = {"cpus": cpus}
    try:
        l1, l5, l15 = os.getloadavg()
        out["cpu_pct"] = [round(100 * x / cpus) for x in (l1, l5, l15)]
    except (OSError, AttributeError):
        pass
    r = _ram_pct()
    if r:
        out["ram_pct"], out["ram_mb"] = round(r[0]), r[1]
    if db is not None:
        try:
            n = db.execute(text(f"SELECT count(*) FROM {netzprofil.TABELLE} WHERE at > now() - interval '10 minutes'")).scalar() or 0
            n += db.execute(text("SELECT count(*) FROM fed_schatten WHERE gerechnet_at > now() - interval '10 minutes'")).scalar() or 0
            out["je_min"] = round(n / 10, 1)
        except Exception:                   # noqa: BLE001
            db.rollback()
    return out


def _budget() -> float:
    if os.environ.get("FED_NACHRECHNEN_BUDGET"):
        return _env_float("FED_NACHRECHNEN_BUDGET", BUDGET_S)
    return 5.0 + 20.0 * einstellung()["cpu_pct"] / 100       # 10 % -> 7 s, 60 % -> 17 s, 100 % -> 25 s


def _last_zu_hoch() -> bool:
    e = einstellung()
    try:
        if os.getloadavg()[0] / max(os.cpu_count() or 1, 1) > e["cpu_pct"] / 100:
            return True
    except (OSError, AttributeError):
        pass
    r = _ram_pct()
    return bool(r and r[0] > e["ram_pct"])


def freigabe(db, fp: str | None = None, jetzt: datetime | None = None) -> tuple[bool, str, str | None]:
    """Darf dieser Knoten JETZT nachrechnen? -> (ja, grund, ab). grund: "frei" | "aus" | "kein_knoten" | "vor_gilt_ab"
    (ab = gilt_ab der Fassung) | "keine_fassung" | "event" | "last". Die Last wird nur geprueft, wenn sonst alles frei ist."""
    if not konfig.aktiv():
        return False, "kein_knoten", None
    if not eingeschaltet():
        return False, "aus", None
    fp = fp or netzprofil.code_fingerabdruck()
    jetzt = jetzt or datetime.now(timezone.utc)
    # Alte Sessions erst ab gilt_ab der Fassung mit diesem Stand umstellen (Vereinbarung) — alle Knoten stellen dann
    # gemeinsam um, die Bestenlisten sind nie gemischt. Vor gilt_ab bleibt der alte Stand (noch gueltig bis 30 Tage nach
    # gilt_ab), der neue wird in die Schattenkopie vorgerechnet. Seit 02.12.2026 auch VOR dem Livegang (Jan: „die
    # vor-livegang variante brauchen wir dann jetzt ja garnicht mehr, wir koennen das ja jetzt steuern") — sofort heisst
    # einfach gilt_ab = jetzt; vor dem Livegang entfaellt nur der 7-Tage-Mindestvorlauf (netzprofil.umschalt_ab).
    f = ziel_fassung(fp)
    if f is None:
        return False, "keine_fassung", None
    ab = netzprofil.umschalt_ab(f)              # gilt_ab, nach dem Livegang fruehestens 7 Tage nach Ankuendigung (ausser Notfall)
    if jetzt < ab:
        return False, "vor_gilt_ab", ab.strftime("%Y-%m-%dT%H:%M:%SZ")
    if _event_fenster(db, fp) is None:
        return False, "event", None             # nicht pruefbar -> im Zweifel nicht
    if _last_zu_hoch():
        return False, "last", None
    return True, "frei", None


# ------------------------------------------------------------------ Abgleich-Takt
# ------------------------------------------------------------------ mehrere Kerne (02.12.2026)
# Jan: „parallelisiert das ueberhaupt auf mehrere cpus?" — nein, bis dahin ein Prozess, Session fuer Session (auf 8
# Kernen 11 % Last, der CPU-Regler je Kern griff nie). Jetzt: N Rechenprozesse (fork, nur fuer diesen Takt) =
# Kerne x CPU-Grenze, begrenzt durch freien RAM (RAM_JE_PROZESS_MB, Schaetzung) — neue Sessions werden nur gestartet,
# solange Zeitbudget und RAM-Grenze reichen. Bei N = 1 (1-Kern-Knoten, Tests) alles wie bisher im selben Prozess.
RAM_JE_PROZESS_MB = 600


def prozesse() -> int:
    v = os.environ.get("FED_NACHRECHNEN_PROZESSE")
    if v:
        return max(1, int(_env_float("FED_NACHRECHNEN_PROZESSE", 1)))
    if "PYTEST_CURRENT_TEST" in os.environ:
        return 1                            # Tests ersetzen Funktionen per monkeypatch — die gelten nur hier
    cpus = max(os.cpu_count() or 1, 1)
    n = int(cpus * einstellung()["cpu_pct"] / 100)
    r = _ram_pct()
    if r:
        frei_mb = r[1] * (einstellung()["ram_pct"] - r[0]) / 100
        n = min(n, int(frei_mb // RAM_JE_PROZESS_MB))
    return max(1, min(n, cpus))


def _kind_start() -> None:
    """Im Rechenprozess: geerbte DB-Verbindungen des Takt-Prozesses nicht benutzen (SQLAlchemy nach fork)."""
    # sklearn/numpy: je Prozess EIN Thread. Die Umgebungsvariablen wirken fuer Bibliotheken, die erst hier geladen
    # werden (sklearns OpenMP laedt bei der ersten Vorhersage — threadpoolctl allein griff deshalb nicht: 3 Prozesse x
    # 8 Threads = Last 14 auf 8 Kernen, 02.12.2026); _ein_thread() fuer die schon geladenen.
    # LOKY_MAX_CPU_COUNT: Modelle mit n_jobs=-1 verteilen jede Vorhersage per joblib auf ALLE Kerne (die Analyse bleibt
    # unveraendert; joblib liest die Grenze bei jedem Aufruf).
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "LOKY_MAX_CPU_COUNT"):
        os.environ[k] = "1"
    from ..db import engine
    engine.dispose(close=False)
    _ein_thread()


def _ein_thread() -> None:
    try:
        from threadpoolctl import threadpool_limits
        threadpool_limits(1)
    except Exception:                       # noqa: BLE001
        pass


def _ram_voll() -> bool:
    r = _ram_pct()
    return bool(r and r[0] > einstellung()["ram_pct"])


def _verteilen(fn, aufgaben: list[tuple], anzahl: int, budget_s: float, n: int | None = None):
    """fn(*aufgabe) fuer die Aufgaben der Reihe nach, mit n Prozessen -> (aufgabe, ergebnis | Exception) in der
    Reihenfolge des Fertigwerdens. Neue Aufgaben nur, solange weniger als `anzahl` gestartet, das Zeitbudget nicht um
    und der RAM unter der Grenze ist; die erste startet immer. Laufende werden fertig gerechnet."""
    n = prozesse() if n is None else n
    t0 = time.monotonic()
    if n <= 1 or len(aufgaben) <= 1:
        # auch im selben Prozess nur EIN Kern: sonst belegt schon eine Session per joblib (n_jobs=-1) ~4 Kerne
        # (gemessen node3, 02.12.2026) — der CPU-Regler waere nicht eingehalten. Nur der Takt-Prozess rechnet hier.
        os.environ["LOKY_MAX_CPU_COUNT"] = "1"
        _ein_thread()
        for k, a in enumerate(aufgaben):
            if k >= anzahl or (k and time.monotonic() - t0 >= budget_s):
                break
            try:
                yield a, fn(*a)
            except Exception as ex:         # noqa: BLE001
                yield a, ex
        return
    import multiprocessing as mp
    with mp.get_context("fork").Pool(min(n, len(aufgaben)), initializer=_kind_start) as pool:
        laufend: dict = {}
        rest = iter(aufgaben)
        gestartet = 0

        def nachlegen() -> None:
            nonlocal gestartet
            while (len(laufend) < n and gestartet < anzahl
                   and (gestartet == 0 or (time.monotonic() - t0 < budget_s and not _ram_voll()))):
                a = next(rest, None)
                if a is None:
                    return
                laufend[pool.apply_async(fn, a)] = a
                gestartet += 1
        nachlegen()
        while laufend:
            for r in [r for r in laufend if r.ready()]:
                a = laufend.pop(r)
                try:
                    erg = r.get()
                except Exception as ex:     # noqa: BLE001
                    erg = ex
                yield a, erg
            nachlegen()
            time.sleep(0.05)


def _job_direkt(sid: int, fp: str) -> str:
    r = eine(sid, fp)
    _ein_thread()                           # nach dem ersten Laden der Modelle auch fuer die naechsten Sessions
    return r


def _job_schatten(sid: int) -> str:
    """-> Schnappschuss als JSON, "" wenn nichts Neues/Fehler (Schatten merkt die Session dann leer vor)."""
    from ..analysis import schatten
    try:
        snap = schatten.rechnen(sid)
    except Exception:                       # noqa: BLE001
        log.exception("schatten: Session %s fehlgeschlagen", sid)
        return ""
    finally:
        _ein_thread()                       # nach dem ersten Laden der Modelle auch fuer die naechsten Sessions
    return schatten.als_json(snap) if snap else ""


def portion(db, fp: str | None = None, anzahl: int | None = None, budget_s: float | None = None, nur_ids=None,
            sitzung=None, events_zuerst: bool = False) -> dict:
    """Bis zu `anzahl` offene Sessions (oder bis das Zeitbudget um ist) neu rechnen -> Zaehler."""
    fp = fp or netzprofil.code_fingerabdruck()
    anzahl = max(1, int(anzahl if anzahl is not None else _env_float("FED_NACHRECHNEN_PORTION", PORTION)))
    budget_s = budget_s if budget_s is not None else _budget()
    weg = ausgelassen(fp)
    kandidaten = [i for i in offene(db, fp, limit=SUCHE + len(weg), nur_ids=nur_ids, ohne_event=True) if i not in weg][:SUCHE]
    if events_zuerst and kandidaten:        # Notfall fuer laufende Events: deren Sessions zuerst
        fenster = _event_fenster(db) or []
        start = dict(db.execute(text("SELECT id, started_at FROM sessions WHERE id = ANY(:i)"), {"i": kandidaten}).all())
        kandidaten.sort(key=lambda i: 0 if im_event(start.get(i), fenster) else 1)
    out = {"gerechnet": 0, "ohne_rohdaten": 0, "ausgelassen": 0, "offen": 0}
    neu_weg: set[int] = set()
    mit, ohne = aufteilen(db, kandidaten) if kandidaten else ([], [])
    ohne_set = set(ohne)
    out["ohne_rohdaten"] = len([i for i in kandidaten if i in ohne_set])
    reihe = [i for i in kandidaten if i not in ohne_set]
    if sitzung is not None:                 # Tests mit eigener Sitzung: im selben Prozess
        fn, aufgaben, n = (lambda i: eine(i, fp, sitzung)), [(i,) for i in reihe], 1
    else:
        fn, aufgaben, n = _job_direkt, [(i, fp) for i in reihe], None
    for (sid, *_), r in _verteilen(fn, aufgaben, anzahl, budget_s, n):
        if isinstance(r, Exception):
            r = f"fehler: {r}"
        if r == "ok":
            out["gerechnet"] += 1
        elif r != "weg":
            neu_weg.add(sid)
            out["ausgelassen"] += 1
    if neu_weg:
        _auslassen(fp, neu_weg)
    out["offen"] = len([i for i in offene(db, fp, nur_ids=nur_ids, ohne_event=True) if i not in (weg | neu_weg)])
    return out


def _merken(db, sid: int, fp: str) -> None:
    db.execute(text(f"INSERT INTO {netzprofil.TABELLE} (session_id, fingerabdruck, at) VALUES (:s, :f, now()) "
                    "ON CONFLICT (session_id) DO UPDATE SET fingerabdruck = EXCLUDED.fingerabdruck, at = now()"),
               {"s": sid, "f": fp})


def schatten_portion(db, fp: str | None = None, anzahl: int | None = None, budget_s: float | None = None,
                     nur_ids=None) -> dict:
    """VOR dem Umschalten (Jan 02.12.2026: „in einer kopie ab 7 tage im voraus schon berechnet und dann nur noch
    umgeschaltet"): offene eigene Sessions (ab wirkt_ab) mit dem neuen Code vorrechnen -> fed_schatten. Angezeigt und ins
    Netz gegeben wird weiter das alte Ergebnis; laufende Events spielen hier keine Rolle (es aendert sich nichts).
    Sessions ohne Rohdaten werden uebersprungen, aber NICHT als ohne-rohdaten markiert (das liesse sie vor dem Stichtag
    aus den gemeinsamen Wertungen fallen) — das tut erst das Umschalten."""
    from ..analysis import schatten
    from .wechsel import FedSchatten
    fp = fp or netzprofil.code_fingerabdruck()
    anzahl = max(1, int(anzahl if anzahl is not None else _env_float("FED_NACHRECHNEN_PORTION", PORTION)))
    budget_s = budget_s if budget_s is not None else _budget()
    db.query(FedSchatten).filter(FedSchatten.fingerabdruck != fp).delete(synchronize_session=False)   # alter Stand
    db.commit()
    schon = {i for (i,) in db.query(FedSchatten.session_id)}
    weg = ausgelassen(fp)
    uuid = {}
    kandidaten = [i for i in offene(db, fp, nur_ids=nur_ids) if i not in schon and i not in weg]
    # Scheitert das Vorrechnen, kommt die Session NICHT auf die Ausgelassen-Liste (die gilt auch fuers direkte Rechnen):
    # ein leerer Schnappschuss merkt sie vor, am Stichtag rechnet umschalten()/portion() sie frisch.
    if kandidaten:
        uuid = dict(db.execute(text("SELECT id, session_uuid FROM sessions WHERE id = ANY(:i)"),
                               {"i": kandidaten[:SUCHE]}).all())
    out = {"vorgerechnet": 0, "ohne_rohdaten": 0, "ausgelassen": 0}
    reihe = []
    for sid in kandidaten[:SUCHE]:
        if hat_rohdaten(uuid.get(sid)):
            reihe.append((sid,))
        else:
            out["ohne_rohdaten"] += 1
    for (sid,), js in _verteilen(_job_schatten, reihe, anzahl, budget_s):
        js = js if isinstance(js, str) else ""
        db.merge(FedSchatten(session_id=sid, fingerabdruck=fp, schnappschuss_json=js, gerechnet_at=datetime.now(timezone.utc)))
        db.commit()
        out["vorgerechnet" if js else "ausgelassen"] += 1
    return out


def umschalten(db, fp: str | None = None, stapel: int | None = None) -> dict:
    """Am Umschalt-Zeitpunkt: vorgerechnete Schatten in Stapeln als echte Ergebnisse uebernehmen (schnell). Sessions im
    Zeitraum laufender Events bleiben (ausser Ausnahme, _event_fenster); veraltete Schatten (Session seither geaendert)
    werden verworfen — diese Sessions rechnet portion() danach frisch."""
    from .. import models
    from ..analysis import schatten
    from .wechsel import FedSchatten, schnappschuss_laden
    fp = fp or netzprofil.code_fingerabdruck()
    stapel = int(stapel or UMSCHALT_STAPEL)
    fenster = _event_fenster(db, fp) or []
    zeilen = (db.query(FedSchatten, models.Session).join(models.Session, models.Session.id == FedSchatten.session_id,
                                                          isouter=True)
              .filter(FedSchatten.fingerabdruck == fp).order_by(FedSchatten.session_id.desc()).all())
    out = {"umgeschaltet": 0, "veraltet": 0, "im_event": 0}
    for z, s in zeilen:
        if out["umgeschaltet"] + out["veraltet"] >= stapel:
            break
        if s is not None and not s.deleted and im_event(s.started_at, fenster):
            out["im_event"] += 1
            continue
        snap = schnappschuss_laden(z)
        if s is not None and not s.deleted and snap and schatten.aktuell(s, snap):
            rw_fp = netzprofil.fp_fuer(s.sport_class)   # Rechenweg, mit dem der Schatten gerechnet wurde (vor dem Anwenden)
            schatten.anwenden(db, s, snap, commit=False)
            _merken(db, s.id, rw_fp)
            out["umgeschaltet"] += 1
        else:
            out["veraltet"] += 1
        db.delete(z)
    db.commit()
    return out


def schritt(db) -> dict | str:
    """Schritt `nachrechnen` im Abgleich-Takt.
    * vor dem Umschalt-Zeitpunkt der Fassung (nach dem Livegang): VORrechnen in die Schattenkopie;
    * danach: Schatten uebernehmen, Rest (veraltete, ohne Schatten) wie bisher portionsweise neu rechnen;
    * Notfall-Fassung (Wurzel-signiert): sofort, groessere Portion, mit auch_laufende_events laufende Events zuerst."""
    ok, grund, ab = freigabe(db)
    fp = netzprofil.code_fingerabdruck()
    if grund == "vor_gilt_ab":
        if _last_zu_hoch():
            return f"{grund} {ab} (last)"
        # Reihenfolge (Jan 02.12.2026): zuerst, was endgueltig ist (aeltere Sessions, die eine fruehere Fassung noch nicht
        # haben und fuer die der neue Stand gleich rechnet) — direkt gerechnet und angewendet; dann der Schatten. Am
        # gilt_ab wird umgeschaltet und nur noch mit dem neuen Stand gerechnet, nie eine alte Fassung nachgeholt (der Code
        # kennt ohnehin nur den neuen Stand).
        v = vorab(db, fp)
        if v:
            try:
                os.nice(10)
            except (OSError, AttributeError):
                pass
            out = portion(db, fp, nur_ids=v)
            if out["gerechnet"] or out["ausgelassen"]:
                log.info("Federation: endgueltig vorab %s (Stand %s, Umschalten %s)", out, fp, ab)
            return {"vorab": out, "ab": ab}
        if not [i for i in offene(db, fp) if i not in ausgelassen(fp)]:
            return f"{grund} {ab}"
        try:
            os.nice(10)
        except (OSError, AttributeError):
            pass
        out = schatten_portion(db, fp)
        if out["vorgerechnet"]:
            log.info("Federation: vorgerechnet %s (Stand %s, Umschalten %s)", out, fp, ab)
        return {"schatten": out, "ab": ab}
    if not ok:
        return grund if not ab else f"{grund} {ab}"
    f = ziel_fassung(fp)
    notfall = bool(f and netzprofil.notfall_gueltig(f))
    try:
        os.nice(10)              # der Takt ist ein eigener Prozess und endet nach diesem Schritt (sync.py: zuletzt)
    except (OSError, AttributeError):
        pass
    erg: dict = {}
    u = umschalten(db, fp)
    if u["umgeschaltet"] or u["veraltet"]:
        erg["umgeschaltet"] = u
        log.info("Federation: umgeschaltet %s (Stand %s)", u, fp)
    if [i for i in offene(db, fp, ohne_event=True) if i not in ausgelassen(fp)]:
        faktor = NOTFALL_FAKTOR if notfall else 1
        out = portion(db, fp, anzahl=int(_env_float("FED_NACHRECHNEN_PORTION", PORTION) * faktor),
                      budget_s=_budget() * min(faktor, 2),   # Takt nicht ewig blockieren
                      events_zuerst=bool(notfall and f and f.get("auch_laufende_events")))
        if out["gerechnet"] or out["ausgelassen"]:
            log.info("Federation: nachgerechnet %s (Stand %s%s)", out, fp, ", NOTFALL" if notfall else "")
        erg.update(out)
    return erg or 0


def status(db) -> dict:
    """Admin › Federation › Uebersicht: automatisch nachrechnen an? warum gerade nicht? wie viele ausgelassen?"""
    fp = netzprofil.code_fingerabdruck()
    try:
        ok, grund, ab = freigabe(db, fp)
    except Exception:                       # noqa: BLE001
        db.rollback()
        ok, grund, ab = False, "fehler", None
    alle: set[int] = set()
    try:
        alle = set(offene(db, fp)) - ausgelassen(fp)
        frei = set(offene(db, fp, ohne_event=True))
        im_ev = len(alle - frei)
    except Exception:                       # noqa: BLE001
        db.rollback()
        im_ev = 0
    out = {"an": eingeschaltet() and konfig.aktiv(), "laeuft": ok, "grund": grund, "ab": ab,
           "ausgelassen": len(ausgelassen(fp)), "im_event": im_ev, "system": {**system(db), "prozesse": prozesse()},
           "einstellung": einstellung()}
    # Schattenkopie + Fassung (02.12.2026): x von y vorgerechnet, Umschalten am …, Notfall
    try:
        from .wechsel import FedSchatten
        f = ziel_fassung(fp)
        if f:
            w = netzprofil.wirkt_ab(f)
            out["fassung"] = {"name": f.get("fassung"), "wirkt_ab": w.strftime("%Y-%m-%dT%H:%M:%SZ") if w else None,
                              "umschalt_ab": netzprofil.umschalt_ab(f).strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "notfall": netzprofil.notfall_gueltig(f),
                              "auch_laufende_events": bool(f.get("auch_laufende_events"))}
        # nur offene Sessions zaehlen (Jan 02.12.2026: „precomputed 801 of 795") — direkt gerechnete (neu hochgeladen,
        # vorab endgueltig) behalten ihre Schattenzeile, bis das Umschalten sie als veraltet verwirft
        vor = len({i for (i,) in db.query(FedSchatten.session_id).filter(
            FedSchatten.fingerabdruck == fp, FedSchatten.schnappschuss_json != "")} & alle)
        out["schatten"] = {"vorgerechnet": vor, "noetig": len(alle)}   # alle = noch nicht mit diesem Stand angezeigt
    except Exception:                       # noqa: BLE001
        db.rollback()
    return out
