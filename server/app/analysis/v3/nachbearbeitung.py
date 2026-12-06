"""Erkennung v3 LIVE: Nachbearbeitung der v2-Laeufe mit dem Erkennungsmodell (Jans OK 30.09.2026).

Was hier passiert (Begruendung und Messungen: docs/DETECTION-V3.md, Regressionstest ueber 2743
Sessions, Nerd-Analysen Teil 5):

1. Ausgang GROSSZUEGIG: die v2-Laeufe mit der Empfindlichkeit des Besitzers UND die Laeufe einer
   v2-Rechnung fast ohne Tempo-Grenzen (TIEF_KW), vereinigt.
2. Stufe A (Modell r4, zweistufig mit r3 als Haltungs-Referenz) gibt je Sekunde p(auf dem Foil).
3. teil: jeden Kandidaten in die Stuecke mit p >= theta zerlegen (Loecher <= 3 s geschlossen).
4. veto: Stuecke mit mittlerem p < tau fallen weg.
5. kurz (mild): Stuecke unter 8 s brauchen ein klar hohes UNGEGLAETTETES p.
   theta/tau/kurz je Profil-Empfindlichkeit — die Einstellung stellt jetzt die Modell-Schwellen.
6. Ein Stueck, das sich mit einem v2-Lauf deckt, behaelt dessen Werte exakt; neue Stuecke bekommen
   ihre Felder wie v2 (`gps._seg_fields`) und dieselbe Plausibilitaets-Schranke.
7. Ganz NEUE Stuecke (kein v2-Lauf beruehrt sie) muessen die Grenzen der Profil-Empfindlichkeit
   erfuellen — Mindestdauer und Mindest-Schnitt, gemessen am Stueck NACH dem Modell (`nach_empfindlichkeit`).

Kandidaten seit v3-r4-mild-2 (03.10.2026, Befund Session A): `tief` OHNE das alte On-Foil-Modell (Fall 2026-09-30-ae)
(`use_model=False`, reine GPS-Heuristik). Vorher lief auch `tief` durch `foil_rf.pkl` — wo das alte
Modell nein sagte, sah das neue die Stelle nie (ein Lauf brauchte damit das Ja BEIDER Modelle).
Regression ueber 2802 Sessions: scripts/v3/regression-kandidaten.py, docs/DETECTION-V3.md.

Lauf-Status manuell/auto (Jan, 29.09.: „bei 'manuell' nicht wieder ueberschreiben"):
- Vom Nutzer AUSSORTIERT (`excluded_ranges`): die GPS-Punkte fehlen schon vor jeder Rechnung.
- Vom Nutzer ZURUECKGEHOLT (`fremdkraft_keep`): v2-Laeufe, die ein solches Fenster beruehren,
  bleiben unangetastet — kein Zerlegen, kein Veto.
- AUTO aussortiert: jeder v2-Lauf, den v3 wegnimmt, steht mit Grund und Modellfassung in
  `metrics.fremdkraft_laeufe` (`quelle = "v3"`) — dieselbe Liste, dieselbe Ein-Tipp-Rueckholung
  wie bei der Fremdkraft, auf allen Plattformen. Nach einem Modell-Update werden nur diese
  Auto-Urteile neu gerechnet; zurueckgeholte Laeufe bleiben zurueckgeholt.

Nur in der FINALEN Analyse (die Zwischenanalyse waehrend des Uploads bleibt v2) und nur fuer
Modell-Sessions am Handgelenk. Jeder Fehler hier faellt still auf das v2-Ergebnis zurueck — die
Analyse darf daran nie scheitern.
"""
from __future__ import annotations

import logging
import os
from contextvars import ContextVar
from pathlib import Path
import math

import numpy as np

log = logging.getLogger(__name__)

VERSION = "v3-r4-mild-4"   # mild-4 (16.11.2026): Laufrand mit rohem p verlaengern (_rand_verlaengern)
# mild-3 (13.11.2026): Kandidaten ueber kurze Luecken mit Luftlinien-Bruecke verbinden
# Die Live-Modelle liegen IM REPO neben dem Code (wie `foil_rf.pkl`), nicht unter data/ (Jan, 30.09.:
# „bitte ins repo committen, nicht dass das verloren geht"). Sie enthalten nur Baeume und
# Bin-Grenzen, keine Sessions. Neue Fassung: unter neuem Namen trainieren, pruefen, HIER ablegen,
# VERSION hochzaehlen.
MODELLE = Path(__file__).resolve().parent / "modelle"
MODELL, REF = MODELLE / "stufe_a_r4.pkl", MODELLE / "stufe_a_r3.pkl"
# Vorschau eines Kandidaten (Admin, `?v3=<name>`, api/v3_vorschau.py): eigene Modellpfade nur fuer DIESEN
# Aufruf (ContextVar, also je Request/Thread getrennt) — die Live-Pfade oben bleiben unberuehrt.
_VORSCHAU: ContextVar = ContextVar("v3_vorschau", default=None)


def _pfade() -> tuple[Path, Path, str]:
    v = _VORSCHAU.get()
    return v if v else (MODELL, REF, VERSION)


TIEF_KW = {"enter_speed": 1.4, "exit_speed": 1.1, "min_segment_s": 3, "min_seg_avg_speed": 1.4,
           "use_model": False}
# (theta fuer `teil`, tau fuer das Veto) und die Schwelle fuer kurze Stuecke, je Empfindlichkeit
TEIL = {"normal": (0.4, 0.5), "light": (0.3, 0.4), "attempts": (0.25, 0.3)}
KURZ = {"normal": 0.8, "light": 0.7, "attempts": 0.6}
KURZ_S, LUECKE_S, MIN_S, GLAETTEN_S = 8, 3, 3, 5


def detector_v3_enabled() -> bool:
    """Schalter aus der Umgebung (server/.env). Default AUS."""
    return os.environ.get("DETECTOR_V3", "").strip().lower() in ("1", "true", "yes", "on")


def _glaetten(p: np.ndarray, k: int = GLAETTEN_S) -> np.ndarray:
    if p.size < k:
        return p
    return np.convolve(np.pad(p, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, mode="valid")


def _vereinigung(L1, L2):
    out = []
    for a, b in sorted(list(L1) + list(L2)):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _teil(L, t, pg, theta):
    out = []
    for a, b in L:
        idx = np.flatnonzero((t >= a) & (t <= b))
        if idx.size == 0:
            continue
        gut = pg[idx] >= theta
        i = 0
        while i < gut.size:                      # kurze Loecher schliessen
            if not gut[i]:
                j = i
                while j + 1 < gut.size and not gut[j + 1]:
                    j += 1
                if i > 0 and j + 1 < gut.size and (t[idx[j + 1]] - t[idx[i - 1]]) / 1000 <= LUECKE_S + 1:
                    gut[i:j + 1] = True
                i = j + 1
            else:
                i += 1
        i = 0
        while i < gut.size:
            if gut[i]:
                j = i
                while j + 1 < gut.size and gut[j + 1]:
                    j += 1
                x, y = t[idx[i]], t[idx[j]]
                if y - x >= MIN_S * 1000:
                    out.append((float(x), float(y)))
                i = j + 1
            else:
                i += 1
    return out


BRUECKE_MPS = 2.5            # Luftlinie ueber die Luecke: ab hier „durchgefahren" (wie LaufLuecke auf den Uhren)


def _bruecken(L, t, pg, theta, gps):
    """Zwei aufeinanderfolgende Kandidaten-Laeufe verbinden, wenn (1) die Luecke <= LUECKE_S + 1 s ist, (2) p
    (geglaettet) in der Luecke nirgends unter theta faellt und (3) die Luftlinie von 1 s vor bis 2 s nach der Luecke
    >= BRUECKE_MPS ist (13.11.2026, Session A: Handy-GPS fror 5 s ein, Doppler 0 — v2 und tief trennten, das Modell sagte (Fall 2026-11-13-u)
    p 0,97; `_teil` schliesst Loecher nur innerhalb eines Kandidaten). (3) haelt echte kurze Stopps getrennt: in der
    Regression ueber 4881 Sessions verband (1)+(2) allein 31 Stellen, davon 5 mit < 1,5 m/s — mit (3) bleiben 6.
    Das Fenster reicht ueber die Luecke hinaus, weil beim eingefrorenen GPS die Fixe direkt an der Luecke selbst
    eingefroren sind (Session A: 0,04 m/s direkt daneben, 3,95 m/s im Fenster)."""
    if len(L) < 2 or not gps:
        return L
    tg = np.array([float(q[0]) for q in gps])
    L = sorted(L)
    out = [list(L[0])]
    for a, b in L[1:]:
        pb = out[-1][1]
        gap_s = (a - pb) / 1000
        verbinden = False
        if 0 <= gap_s <= LUECKE_S + 1:
            m = (t > pb) & (t < a)
            if not m.any() or bool((pg[m] >= theta).all()):
                iv = np.flatnonzero(tg <= pb - 1000)
                inach = np.flatnonzero(tg >= a + 2000)
                if iv.size and inach.size:
                    x, y = gps[int(iv[-1])], gps[int(inach[0])]
                    dt = (y[0] - x[0]) / 1000
                    dla = math.radians(y[1] - x[1]); dlo = math.radians(y[2] - x[2]) * math.cos(math.radians(x[1]))
                    verbinden = dt > 0 and 6371000 * math.hypot(dla, dlo) / dt >= BRUECKE_MPS
        if verbinden:
            out[-1][1] = max(pb, b)
        else:
            out.append([a, b])
    return [(float(x), float(y)) for x, y in out]


def _rand_verlaengern(L, kand, t, p, theta):
    """Jeden fertigen Lauf an Anfang und Ende um bis zu GLAETTEN_S//2 Punkte verlaengern, solange das ROHE p >= theta
    bleibt, nie ueber seinen Kandidaten hinaus (16.11.2026, Jans OK). Anlass: `_glaetten` (zentriert) zieht die niedrigen
    p nach dem Absetzen vor — Session A Lauf 3 endete bei 59,997 s, roh p 0,43 >= theta, geglaettet 0,36. Laeuft NACH (Fall 2026-11-16-h)
    tau-/Kurz-Filter, damit der Rand keinen Lauf aus dem Filter wirft. Regression 5074 Sessions
    (scripts/v3/regression-randglaettung.py): Laeufe +4, Foil-Zeit +0,07 %, 801 Sessions, meist +1 s je Lauf."""
    k = GLAETTEN_S // 2
    out = []
    for x, y in L:
        ka = next(((a, b) for a, b in kand if a <= x and y <= b), None)
        if ka is None:
            out.append((x, y))
            continue
        idx = np.flatnonzero((t >= ka[0]) & (t <= ka[1]))
        i0 = int(np.searchsorted(t[idx], x))
        i1 = int(np.searchsorted(t[idx], y, side="right")) - 1
        n = 0
        while n < k and i1 + 1 < idx.size and p[idx[i1 + 1]] >= theta:
            i1 += 1
            n += 1
        n = 0
        while n < k and i0 - 1 >= 0 and p[idx[i0 - 1]] >= theta:
            i0 -= 1
            n += 1
        out.append((float(t[idx[i0]]), float(t[idx[i1]])))
    return _vereinigung(out, [])


def _mittel(t, p, a, b):
    m = (t >= a) & (t <= b)
    return float(p[m].mean()) if m.any() else None


def laeufe(tb, v2_segmente, tief_segmente, sens: str, keep=None):
    """Kern (rein, testbar): -> (Lauf-Intervalle in Session-ms, unberuehrte v2-Laeufe, p je GPS-Sample).
    Mit `keep` beruehrte v2-Laeufe werden unveraendert durchgereicht."""
    from . import stufe_a
    modell, ref, _v = _pfade()
    p_ref = stufe_a.wahrscheinlichkeit(tb, ref)
    p = stufe_a.wahrscheinlichkeit(tb, modell, p_ref=p_ref)
    if p is None:
        return None
    t = tb.t_gps_ms.astype(float)
    pg = _glaetten(p)
    iv = lambda s: (float(s["t_start_session_ms"]), float(s["t_end_session_ms"]))  # noqa: E731
    geschuetzt = [s for s in v2_segmente
                  if keep and any(ka < iv(s)[1] and kb > iv(s)[0] for ka, kb in keep)]
    frei_v2 = [iv(s) for s in v2_segmente if s not in geschuetzt]
    frei_tief = [iv(s) for s in tief_segmente
                 if not any(iv(s)[0] < iv(g)[1] and iv(s)[1] > iv(g)[0] for g in geschuetzt)]
    theta, tau = TEIL.get(sens, TEIL["normal"])
    kand = _vereinigung(frei_v2, frei_tief)
    L = _teil(kand, t, pg, theta)
    L = _bruecken(L, t, pg, theta, getattr(tb, "gps", None))
    L = [(a, b) for a, b in L if (_mittel(t, pg, a, b) or 0) >= tau]
    k = KURZ.get(sens, KURZ["normal"])
    L = [(a, b) for a, b in L if b - a >= KURZ_S * 1000 or (_mittel(t, p, a, b) or 0) >= k]
    L = _rand_verlaengern(L, kand, t, p, theta)
    return L, geschuetzt, (t, p)


def _segmente(L, v2_segmente, session, off):
    """Intervalle -> Segment-Dicts (v2-Werte, wo deckungsgleich; sonst wie v2 gerechnet + Schranke)."""
    from ... import storage
    from .. import gps as v1
    from ..detect_v2 import _clean_speed
    alt = [(float(s["t_start_session_ms"]), float(s["t_end_session_ms"]), s) for s in v2_segmente]
    g = storage.load_gps(session.session_uuid)
    t = np.array([float(x[0]) for x in g])
    lat = np.array([float(x[1]) for x in g]); lon = np.array([float(x[2]) for x in g])
    lat, lon = v1._fill_invalid_coords(lat, lon)
    lat, lon = v1._repair_spikes(lat, lon, t)
    hz = session.gps_hz or 1
    step, v_pos = v1.plausible_steps(lat, lon, t, hz)     # wie v2 (26.10.2026, Session A) (Fall 2026-10-26-i)
    roh = np.array([float(x[3]) if len(x) > 3 and x[3] is not None else np.nan for x in g])
    speed = _clean_speed(np.where(np.isnan(roh), v_pos, roh), hz)
    win = max(int(round(v1.SMOOTH_WINDOW_S * hz)), 1)
    speeds = {"1": speed, "3": v1._running_median(speed, win),
              "5": v1._running_median(speed, max(int(round(5 * hz)), 1))}
    gleich, neu = [], []
    for a, b in L:
        treffer = [s for x, y, s in alt if abs(x - a) <= 1000 and abs(y - b) <= 1000]
        if treffer:
            gleich.append(treffer[0]); continue
        i = np.flatnonzero((t >= a) & (t <= b))
        if i.size < 2:
            continue
        seg = v1._seg_fields(int(i[0]), int(i[-1]) + 1, t, step, speeds)
        seg["t_start_session_ms"], seg["t_end_session_ms"] = int(seg["t_start_ms"]), int(seg["t_end_ms"])
        seg["t_start_ms"] -= off
        seg["t_end_ms"] -= off
        # i_start/i_end sind bei v2 Indizes in den ZUGESCHNITTENEN GPS-Punkten; neu hier auf
        # derselben Basis bestimmen (Zeit ab dem Zuschnitt), sonst zeigen Karten-Marker daneben.
        seg["i_start"], seg["i_end"] = _index_im_zuschnitt(session, seg)
        # Start-/Endpunkt fuer die Karten-Marker wie bei v2 ([lon, lat])
        seg["start_pt"] = [round(float(lon[i[0]]), 6), round(float(lat[i[0]]), 6)]
        seg["end_pt"] = [round(float(lon[i[-1]]), 6), round(float(lat[i[-1]]), 6)]
        seg["v3"] = _pfade()[2]
        neu.append(seg)
    neu, _ = v1._gate_implausible_runs(neu, *reversed(v1.grenzen_fuer(getattr(session, "sport_class", None))))
    return sorted(gleich + neu, key=lambda s: s["t_start_session_ms"])


def _index_im_zuschnitt(session, seg):
    """i_start/i_end wie v2 sie liefert: Index in den GPS-Punkten NACH Zuschnitt und Ausschluss."""
    from ... import storage
    from .. import analyse_ausschluss
    g = storage.load_gps(session.session_uuid)
    ts0, ts1 = session.trim_start_ms, session.trim_end_ms
    lo = ts0 if ts0 is not None else 0
    hi = ts1 if ts1 is not None else (g[-1][0] if g else 0)
    excl = analyse_ausschluss(session)
    tt = [x[0] for x in g if lo <= x[0] <= hi and not any(a <= x[0] <= b for a, b in excl)]
    tt = np.asarray(tt, float)
    a = int(np.searchsorted(tt, seg["t_start_session_ms"]))
    b = int(np.searchsorted(tt, seg["t_end_session_ms"], side="right")) - 1
    return max(a, 0), max(min(b, tt.size - 1), 0)


def ohne_ausschluss(L: list, fenster: list) -> list:
    """Rein: Lauf-Intervalle (Session-ms) um ausgeschlossene Fenster kuerzen; Reste unter MIN_S fallen weg.

    Noetig, weil Stufe A auf der GANZEN Aufnahme rechnet (auch ueber aussortierte Punkte): ein
    Kandidat, der ein aussortiertes Loch ueberspannt, wird dort zerlegt, und das Stueck IM Loch
    ueberlebte — als Lauf ohne Track-Punkte, aber mit Start-/Endmarke an Land (Jans Befund 04.10.2026,
    #12982: zu Fuss gegangenes Stueck, aussortiert, Marken blieben stehen)."""
    out = []
    for a, b in L:
        stuecke = [(float(a), float(b))]
        for x, y in fenster:
            neu = []
            for u, v in stuecke:
                if y <= u or x >= v:
                    neu.append((u, v))
                    continue
                if x > u:
                    neu.append((u, float(x)))
                if y < v:
                    neu.append((float(y), v))
            stuecke = neu
        out += [(u, v) for u, v in stuecke if v - u >= MIN_S * 1000]
    return out


def nach_empfindlichkeit(segs: list, v2_segmente: list, sens: str, geschuetzt=()) -> list:
    """Rein: ganz neue Stuecke (keinen v2-Lauf beruehrend) unter den Grenzen der Empfindlichkeit
    fallen weg. Gemessen wird das Stueck NACH dem Modell — kuerzer als die GPS-Linie des
    Startversuchs (Jan, 03.10.2026). v2-Laeufe und vom Nutzer Zurueckgeholtes bleiben unangetastet."""
    from ..gps import SENSITIVITY_PRESETS
    g = SENSITIVITY_PRESETS.get(sens) or SENSITIVITY_PRESETS["normal"]
    alt = [(float(s["t_start_session_ms"]), float(s["t_end_session_ms"])) for s in v2_segmente]
    out = []
    for x in segs:
        a, b = float(x["t_start_session_ms"]), float(x["t_end_session_ms"])
        if x in geschuetzt or not x.get("v3") or any(a < y and b > w for w, y in alt):
            out.append(x)
        elif (float(x.get("duration_s") or 0) >= g["min_segment_s"]
              and float(x.get("avg_speed_mps") or 0) >= g["min_seg_avg_speed"]):
            out.append(x)
    return out


# Uhren, bei denen v3 die Raender eines v2-Laufs NICHT abschneidet (Jans OK 16.10.2026). Amazfit
# liefert im Median nur 0,24 GPS-Punkte je Sekunde, mit Luecken von 7-12 s auch mitten im Lauf; das
# Modell rechnet je GPS-Punkt und ist nach jeder Luecke unsicher -> es kappte echte Laufenden (Zepp:
# 40 % der Laeufe um mehr als ein Viertel gekuerzt, Garmin 6-7 %). Sichtpruefung an Session A: wo das (Fall 2026-10-16-a)
# den Lauf aendert, wird er richtiger. Das Veto (ganzer Lauf weg) und neue Stuecke bleiben.
OHNE_RANDSCHNITT = {"zepp"}


def plattform(session) -> str | None:
    """Plattform des aufnehmenden Geraets (DeviceToken.platform), sonst None."""
    from sqlalchemy.orm import object_session
    from ... import models
    db = object_session(session)
    if db is None or not getattr(session, "device_id", None):
        return None
    t = db.get(models.DeviceToken, session.device_id)
    return t.platform if t else None


def ganze_v2_laeufe(segs: list, v2_segmente: list) -> list:
    """Rein: behaelt v3 mindestens die Haelfte eines v2-Laufs, reichen sein erstes Stueck bis zum
    v2-Anfang und sein letztes bis zum v2-Ende. NUR die Raender: eine Luecke, die v3 MITTEN im Lauf
    herausnimmt, bleibt (Befund Session A: zehn Minuten bei 20 km/h, das Modell in der Mitte klar (Fall 2026-10-16-b)
    dagegen — die erste Fassung fuellte sie wieder auf). Weniger als die Haelfte bleibt wie v3 es
    sieht; neue Stuecke ohne v2-Lauf bleiben. Verlaengerte Stuecke verlieren ihre v2-Werte und
    werden vom Aufrufer neu vermessen."""
    def iv(s):
        return float(s["t_start_session_ms"]), float(s["t_end_session_ms"])
    out = [dict(x) for x in segs]
    for g in v2_segmente:
        a, b = iv(g)
        drin = sorted((x for x in out if iv(x)[0] < b and iv(x)[1] > a), key=lambda x: iv(x)[0])
        if not drin:
            continue
        bleibt = sum(max(0.0, min(b, iv(x)[1]) - max(a, iv(x)[0])) for x in drin)
        if bleibt < 0.5 * max(b - a, 1.0):
            continue
        if iv(drin[0])[0] > a:
            drin[0]["t_start_session_ms"] = int(a); drin[0]["_neu_vermessen"] = True
        if iv(drin[-1])[1] < b:
            drin[-1]["t_end_session_ms"] = int(b); drin[-1]["_neu_vermessen"] = True
    return sorted(out, key=lambda s: s["t_start_session_ms"])


def anwenden(res: dict, session, judge: bool, sens: str) -> dict:
    """v2-Ergebnis -> v3-Ergebnis (gleiches Format). Bei jedem Fehler: v2 unveraendert zurueck."""
    try:
        return _anwenden(res, session, judge, sens)
    except Exception:
        log.exception("v3-Nachbearbeitung fehlgeschlagen fuer Session %s — v2-Ergebnis bleibt", session.id)
        res.setdefault("metrics", {})["v3"] = {"version": _pfade()[2], "fehler": True}
        return res


def _anwenden(res, session, judge, sens):
    import json
    from ..detect_v2 import analyze_session_v2
    from ..timebase import build_timebase_for_session
    from . import merkmale as M
    if not _pfade()[0].exists() or not _pfade()[1].exists():
        log.warning("v3: Modelle fehlen unter %s — v2-Ergebnis bleibt", MODELLE)
        return res
    v2 = res["segments"]
    keep = []
    try:
        for item in (json.loads(session.fremdkraft_keep) if session.fremdkraft_keep else []):
            keep.append((int(item[0]), int(item[1])))
    except (ValueError, TypeError, IndexError):
        keep = []
    tief = analyze_session_v2(session, judge_fremdkraft=judge, **TIEF_KW)["segments"]
    ganz = M.ganze_aufnahme({"uuid": session.session_uuid, "accel_hz": session.accel_hz,
                             "accel_scale": session.accel_scale})
    # Garmin-Achsenkorrektur (timebase.py) der ECHTEN Session mitgeben: der Ersatz hat weder App-Version noch Geraet,
    # sonst rechneten die v3-Laeufe auf der unkorrigierten Achse (29.11.2026, beim ersten Massenlauf bemerkt).
    from ..timebase import garmin_achse_versatz_ms
    ganz._garmin_achse_ms = garmin_achse_versatz_ms(session)
    tb = build_timebase_for_session(ganz)
    # SENSOR-PAUSEN (timebase.PAUSE_*, 06.12.2026): Laeufe ohne genug echte Messwerte hat das Modell nicht gesehen — sie
    # bleiben, wie v2 (GPS) sie gefunden hat (wie vom Nutzer zurueckgeholte), und was v3 in einer Pause vorschlaegt,
    # faellt weg. Ohne Pausen-Achse (abdeckung None) unveraendert.
    abd = getattr(tb, "abdeckung", None)
    if abd is not None:
        from ..timebase import LAUF_ACCEL_MIN, abdeckung_anteil
        _gesehen = lambda a, b: (abdeckung_anteil(abd, a, b) or 0.0) >= LAUF_ACCEL_MIN  # noqa: E731
        keep = keep + [(int(s["t_start_session_ms"]), int(s["t_end_session_ms"])) for s in v2
                       if not _gesehen(float(s["t_start_session_ms"]), float(s["t_end_session_ms"]))]
    out = laeufe(tb, v2, tief, sens, keep)
    if out is None:
        return res
    L, geschuetzt, (tp, p) = out
    if abd is not None:
        L = [(a, b) for a, b in L if _gesehen(a, b)]
    from .. import analyse_ausschluss
    L = ohne_ausschluss(L, analyse_ausschluss(session))
    off = (int(v2[0]["t_start_session_ms"]) - int(v2[0]["t_start_ms"])) if v2 else int(session.trim_start_ms or 0)
    segs = nach_empfindlichkeit(_segmente(L, v2, session, off), v2, sens, geschuetzt)
    ohne_rand = plattform(session) in OHNE_RANDSCHNITT
    if ohne_rand:
        # Raender auf den v2-Lauf verlaengern, dann die Intervalle wie alle anderen vermessen
        # (deckungsgleich mit einem v2-Lauf -> dessen Werte exakt; sonst neu gerechnet).
        segs = ganze_v2_laeufe(segs, v2)
        if any(x.get("_neu_vermessen") for x in segs):
            iv = [(float(x["t_start_session_ms"]), float(x["t_end_session_ms"])) for x in segs if x not in geschuetzt]
            segs = [x for x in segs if x in geschuetzt] + _segmente(iv, v2, session, off)
    for g in geschuetzt:                       # vom Nutzer zurueckgeholt: unveraendert
        if g not in segs:
            segs.append(g)
    segs.sort(key=lambda s: s["t_start_session_ms"])
    # Auto aussortiert: v2-Laeufe, von denen v3 weniger als die Haelfte behaelt
    verworfen = []
    for s in v2:
        a, b = float(s["t_start_session_ms"]), float(s["t_end_session_ms"])
        bleibt = sum(max(0.0, min(b, float(x["t_end_session_ms"])) - max(a, float(x["t_start_session_ms"]))) for x in segs)
        if bleibt < 0.5 * max(b - a, 1.0):
            pm = _mittel(tp, p, a, b)
            verworfen.append({
                "t_start_ms": int(a), "t_end_ms": int(b),
                "dauer_s": round(float(s.get("duration_s") or 0), 1),
                "kmh": round(float((s.get("avg_speed_mps") or 0) * 3.6), 1),
                "quelle": "v3", "modell": _pfade()[2],
                "v3_p": None if pm is None else round(pm, 2),
                "grund": (f"{(s.get('duration_s') or 0):.0f} s bei {(s.get('avg_speed_mps') or 0) * 3.6:.1f} km/h — "
                          f"das Erkennungsmodell sieht hier kein Foilen (p {pm:.2f})" if pm is not None else
                          "das Erkennungsmodell sieht hier kein Foilen"),
            })
    res["segments"] = segs
    res["foiling_time_s"] = round(sum(s["t_end_ms"] - s["t_start_ms"] for s in segs) / 1000.0, 1)
    res["foiling_distance_m"] = round(float(sum(s.get("distance_m") or 0 for s in segs)), 1)
    res["max_speed_mps"] = round(max((float(s.get("max_speed_mps") or 0) for s in segs), default=0.0), 2)
    m = res.setdefault("metrics", {})
    m["num_segments"] = len(segs)
    m["longest_segment_s"] = round(max((s["duration_s"] for s in segs), default=0.0), 1)
    m["farthest_segment_m"] = round(max((s["distance_m"] for s in segs), default=0.0), 1)
    m["fremdkraft_laeufe"] = list(m.get("fremdkraft_laeufe") or []) + verworfen
    m["v3"] = {"version": _pfade()[2], "laeufe_v2": len(v2), "laeufe_v3": len(segs), "verworfen": len(verworfen),
               "neu": sum(1 for s in segs if s.get("v3")), "empfindlichkeit": sens}
    if ohne_rand:
        m["v3"]["randschnitt"] = False
    return res
