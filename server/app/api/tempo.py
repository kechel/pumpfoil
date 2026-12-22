"""Tempo-Verteilung (Jan 24.11.2026, Plan docs/TEMPO-VERTEILUNG.md): Sekunden auf dem Foil je Tempo-Stufe.

* `/api/tempo/eigen` — die eigenen Sessions, filterbar nach Sportart, Zeitraum, Foil und Spot (Home › Stats › Tempo).
* `/api/tempo/foils` — Foils, fuer die es den Vergleich gibt (ab TEMPO_MIN_FAHRER Fahrern), fuer die Suche „Alle Fahrer auf …"
  (Jan 01.12.2026 nach dem Wunsch eines Nutzers: „all rider on XXXX where XXXX can be any foil with stats available").
* `/api/tempo/foil/{id}` — alle Fahrer auf einem Foil, NUR als Summe und erst ab TEMPO_MIN_FAHRER Fahrern (dieselbe
  Grenze wie die oeffentliche Foil-Tabelle). Je Fahrer erst auf Anteile normiert, dann gemittelt — sonst bestimmte der
  Fahrer mit den meisten Stunden die Kurve eines Foils.

Die Werte je Session liegen in analysis_results.tempo_hist_json (analysis/tempo_hist.py); fehlende werden hier
nachgerechnet (hoechstens TEMPO_JE_ABRUF je Aufruf), den Bestand fuellt scripts/tempo-hist-nachtragen.py.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..analysis import tempo_hist as TH
from ..db import get_db
from .community import AR, S, _ab, _community, _cutoff
from .deps import current_user

router = APIRouter(prefix="/api/tempo", tags=["tempo"])

TEMPO_MIN_FAHRER = 3
TEMPO_JE_ABRUF = 300
_foil_cache: dict = {}


def _sport_oder_400(sport: str) -> str:
    """Nur bekannte Sportarten: der Text ist Teil des Cache-Schluessels, beliebige Werte fuellten sonst den Speicher (22.12.2026)."""
    from ..sportarten import SPORTS, SPORTS_LEGACY
    if sport not in ("all", *SPORTS, *SPORTS_LEGACY):
        raise HTTPException(400, "sport")
    return sport


_liste_cache: dict = {}


def _hists(db: Session, rows: list, i_ar: int, i_js: int) -> list[dict | None]:
    """Je Zeile den Wert aus dem Cache bzw. frisch gerechnet (in Zeilenreihenfolge)."""
    werte = [TH.lies(r[i_js]) for r in rows]
    fehlt = [r[i_ar] for r, w in zip(rows, werte) if w is None]
    neu = TH.fuellen(db, fehlt, TEMPO_JE_ABRUF) if fehlt else {}
    return [w if w is not None else neu.get(r[i_ar]) for r, w in zip(rows, werte)]


def _berechne_fahrt(speeds_1s: list, zeiten_ms: list | None, schwelle_kmh: float, luecke_s: float) -> dict:
    """Sportarten mit `hauptzahl = "gesamt"` (SUP-Foil, Wind, eFoil …; Nutzer-Wunsch 08.12.2026): Sekunden IN BEWEGUNG
    je Tempo-Stufe ueber die GANZE Fahrt, nicht nur in den Laeufen — wie „Ø Tempo (ganze Fahrt)" (app/sportzahlen.py):
    ein Schritt zaehlt mit seiner echten Dauer, wenn das Tempo am Ziel ueber der Bewegt-Schwelle liegt und keine Luecke
    dazwischen ist. Ohne Zeiten 1 s je Punkt. Kein Gleiten (g = None). Bewusst HIER und nicht in analysis/tempo_hist.py:
    Dateien der Auswertung aendern den Fingerabdruck der Fassung (test_analyse_freigabe, 09.12.2026)."""
    a = [0.0] * TH.STUFEN
    n = len(speeds_1s)
    if zeiten_ms is not None and len(zeiten_ms) != n:
        zeiten_ms = None
    for i in range(n - 1):
        v = speeds_1s[i + 1]
        if v is None or float(v) * 3.6 < schwelle_kmh:
            continue
        dt = 1.0 if zeiten_ms is None else (zeiten_ms[i + 1] - zeiten_ms[i]) / 1000.0
        if not 0 < dt <= luecke_s:
            continue
        a[TH.stufe(float(v))] += dt
    return {"v": TH.VERSION, "a": [round(x, 1) for x in a], "g": None}


_fahrt_cache: dict = {}


def _fahrt_hists(db: Session, sids: list[int], sport: str) -> list[dict | None]:
    """Ganze Fahrt statt nur Laeufe (s. TH.berechne_fahrt), je Session gemerkt bis zur naechsten Auswertung
    (Schluessel: Auswertungs-Zeitpunkt). Nur fuer die eigenen Sessions einer `gesamt`-Sportart."""
    import json as _json
    from ..analysis.pumpgleit import track_zeiten
    from ..sportzahlen import BEWEGT_KMH, BEWEGT_KMH_PADDEL, LUECKE_S, NUR_TEMPO
    from .. import sportprofil
    schwelle = BEWEGT_KMH_PADDEL if (sport in NUR_TEMPO or sportprofil.profil(sport)["gruppe"] == "paddel") else BEWEGT_KMH
    out: list[dict | None] = []
    for sid in sids:
        row = db.query(models.Session, AR.created_at, AR.track_geojson).join(AR, AR.session_id == models.Session.id) \
            .filter(models.Session.id == sid).one_or_none()
        if row is None:
            out.append(None)
            continue
        s, erstellt, tj = row
        key = (sid, str(erstellt))
        if key not in _fahrt_cache:
            try:
                speeds = ((_json.loads(tj or "{}").get("properties") or {}).get("speeds") or {}).get("1") or []
            except (ValueError, AttributeError):
                speeds = []
            try:
                z = track_zeiten(s, len(speeds)) if speeds else None
            except Exception:   # nur Anzeige: ohne Zeiten 1 s je Punkt
                z = None
            if len(_fahrt_cache) > 20000:
                _fahrt_cache.clear()
            _fahrt_cache[key] = _berechne_fahrt(speeds, None if z is None else z.tolist(), schwelle, LUECKE_S)
        out.append(_fahrt_cache[key])
    return out


@router.get("/eigen")
def eigen(user: models.User = Depends(current_user), db: Session = Depends(get_db),
          sport: str = "pumpfoil", period: str = "all", foil_id: int | None = None, spot_id: int | None = None,
          ohne_session: int | None = None) -> dict:
    """`ohne_session`: diese Session auslassen (Session-Details: „meine uebrigen Sessions mit diesem Foil")."""
    from .. import sportprofil
    _pr = sportprofil.profil(sport)
    fahrt = _pr.get("hauptzahl") == "gesamt" and _pr["gruppe"] != "schnee"   # Ski/Board: die Lifte waeren „Fahrt"
    # ganze Fahrt: auch Sessions ohne erkannten Lauf (SUP-Anfaenger paddeln nur, s. Memory sup-foil-null-laeufe-normal)
    q = _community(db.query(AR.id, AR.tempo_hist_json, S.foil_id, S.spot_id, S.id), user.id, accel_only=False, sport=sport,
                   nur_foiling=not fahrt)
    q = _ab(q.filter(S.user_id == user.id), _cutoff(period))
    if ohne_session is not None:
        q = q.filter(S.id != ohne_session)
    rows = q.all()
    # `gesamt`-Sportarten (SUP-Foil, Wind, eFoil …): ganze Fahrt in Bewegung statt nur On-Foil (Nutzer-Wunsch 08.12.2026)
    hists = _fahrt_hists(db, [r[4] for r in rows], sport) if fahrt else _hists(db, rows, 0, 1)

    # Auswahl fuer die Filter: Foils und Spots mit Sekunden im Zeitraum (ohne den Foil-/Spot-Filter selbst).
    je_foil: dict[int, int] = {}
    je_spot: dict[int, int] = {}
    gewaehlt = []
    for r, h in zip(rows, hists):
        if h is None:
            continue
        s = sum(h["a"])
        if r[2] is not None:
            je_foil[r[2]] = je_foil.get(r[2], 0) + s
        if r[3] is not None:
            je_spot[r[3]] = je_spot.get(r[3], 0) + s
        if (foil_id is None or r[2] == foil_id) and (spot_id is None or r[3] == spot_id):
            gewaehlt.append(h)
    # Sportarten fuer den Filter (Jan 01.12.2026): alle, in denen ich ueberhaupt Sessions habe — ohne Hist-Rechnung
    sportarten = {(x or "pumpfoil") for (x,) in _community(db.query(S.sport_class), user.id, accel_only=False, sport="all")
                  .filter(S.user_id == user.id).distinct()}
    # dazu `gesamt`-Sportarten mit Sessions OHNE Lauf (Nutzermeldung 08.12.2026: SUP-Foil fehlte in der Auswahl, weil die
    # Sessions eines Anfaengers keinen Lauf hatten) — dort zaehlt ja die ganze Fahrt
    for (x,) in _community(db.query(S.sport_class), user.id, accel_only=False, sport="all", nur_foiling=False) \
            .filter(S.user_id == user.id).distinct():
        p = sportprofil.profil(x)
        if x and p.get("hauptzahl") == "gesamt" and p["gruppe"] != "schnee":
            sportarten.add(x)
    sportarten = sorted(sportarten)
    foils = {f.id: f for f in db.query(models.Foil).filter(models.Foil.id.in_(list(je_foil))).all()} if je_foil else {}
    spots = {sp.id: sp for sp in db.query(models.Spot).filter(models.Spot.id.in_(list(je_spot))).all()} if je_spot else {}
    fehlt_noch = sum(1 for h in hists if h is None)
    return {
        "breite_kmh": TH.BREITE_KMH,
        **TH.summe(gewaehlt),
        "sessions": len(gewaehlt),
        "sportarten": sportarten,
        "art": "fahrt" if fahrt else "foil",   # fahrt = ganze Fahrt in Bewegung; Vergleich mit allen Fahrern nur bei foil
        "unvollstaendig": fehlt_noch,
        "foils": sorted(({"id": i, "label": " ".join(x for x in (f.brand, f.model, f.size) if x), "s": s}
                         for i, s in je_foil.items() if (f := foils.get(i))), key=lambda x: -x["s"]),
        "spots": sorted(({"id": i, "label": sp.name or f"Spot {i}", "s": s}
                         for i, s in je_spot.items() if (sp := spots.get(i))), key=lambda x: -x["s"]),
    }


@router.get("/foils")
def foils(user: models.User = Depends(current_user), db: Session = Depends(get_db), sport: str = "pumpfoil") -> list[dict]:
    """Foils mit mindestens TEMPO_MIN_FAHRER Fahrern in dieser Sportart (nur Name + Fahrerzahl, 10 min gemerkt)."""
    from sqlalchemy import func
    sport = _sport_oder_400(sport)
    hit = _liste_cache.get(sport)
    if hit and time.monotonic() - hit[0] < 600:
        return hit[1]
    n = func.count(func.distinct(S.user_id))
    rows = (_community(db.query(S.foil_id, n), None, accel_only=False, sport=sport)
            .filter(S.foil_id.isnot(None)).group_by(S.foil_id).having(n >= TEMPO_MIN_FAHRER).all())
    je = {fid: k for fid, k in rows}
    out = sorted(({"id": f.id, "label": " ".join(x for x in (f.brand, f.model, f.size) if x), "fahrer": je[f.id]}
                  for f in db.query(models.Foil).filter(models.Foil.id.in_(list(je))).all()) if je else [],
                 key=lambda x: (-x["fahrer"], x["label"].lower()))
    _liste_cache[sport] = (time.monotonic(), out)
    return out


@router.get("/foil/{foil_id}")
def foil(foil_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db),
         sport: str = "pumpfoil") -> dict:
    schluessel = (foil_id, _sport_oder_400(sport))
    hit = _foil_cache.get(schluessel)
    if hit and time.monotonic() - hit[0] < 600:
        return hit[1]
    if db.get(models.Foil, foil_id) is None:
        raise HTTPException(404, "foil not found")
    rows = (_community(db.query(AR.id, AR.tempo_hist_json, S.user_id), user.id, accel_only=False, sport=sport)
            .filter(S.foil_id == foil_id).all())
    hists = _hists(db, rows, 0, 1)
    je_fahrer: dict[int, list[dict]] = {}
    for r, h in zip(rows, hists):
        if h is not None and sum(h["a"]):
            je_fahrer.setdefault(r[2], []).append(h)
    out: dict = {"breite_kmh": TH.BREITE_KMH, "fahrer": len(je_fahrer), "sessions": sum(len(v) for v in je_fahrer.values()),
                 "min_fahrer": TEMPO_MIN_FAHRER}
    if len(je_fahrer) >= TEMPO_MIN_FAHRER:
        n = TH.STUFEN
        a = [0.0] * n
        g = [0.0] * n
        gb = [0.0] * n
        for hs in je_fahrer.values():
            s = TH.summe(hs)
            tot = sum(s["a"]) or 1
            for k in range(n):
                a[k] += s["a"][k] / tot
                g[k] += s["g"][k] / tot
                gb[k] += s["g_basis"][k] / tot
        f = len(je_fahrer)
        # Anteile in Promille der Fahrzeit (Mittel ueber die Fahrer) — keine Sekunden, keine Einzelwerte.
        out.update({"genug": True, "a": [round(x / f * 1000, 2) for x in a], "g": [round(x / f * 1000, 2) for x in g],
                    "g_basis": [round(x / f * 1000, 2) for x in gb]})
    else:
        out["genug"] = False
    if not any(h is None for h in hists):   # nur vollstaendige Rechnungen cachen
        _foil_cache[schluessel] = (time.monotonic(), out)
    return out
