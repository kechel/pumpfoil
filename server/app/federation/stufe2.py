"""Stufe 2 „Details": je Partner, nur fuer Fahrer, die sie diesem Partner geben.

UMFANG: was die Detailseite beim Partner braucht — Laeufe einzeln (Start, Dauer, Strecke, Geschwindigkeiten, Pumps),
Dauer, Geraet, Pump-Takt, Spur (hoechstens MAX_PUNKTE Punkte; verborgener Ort formtreu nach Point Nemo versetzt).
Seit 11.11.2026 (SYNC-MATRIX Punkt 4) auch: Fotos (nur Adressen, nicht gesperrte; der Partner holt sie selbst als
verkleinerte Kopie, medien.py, und loescht sie, wenn sie hier verschwinden), Video-Links und die Ausruestung als Text
(Foil/Stab/Mast/Board). Keine Rohdaten, keine Zugangsdaten.

WER: Freigabe des Nutzers (fed_freigabe.stufe >= 2) UND der Betreiber erlaubt sie (fed_partner.stufe_max >= 2). Stufe 4
schliesst Stufe 2 ein. Ohne Wahl bleibt es bei Stufe 1 (stufe_max ist nur die Obergrenze).

ARTEN im Log: details, loeschung_details — mit partner_id, gehen NUR an diesen Partner. Geschrieben NACH Stufe 1 im
selben Lauf (ausgabe.aktualisieren), damit beim Partner die Session (Stufe 1) immer vor ihren Details ankommt.
Idempotent wie Stufe 1 (fed_ausgabe art="details", Schluessel "<partner_id>:<session_uuid>").
"""
from __future__ import annotations

import logging
import json

from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base

from .. import models, ortverbergen
from . import kennung
from .modelle import FedAenderung, FedAusgabe, FedFremdSession, FedPartner

S, AR, U = models.Session, models.AnalysisResult, models.User
STUFE = 2
ARTEN = ("details", "loeschung_details")

MAX_PUNKTE = 600     # Spur fuer Stufe 2 ausduennen (eine Detailseite braucht keine Sekundenpunkte)

log = logging.getLogger(__name__)


class FedDetailsWartend(Base):
    """Details, deren Session (Stufe 1) noch nicht da ist (20.11.2026, Lauf 16/17): das Aenderungs- und das Relay-Log
    behalten je Schluessel nur den neuesten Eintrag — beim Abgleich ab Anfang kann ein Detail-Eintrag deshalb VOR seiner
    Session kommen (die Session wurde spaeter noch einmal geaendert). Bisher wurden solche Details verworfen und kamen erst
    mit der naechsten Aenderung wieder. Jetzt warten sie hier und werden angewandt, sobald die Session ankommt (2 Tage)."""
    __tablename__ = "fed_details_wartend"
    partner_id: Mapped[int] = mapped_column(ForeignKey("fed_partner.id", ondelete="CASCADE"), primary_key=True)
    session_uuid: Mapped[str] = mapped_column(String(80), primary_key=True)
    weg: Mapped[str] = mapped_column(String(8), primary_key=True)          # direkt | relay
    art: Mapped[str] = mapped_column(String(24))
    daten_json: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


WARTEN = timedelta(days=2)


def warten(db: Session, p: FedPartner, k: str, weg: str, art: str, d: dict | None) -> None:
    w = db.get(FedDetailsWartend, (p.id, k, weg))
    if d is None:
        if w is not None:
            db.delete(w)
        return
    if w is None:
        db.add(FedDetailsWartend(partner_id=p.id, session_uuid=k, weg=weg, art=art, daten_json=json.dumps(d, default=str)))
        db.flush()                      # ohne Autoflush faende ein folgendes db.get die neue Zeile nicht
    else:
        w.art, w.daten_json, w.at = art, json.dumps(d, default=str), datetime.now(timezone.utc)


def wartende_anwenden(db: Session, p: FedPartner, k: str) -> int:
    """Aus stufe1._session, wenn eine Session neu angelegt wurde."""
    n = 0
    for w in db.query(FedDetailsWartend).filter_by(partner_id=p.id, session_uuid=k).all():
        d = json.loads(w.daten_json)
        db.delete(w)
        db.flush()
        if datetime.now(timezone.utc) - (w.at if w.at.tzinfo else w.at.replace(tzinfo=timezone.utc)) > WARTEN:
            continue
        if w.weg == "direkt":
            einspielen(db, p, w.art, k, d)
        elif "vorgeprueft" in d:                       # A19: ohne Rohbeleg aufgehoben (Puls aus) — nur anwenden
            from .relay2 import _vorgeprueft_anwenden
            _vorgeprueft_anwenden(db, p, k, d)
        else:
            from .relay2 import _details_einspielen, _puls_weiter_ok, anhaengen
            if _details_einspielen(db, p, w.art, k, d) and (w.art != "details" or _puls_weiter_ok(db, p, d)):
                anhaengen(db, p.instanz, w.art, k, d)
        n += 1
    return n


def _spur(track_geojson: str | None, verborgen: bool):
    if not track_geojson:
        return None
    try:
        gj = json.loads(track_geojson)
    except (ValueError, TypeError):
        return None
    if verborgen:
        gj = ortverbergen.geojson_versetzen(gj)      # formtreu nach Point Nemo, wie fuer alle anderen auch
    # Immer als ausgeduennter LineString: track_geojson ist meist ein Feature (11.11.2026: die Detailseite beim Partner
    # stuerzte daran ab), manchmal Multi-/Collection — alles auf eine Punktfolge bringen.
    k = _koordinaten(gj)
    if len(k) < 2:
        return None
    if len(k) > MAX_PUNKTE:
        schritt = len(k) / MAX_PUNKTE
        k = [k[int(i * schritt)] for i in range(MAX_PUNKTE)] + [k[-1]]
    return {"type": "LineString", "coordinates": [[round(float(x[0]), 6), round(float(x[1]), 6)] for x in k]}


def _koordinaten(gj) -> list:
    if not isinstance(gj, dict):
        return []
    t = gj.get("type")
    if t == "Feature":
        return _koordinaten(gj.get("geometry"))
    if t == "FeatureCollection":
        return [p for f in gj.get("features") or [] for p in _koordinaten(f)]
    if t == "LineString":
        return [p for p in gj.get("coordinates") or [] if isinstance(p, (list, tuple)) and len(p) >= 2]
    if t == "MultiLineString":
        return [p for linie in gj.get("coordinates") or [] for p in linie if isinstance(p, (list, tuple)) and len(p) >= 2]
    return []


def medien_frei(M):
    """Filter fuer Medien, die einen Partner erreichen duerfen: nicht gesperrt, nicht im Warteraum neuer Konten.
    Gemeinsam fuer Stufe 2 und den Spiegel (AUFTRAG-1 S3)."""
    return (M.blocked.isnot(True), M.freigabe_offen.isnot(True))


def _medien(db: Session, sids: list[int]) -> dict[int, dict]:
    """Fotos und Videos je Session (gebuendelt).

    01.12.2026 (Jan, Fassung details-netzweit-11: „ausser dem Foil (Stufe 1) reist keine Ausruestung mit … nicht
    mitschicken"): bis heute gingen hier Foil, Stabilisator, Mastlaenge und Brett als `ausruestung` mit den Details hinaus
    — der Zustimmungstext nannte „Ausruestung", Jan wollte das nicht. Jetzt nicht mehr; der Foil steht wie bisher im
    Stufe-1-Block (Stab, Mast, Brett seit 02.12.2026 dort als `ausruestung`). Seit 06.12.2026 auch beim Empfang nicht mehr
    angenommen (ERLAUBT_DETAILS) — kein Knoten schickt sie mehr."""
    from .stufe1 import _abs
    out: dict[int, dict] = {i: {"fotos": [], "videos": []} for i in sids}
    if not sids:
        return out
    for sid, url in (db.query(models.SessionPhoto.session_id, models.SessionPhoto.url)
                     .filter(models.SessionPhoto.session_id.in_(sids), *medien_frei(models.SessionPhoto))   # ungepruefte nie zum Partner
                     .order_by(models.SessionPhoto.id)):
        if url and url.startswith("/media/"):
            out[sid]["fotos"].append(_abs(url))
    for sid, url in (db.query(models.SessionVideo.session_id, models.SessionVideo.youtube_url)
                     .filter(models.SessionVideo.session_id.in_(sids), *medien_frei(models.SessionVideo))
                     .order_by(models.SessionVideo.id)):
        if url and url.startswith("https://"):
            out[sid]["videos"].append(url)
    return out


def _details(s: models.Session, ar: models.AnalysisResult, verborgen: bool, medien: dict | None = None) -> dict:
    """Stufe 2: was die Detailseite beim Partner braucht — Laeufe, Kennzahlen, Spur. Keine Rohdaten, keine Medien."""
    try:
        segs = json.loads(ar.segments_json or "[]")
    except (ValueError, TypeError):
        segs = []
    laeufe = [{"start_s": round((x.get("t_start_session_ms") or 0) / 1000, 1), "dauer_s": x.get("duration_s"),
               "strecke_m": x.get("distance_m"), "max_mps": x.get("max_speed_mps"), "avg_mps": x.get("avg_speed_mps"),
               "pumps": x.get("pumps"),
               # Kennzahlen je Lauf fuer den Vergleich beim Partner (02.12.2026): die Heimat hat sie schon gerechnet; aus
               # den ausgeduennten Spurpunkten (ohne Zeit) liessen sie sich dort nicht sauber nachrechnen
               **{k: x[k] for k in ("max_1s", "max_3s", "max_5s", "min_1s", "min_3s", "min_5s", "longest_glide_s",
                                    "avg_pump_hz") if isinstance(x.get(k), (int, float))}}
              for x in segs if isinstance(x, dict)]
    return {"session_uuid": kennung.netz(s.id), "laeufe": laeufe,      # Protokoll 6: Netz-Kennung (kennung.py)
            "dauer_s": round((s.ended_at - s.started_at).total_seconds()) if s.ended_at and s.started_at else None,
            "geraet": s.device_model, "kadenz_hz": ar.avg_cadence_hz, "spur": _spur(ar.track_geojson, verborgen),
            "lauf_spuren": _lauf_spuren(ar.track_geojson, ar.segments_json, verborgen),
            "lauf_tempo": _lauf_tempo(ar.track_geojson, segs, verborgen, s, ar.sprint_json),
            "vorschau": ar.track_preview,          # kleine Lauf-Form fuer die Feed-Kachel (nur Form, kein Ort)
            "ort_verborgen": verborgen, **(medien or {})}


MAX_LAUF_PUNKTE = 400       # je Lauf; fuer die Heatmap beim Partner (13-m-Zellen) reicht das


def _lauf_tempo(track_geojson: str | None, segs: list, verborgen: bool, sess=None, sprint_json: str | None = None) -> list[dict]:
    """Je LAUF die Punkte mit Tempo und die Stellen der erkannten Pumps — die Karte beim Partner faerbt die Spur nach
    Tempo und setzt Pump-Marker wie lokal (Jan 20.11.2026: „lieber den track dann mit speed-einfaerbung und pumpmarkern,
    das ist doch die gleiche info wie diese grafik"). Seit 20.11.2026 traegt sie auch Pump-Takt und Puls je Punkt — die
    Partner-Karte faerbt wahlweise nach Tempo, Puls oder Pump-Takt wie lokal; die fruehere Kurve je Lauf (`kurven`) ist
    entfallen (Jan: „ja mach es richtig"). Puls (`hr`) nimmt ohne_puls() heraus, wenn der Fahrer dem Partner keinen
    Puls-Haken gegeben hat. Bei verborgenem Ort mit der ganzen Spur formtreu versetzt. Dazu die Sprint-Fenster des Laufs am Ort (Jan 20.11.2026:
    „einen sprint-marker mit anzeigen auch, das gehoert auch zur stufe 2"; Stufe 1 hat nur die Werte).
    {"p": [[lon, lat, v_mps|None], ...], "pump": [hz|None, ...], "hr": [bpm|None, ...], "pumps": [[lon, lat], ...],
     "sprints": {kz: {"wert": mps, "pkt": [[lon, lat], ...]}}} — `pump`/`hr` parallel zu `p`, nur wenn gemessen."""
    if not track_geojson:
        return []
    try:
        gj = json.loads(track_geojson)
    except (ValueError, TypeError):
        return []
    pr = (gj or {}).get("properties") or {}
    v, phz, hr = pr.get("speeds_mps") or [], pr.get("pump_hz") or [], pr.get("hr") or []
    if verborgen:
        gj = ortverbergen.geojson_versetzen(gj)
    k = _koordinaten(gj)
    fenster = _sprint_fenster(sprint_json)
    zeiten = None
    if fenster and sess is not None:
        try:                                        # echte Zeit je Spurpunkt (Spur ist nicht immer 1 Hz)
            from ..analysis.pumpgleit import track_zeiten
            zeiten = track_zeiten(sess, len(k))
            # track_zeiten zaehlt ab dem Zuschnitt, Laeufe und Sprint-Fenster in Session-ms (wie pumpgleit: + trim_start).
            # Ohne den Versatz fehlten die Sprint-Marker bei jeder zugeschnittenen Session (10.12.2026).
            if zeiten is not None:
                zeiten = zeiten + float(getattr(sess, "trim_start_ms", None) or 0)
        except Exception:  # noqa: BLE001 — dann linear je Lauf
            zeiten = None
    out = []
    for x in [s for s in segs if isinstance(s, dict) and s.get("type", "foiling") == "foiling"][:MAX_LAEUFE]:
        i0, i1 = x.get("i_start"), x.get("i_end")
        if not isinstance(i0, int) or not isinstance(i1, int) or i1 <= i0 or i1 >= len(k):
            continue
        idx = list(range(i0, i1 + 1))
        if len(idx) > MAX_LAUF_PUNKTE:
            schritt = len(idx) / MAX_LAUF_PUNKTE
            idx = [idx[int(i * schritt)] for i in range(MAX_LAUF_PUNKTE)] + [i1]
        pkt = [[round(float(k[i][0]), 6), round(float(k[i][1]), 6),
                None if i >= len(v) or v[i] is None else round(float(v[i]), 2)] for i in idx]
        pumps = [[round(float(k[i][0]), 6), round(float(k[i][1]), 6)]
                 for i in (x.get("pump_idx") or []) if isinstance(i, int) and 0 <= i < len(k)]
        lauf = {"p": pkt, "pumps": pumps}
        for name, r, f in (("pump", phz, lambda x: round(float(x), 2)), ("hr", hr, lambda x: int(x))):
            werte = [None if i >= len(r) or r[i] is None or (name == "hr" and r[i] <= 0) else f(r[i]) for i in idx]
            if any(w is not None for w in werte):
                lauf[name] = werte
        sp = _sprint_stellen(k, i0, i1, x, fenster, zeiten)
        if sp:
            lauf["sprints"] = sp
        out.append(lauf)
    return out


MAX_SPRINT_PUNKTE = 80


def _sprint_fenster(sprint_json: str | None) -> list[tuple[str, float, float, float]]:
    """(Kennzahl, a_ms, b_ms, Wert m/s) aller Sprint-Fenster aller Laeufe (sprint_json.laeufe/laeufe_fenster)."""
    try:
        j = json.loads(sprint_json or "null") or {}
    except (ValueError, TypeError):
        return []
    werte, fen = j.get("laeufe") or [], j.get("laeufe_fenster") or []
    out = []
    for w, f in zip(werte, fen):
        for kz, ab in (f or {}).items():
            v = (w or {}).get(kz)
            if isinstance(ab, (list, tuple)) and len(ab) == 2 and isinstance(v, (int, float)) and v > 0:
                out.append((kz, float(ab[0]), float(ab[1]), float(v)))
    return out


def _sprint_stellen(k, i0: int, i1: int, seg: dict, fenster, zeiten) -> dict:
    """Sprint-Fenster, deren Mitte in diesem Lauf liegt (Zuordnung ueber die Zeit wie in der Session-Ansicht), als
    Punktfolge. Zeit je Punkt: echte Spurzeiten, sonst linear zwischen Laufanfang und -ende."""
    ta, tb = seg.get("t_start_session_ms"), seg.get("t_end_session_ms")
    if not fenster or ta is None or tb is None or tb <= ta:
        return {}
    def t(i: int) -> float:
        if zeiten is not None:
            return float(zeiten[i])
        return ta + (i - i0) / (i1 - i0) * (tb - ta)
    out = {}
    for kz, a, b, v in fenster:
        if not ta <= (a + b) / 2 <= tb:
            continue
        idx = [i for i in range(i0, i1 + 1) if a <= t(i) <= b]
        if len(idx) < 2:
            continue
        if len(idx) > MAX_SPRINT_PUNKTE:
            schritt = len(idx) / MAX_SPRINT_PUNKTE
            idx = [idx[int(i * schritt)] for i in range(MAX_SPRINT_PUNKTE)] + [idx[-1]]
        out[kz] = {"wert": round(v, 3), "pkt": [[round(float(k[i][0]), 6), round(float(k[i][1]), 6)] for i in idx]}
    return out
MAX_LAEUFE = 40


def _lauf_spuren(track_geojson, segments_json, verborgen: bool) -> list[list[list[float]]]:
    """Punkte je LAUF wie lokal fuer die Heatmap (heatmap._laeufe: verborgene Aufnahmen formtreu versetzt), ausgeduennt —
    damit der Partner nur die Laeufe zeichnet, nicht das Paddeln dazwischen (Jan 11.11.2026: Heatmap aus Stufe 2)."""
    from ..heatmap import _laeufe
    try:
        laeufe = _laeufe(track_geojson, segments_json, verborgen) if track_geojson else []
    except (ValueError, TypeError, KeyError):
        return []
    out = []
    for pts in laeufe[:MAX_LAEUFE]:
        if len(pts) > MAX_LAUF_PUNKTE:
            schritt = len(pts) / MAX_LAUF_PUNKTE
            pts = [pts[int(i * schritt)] for i in range(MAX_LAUF_PUNKTE)] + [pts[-1]]
        out.append([[round(float(p[0]), 6), round(float(p[1]), 6)] for p in pts])
    return out


def puls_fahrer(db: Session, uids) -> set[int]:
    """Fahrer, deren Puls ins Netz darf (Knoten UND Fahrer)."""
    from .netzprivat import knoten, wirksam
    kn = knoten(db)
    if not kn["puls"]:
        return set()
    return {u for u in uids if wirksam(db.get(U, u), kn)["puls"]}


def ohne_puls(d: dict) -> dict:
    """Detail-Block ohne Puls (Kopie): `hr` aus `lauf_tempo`; die alten `kurven` (bis 20.11.2026) fallen ganz weg."""
    out = {k: v for k, v in d.items() if k != "kurven"}
    if d.get("lauf_tempo"):
        out["lauf_tempo"] = [l if not isinstance(l, dict) else {n: v for n, v in l.items() if n != "hr"} for l in d["lauf_tempo"]]
    return out


def ziele(db: Session) -> dict[int, list[int]]:
    """user_id -> Partner-IDs, an die seine Details gehen: „Stufe 2 netzweit" = alle direkten Partner mit wirksamer
    Stufe 2. 06.12.2026 (Review H1): die Freigabe je Partner (fed_freigabe stufe >= 2, seit 01.12.2026 nicht mehr
    setzbar, auf allen Knoten 0 Zeilen) wertet die Ausgabe nicht mehr aus — mit ihr gingen Basisdaten auch ohne Ja
    hinaus (`rangliste: false`)."""
    aus: dict[int, list[int]] = {}
    from .jugend import raus_ids as jung_ids   # AUFTRAG-5: unter 16 + Widerspruch (E1)
    _jung = jung_ids(db, ohne_ja=False)
    # Stufe 2 netzweit (20.11.2026): diese Fahrer geben Details allen direkten Stufe-2-Partnern
    from .details_netz import nutzer_ids as netz_ids, s2_partner_ids
    _netz = netz_ids(db) - set(_jung or ())
    if _netz:
        s2 = s2_partner_ids(db)
        for u in _netz:
            aus[u] = sorted(set(aus.get(u, [])) | set(s2))
    # Stufe 5 neu: angekuendigte Zwillinge eines Partners bekommen dieselben Details (zwilling.py)
    from .zwilling import vertreter_ids
    vt = vertreter_ids(db)
    if vt:
        aus = {u: pids + [v for pid in pids for v in vt.get(pid, [])] for u, pids in aus.items()}
    return aus



# ------------------------------------------------------------------ Heimat: ins Log
# Datenschutz (Jan 12.11.2026: „kein lvl darf mehr daten uebertragen als dokumentiert und gewollt und noetig"):
# der Detail-Block (Stufe 2) enthaelt NUR diese Felder — Test gegen docs/federation/FORMATE.md (Zeile `details`).
ERLAUBT_DETAILS = {"session_uuid", "laeufe", "dauer_s", "geraet", "kadenz_hz", "spur", "lauf_spuren", "lauf_tempo", "vorschau", "ersatzbild", "ohne_gps",
                   "ort_verborgen", "fotos", "videos", "netzweit"}
# `ausruestung`: seit 01.12.2026 nicht mehr gesendet (_medien), seit 06.12.2026 auch nicht mehr angenommen (Stufe 1).
# Nur im Transport (nicht Teil des Hashes, nicht gespeichert): netzweit_beleg = signierter Beleg der Heimat ueber die Details
# OHNE Puls bzw. ueber die Loeschmarke — der direkte Partner reicht ihn ueber seine Stufe-2-Verbindungen weiter.


def ausgeben(db: Session, sessions: dict[str, dict], hash_fn, nur_nutzer: set[int] | None = None) -> int:
    """Details je (Partner, Session) fuer alle Fahrer mit Stufe-2-Freigabe. Schluessel in fed_ausgabe:
    "<partner_id>:<session_uuid>". Faellt die Freigabe weg oder die Session aus Stufe 1, geht eine Loeschmarke
    `loeschung_details` NUR an diesen Partner."""
    ziele_ = ziele(db)
    _puls_an: dict[int, bool] = {}
    soll: dict[str, tuple[int, str, dict, int]] = {}
    from .details_netz import nutzer_ids as _netz_ids
    netz_nutzer = _netz_ids(db) if ziele_ else set()
    netz_soll: dict[str, tuple[dict, int]] = {}      # uuid -> (Details ohne Puls, Fahrer) fuer „Stufe 2 netzweit"
    if ziele_:
        uuids = [u for u, d in sessions.items() if kennung.fahrer_lokal_id(d["nutzer"]) in ziele_
                 and (nur_nutzer is None or kennung.fahrer_lokal_id(d["nutzer"]) in nur_nutzer)]
        profil: dict[int, bool] = {}
        ort_netz: dict[int, bool] = {}
        from .stufe1 import netz_privat
        # Speicher (12.11.2026 abends): nur die Spalten laden, die _details braucht, und in Bloecken zu 50 Sessions —
        # danach freigeben. Vorher: ganze Analyse-Zeilen (Puls, Lage, Metriken …) einer Portion auf einmal (~350 MB).
        from sqlalchemy.orm import defer
        _BRAUCHT = {"track_geojson", "segments_json", "track_preview"}
        weg = [defer(getattr(AR, c)) for c in ("sensitivity_json", "start_attempts_json", "accel_windows_json", "lage_json",
                                                "metrics_json", "hr_by_min_json", "hr_foil_json", "low_end_json", "sprint_json")
               if c not in _BRAUCHT and hasattr(AR, c)]
        for i in range(0, len(uuids), 50):
            block = uuids[i:i + 50]
            paare = (db.query(S, AR).join(AR, AR.session_id == S.id).options(*weg)
                     .filter(S.id.in_([kennung.lokal_id(k) for k in block if kennung.lokal_id(k) is not None] or [-1])).all())
            # Garmin Connect (09.12.2026, app/garmin_teilbar.py): Spur und Laeufe aus der eigenen Aufnahme derselben Fahrt
            from .. import garmin_teilbar as _gt
            _drei = _gt.paare_ersetzen(db, paare, weg)
            _daten = {s.id: (sd, ad) for s, sd, ad in _drei}
            paare = [(s, ar) for s, _sd, ar in _drei]
            medien = _medien(db, [s.id for s, _ in paare])
            from . import ersatzbild as _ersatz            # Ersatzzeichnung je Session, ggf. ohne GPS-Teil (03.12.2026)
            ersatz = _ersatz.je_session(db, [s.id for s, _ in paare])
            from . import nennung as _nennung              # Geraet wie in Stufe 1 statt device_model (Modell + OS)
            _nn = _nennung.je_session(db, [s.id for s, _ in paare])
            _abz = _nennung.geraete_abzeichen(db, [s for s, _ in paare])
            _abz_d = _nennung.geraete_abzeichen(db, [sd for s, (sd, _a) in _daten.items() if sd.id != s])
            from . import fremdpumps as _fremdpumps
            _fp = _fremdpumps.je_session(db, [s.id for s, _ in paare])
            for s, ar in paare:
                if s.user_id not in profil:
                    profil[s.user_id] = ortverbergen.profil_verbirgt(db.get(U, s.user_id))
                # Netz-Schalter „Ort und Spot" aus (Fahrer oder Knoten): Spuren wie bei verborgenem Ort formtreu versetzt
                # (bis 01.12.2026 galt hier nur das lokale „Ort verbergen" — die echte Spur ging trotzdem an Stufe 2)
                if s.user_id not in ort_netz:
                    ort_netz[s.user_id] = netz_privat(db.get(U, s.user_id))["ort"]
                _sd = _daten[s.id][0]
                d = _details(_sd, ar, ortverbergen.ist_verborgen(s, profil[s.user_id]) or not ort_netz[s.user_id],
                             medien.get(s.id))
                d["session_uuid"] = kennung.netz(s.id)       # Kennung der sichtbaren Session, Zahlen ggf. der eigenen Aufnahme
                d = _ersatz.fuer_details(d, ersatz.get(s.id))
                d["geraet"] = (_nn.get(s.id) or {}).get("geraet") or (_abz_d.get(_sd.id) if _sd.id != s.id else _abz.get(s.id))
                if (fp := _fp.get(s.id)):                             # Pumps laut Plattform je Lauf, wo eigene fehlen
                    for l, n in zip(d.get("laeufe") or [], _fremdpumps.je_lauf(fp, d.get("laeufe") or [])):
                        if l.get("pumps") in (None, 0) and n:
                            l["pumps"], l["pumps_quelle"] = n, fp["quelle"]
                if (_nn.get(s.id) or {}).get("gps") is False:       # gps=false schon beim Upload (03.12.2026)
                    d = _ersatz.ohne_spur(d)
                fremd = set(d) - ERLAUBT_DETAILS
                if fremd:
                    log.error("Federation Stufe 2: nicht dokumentierte Felder %s in %s — entfernt", sorted(fremd), s.session_uuid)
                    d = {k: v for k, v in d.items() if k in ERLAUBT_DETAILS}
                if s.user_id in netz_nutzer:
                    d = {**d, "netzweit": True}
                if s.user_id not in _puls_an:
                    _puls_an[s.user_id] = bool(puls_fahrer(db, {s.user_id}))
                if s.user_id in netz_nutzer:
                    # Stufe 2 netzweit: Puls mit, wenn er federationsweit erlaubt ist (Jan 01.12.2026)
                    netz_soll[kennung.netz(s.id)] = ({k: v for k, v in (d if _puls_an[s.user_id] else ohne_puls(d)).items()
                                                      if k != "netzweit"}, s.user_id)
                d_ohne = ohne_puls(d)
                for pid in ziele_.get(s.user_id, []):
                    # AUFTRAG-5 E4: Puls nur an Partner mit eigenem Haken; sonst Kurven ohne `hr`
                    soll[f"{pid}:{kennung.netz(s.id)}"] = (pid, kennung.netz(s.id), d if _puls_an[s.user_id] else d_ohne, s.user_id)
            for s, ar in paare:
                db.expunge(ar)                  # Spur freigeben (die Ausgabe d ist schon gebaut und ausgeduennt)
    q_alt = db.query(FedAusgabe).filter_by(art="details", stufe=2)
    if nur_nutzer is not None:                  # Sync-Architektur Schritt 2: nur die markierten Fahrer
        q_alt = q_alt.filter(FedAusgabe.nutzer_id.in_(nur_nutzer or {-1}))
    alt = {a.schluessel: a for a in q_alt}
    neu = 0
    netz_beleg = _netz_ausgeben(db, netz_soll, hash_fn, nur_nutzer)
    for k, (pid, uuid, d, uid) in soll.items():
        h = hash_fn(d)
        a = alt.get(k)
        if a is not None and a.nutzer_id != uid:
            a.nutzer_id = uid
        if a is not None and a.hash == h:
            continue
        if a is None:
            db.add(FedAusgabe(art="details", schluessel=k, stufe=2, hash=h, nutzer_id=uid))
        else:
            a.hash = h
        if uuid in netz_soll and uuid not in netz_beleg:     # z. B. neuer Stufe-2-Partner: er braucht den Beleg auch
            from .stufe1 import beleg_art
            netz_beleg[uuid] = beleg_art("details", uuid, netz_soll[uuid][0])
        dd = {**d, "netzweit_beleg": netz_beleg[uuid]} if uuid in netz_beleg else d
        db.add(FedAenderung(art="details", schluessel=uuid, stufe=2, partner_id=pid, daten_json=json.dumps(dd, default=str)))
        neu += 1
    for k, a in alt.items():
        if k not in soll:
            pid, uuid = k.split(":", 1)
            db.delete(a)
            nb = netz_beleg.get(uuid)
            db.add(FedAenderung(art="loeschung_details", schluessel=uuid, stufe=2, partner_id=int(pid),
                                daten_json=json.dumps({"netzweit_beleg": nb}) if nb else None))
            neu += 1
    return neu


def _netz_ausgeben(db: Session, netz_soll: dict[str, tuple[dict, int]], hash_fn, nur_nutzer) -> dict[str, dict]:
    """Stufe 2 netzweit: je Session ein von der Heimat signierter Beleg (Details ohne Puls) im eigenen Relay-Log; faellt sie
    weg, eine signierte Loeschmarke. Stand in fed_ausgabe art="details_netz". Gibt uuid -> Beleg fuer die Eintraege an die
    direkten Partner zurueck (die reichen ihn ueber ihre Stufe-2-Verbindungen weiter)."""
    from datetime import datetime, timezone
    from . import konfig
    from .relay2 import anhaengen
    from .stufe1 import beleg_art
    q = db.query(FedAusgabe).filter_by(art="details_netz", stufe=2)
    if nur_nutzer is not None:
        q = q.filter(FedAusgabe.nutzer_id.in_(nur_nutzer or {-1}))
    alt = {a.schluessel: a for a in q}
    out: dict[str, dict] = {}
    ich = konfig.instanz()
    for uuid, (r, uid) in netz_soll.items():
        h = hash_fn(r)
        a = alt.get(uuid)
        if a is not None and a.hash == h:
            continue
        if a is None:
            db.add(FedAusgabe(art="details_netz", schluessel=uuid, stufe=2, hash=h, nutzer_id=uid))
        else:
            a.hash, a.nutzer_id = h, uid
        b = beleg_art("details", uuid, r)
        anhaengen(db, ich, "details", uuid, {"netzweit": True, "beleg": b})
        out[uuid] = b
    for uuid, a in alt.items():
        if uuid not in netz_soll:
            db.delete(a)
            b = beleg_art("loeschung_details", uuid, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            anhaengen(db, ich, "loeschung_details", uuid, {"netzweit": True, "beleg": b})
            out[uuid] = b
    return out



# ------------------------------------------------------------------ Partner: einspielen
def einspielen(db: Session, p: FedPartner, art: str, k: str, d: dict | None) -> None:
    nb = d.pop("netzweit_beleg", None) if isinstance(d, dict) else None
    if nb is not None:
        _netz_weiter(db, p, k, nb)
    if art == "loeschung_details" or (p.stufe_max or 1) < 2:
        # Stufe 2 nur, wenn auch WIR diesem Partner mindestens Stufe 2 geben (beide Seiten muessen zustimmen, wie bei
        # Stufe 3/4 — Jan 11.11.2026); sonst nichts speichern bzw. Vorhandenes entfernen
        d = None
    f = db.query(FedFremdSession).filter_by(session_uuid=k, partner_id=p.id).first()
    if f is None:
        # Session (Stufe 1) noch nicht da — z. B. Abgleich ab Anfang mit verdichtetem Log: warten statt verwerfen
        if isinstance(d, dict):
            from .netzprivat import knoten
            if not knoten(db)["puls"]:                # A19 (01.12.2026): Puls aus — auch wartend nicht aufheben
                d = ohne_puls(d)
        warten(db, p, k, "direkt", "details", d)
        return
    if d is None and f.details_json:                  # Details zurueckgezogen -> REST-Anbieter benachrichtigen (19.11.)
        from .ereignisse import melden
        melden(db, "rueckruf.details", {"heimat": p.instanz, "session_uuid": k})
    if isinstance(d, dict):                           # R2-F12: beim Empfang nur dokumentierte Felder
        d = {x: v for x, v in d.items() if x in ERLAUBT_DETAILS or x == "netzweit"}
        from .netzprivat import knoten
        if not knoten(db)["puls"]:                    # Knoten nimmt keinen Puls an (netzprivat.py, 01.12.2026)
            d = ohne_puls(d)
    f.details_json = json.dumps(d) if d is not None else None
    f.stufe = 2 if d is not None else 1




def _netz_weiter(db: Session, p: FedPartner, k: str, nb: dict) -> None:
    """Stufe 2 netzweit, direkter Partner: den Beleg seiner Heimat ins eigene Relay-Log — nur wenn WIR ihm Stufe 2 geben
    (sonst ist er fuer uns kein Stufe-2-Weg) und der Beleg von ihm als Heimat fuer genau diese Session stammt."""
    from .details_netz import beleg_ok, partner_s2, puls_weiter_ok
    from .relay2 import anhaengen
    if not partner_s2(p):
        return
    for art in ("details", "loeschung_details"):
        inhalt = beleg_ok(nb, p.instanz, p.schluessel, art, k)
        if inhalt:
            if art == "details" and not puls_weiter_ok(db, inhalt):
                return                                 # A19 (01.12.2026): Puls aus — Puls-Beleg nicht weiterreichen
            anhaengen(db, p.instanz, art, k, {"netzweit": True, "beleg": nb})
            return


def puls_entfernen(db: Session) -> int:
    """Knoten hat Puls gerade ausgeschaltet: schon gespeicherten Puls aus Partner-Details entfernen.
    Seit 01.12.2026 (Review A19) auch: Puls-Belege anderer Heimaten aus dem eigenen Relay-Log nehmen (wir reichen sie
    nicht mehr weiter) und wartende Details ohne Rohbeleg mit Puls aufheben (s. details_netz, Abwaegung A19)."""
    from . import konfig
    from .details_netz import beleg_ok, details_aus_beleg, hat_puls
    from .relay2 import FedRelayLog
    from .stufe1 import beleg_pruefen
    n = 0
    partner = {x.instanz: x for x in db.query(FedPartner)}
    for r in db.query(FedRelayLog).filter(FedRelayLog.art == "details", FedRelayLog.herkunft != konfig.instanz()):
        try:
            b = (json.loads(r.daten_json) or {}).get("beleg")
        except ValueError:
            continue
        q = partner.get(r.herkunft)
        if hat_puls(beleg_pruefen(b, q.schluessel) if q is not None else None):
            db.delete(r)
            n += 1
    for w in db.query(FedDetailsWartend).all():
        try:
            d = json.loads(w.daten_json)
        except ValueError:
            continue
        if not isinstance(d, dict) or "vorgeprueft" in d:
            continue
        if w.weg == "direkt":
            w.daten_json = json.dumps(ohne_puls(d), default=str)
            continue
        q = db.get(FedPartner, w.partner_id)
        inhalt = beleg_ok(d.get("beleg"), q.instanz, q.schluessel, w.art, w.session_uuid) if q is not None else None
        if inhalt is None:
            db.delete(w)
        elif hat_puls(inhalt):
            w.daten_json = json.dumps({"vorgeprueft": details_aus_beleg(inhalt), "signiert": inhalt.get("signiert")},
                                      default=str)
            n += 1
    for f in db.query(FedFremdSession).filter(FedFremdSession.details_json.like('%"hr"%')):
        try:
            d = json.loads(f.details_json)
        except ValueError:
            continue
        if isinstance(d, dict):
            f.details_json = json.dumps(ohne_puls(d))
            n += 1
    return n
