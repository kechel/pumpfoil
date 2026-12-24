"""Lauferkennung v2, Fassung 005 — NUR Ski/Snowboard alpin (Gruppe schnee), Jans OK 24.12.2026.

Einzige Aenderung gegenueber 004: FUSSWEGE zaehlen nicht mehr als Abfahrt. Die Paddel-/Schnee-Schwellen nehmen jede Bewegung
ab 3 km/h ueber 30 s als Lauf — auch den Weg vom Parkplatz zum Lift (Meldung eines Snowboarders, 23.12.2026).

Regel: erreicht ein Lauf in seinen schnellsten 5 Sekunden keine 8 km/h, ist er gegangen, nicht gefahren.
Gemessen am 24.12.2026 an allen 57 Schnee-Sessions (798 Laeufe, 5 Fahrer): 66 Laeufe unter 7 km/h, alle ohne Schwung und mit
hoechstens 3 Hoehenmetern; zwischen 7 und 9,3 km/h kein einziger; die langsamste sichere Abfahrt (30 Hoehenmeter) hat
10,4 km/h. Die Grenze liegt also mitten in der Luecke. Der Fussweg bleibt auf der Karte und steht in metrics["fusswege"].

`detect_v2` ist eine Kopie der Funktion aus 003 mit genau diesem Schritt (vor der Fremdkraft-Frage), damit Strecke, Zeit und
Mittelwerte ohne die Fusswege gerechnet werden; `analyze_session_v2` ist die aus 004 (Hoehe auch aus dem Gelaendemodell).
"""
from __future__ import annotations

import json

import numpy as np

from .detect_v2_004 import *  # noqa: F401,F403 — alles Uebrige aus 004/003
from .detect_v2_003 import (  # noqa: F401 — auch die internen Namen, die detect_v2 braucht
    FOIL_LABELS, FREMDKRAFT, GLEITEN, HL_MIN_HM, PUMPEN, RUHE, TimeBase, _annotate_run, _clean_speed, _fremdkraft_laeufe,
    _leeres_ergebnis, _lifte, _powered_share, _rette_keime, build_timebase_for_session, gerade_je_sample, hoehe_auf_spur,
    label_windows, lifte_bestimmen, model_mask_on_timebase, puls_ohne_eingefrorene, v1, window_grid)

ALGO_VERSION = "v2-windows-1-schnee-005"

# Schnellste 5 s eines Laufs darunter = Fussweg (m/s)
FUSSWEG_MAX_MPS = 8.0 / 3.6

BESCHREIBUNG = {
    "de": "Lauferkennung v2 fuer Schnee: Despike gegen Rohwerte, Liftfahrten (Geometrie, Hoehe aus Datei oder "
          "Gelaendemodell, Stillstand im Lift) als eigene Abschnitte statt Fahrten, Fusswege zaehlen nicht.",
    "en": "Run detection v2 for snow: despike against raw values, lift rides (geometry, altitude from the file or a "
          "terrain model, stops on the lift) as separate sections instead of runs, walks do not count.",
}
AENDERUNGEN = {
    "de": "Fusswege (z. B. vom Parkplatz zum Lift) zaehlen nicht mehr als Abfahrt: ein Lauf muss in seinen schnellsten "
          "5 Sekunden mindestens 8 km/h erreichen.",
    "en": "Walks (e.g. from the car park to the lift) no longer count as runs: a run has to reach at least 8 km/h in its "
          "fastest 5 seconds.",
}


def fusswege_abtrennen(segments: list) -> tuple[list, list]:
    """(Abfahrten, Fusswege). Fehlt das 5-s-Tempo, bleibt der Lauf — lieber einer zu viel als eine Abfahrt verloren."""
    fahrten, wege = [], []
    for sg in segments:
        spitze = sg.get("max_5s")
        if spitze is not None and float(spitze) < FUSSWEG_MAX_MPS:
            wege.append({"t_start_ms": int(sg["t_start_ms"]), "t_end_ms": int(sg["t_end_ms"]),
                         "dauer_s": float(sg.get("duration_s") or 0.0), "weg_m": float(sg.get("distance_m") or 0.0),
                         "kmh": round(float(spitze) * 3.6, 1)})
        else:
            fahrten.append(sg)
    return fahrten, wege


def detect_v2(
    tb: TimeBase, gps_hz: int = 1,
    enter_speed: float = v1.ENTER_SPEED, exit_speed: float = v1.EXIT_SPEED,
    min_segment_s: float = v1.MIN_SEGMENT_S, min_seg_avg_speed: float = v1.MIN_SEG_AVG_SPEED,
    use_model: bool = True, keep_windows: list | None = None, judge_fremdkraft: bool = True,
    max_foil_speed: float = v1.MAX_FOIL_SPEED, run_max_kmh: float = v1.RUN_MAX_PLAUSIBLE_KMH,
    exit_dwell_s: float = v1.EXIT_DWELL_S, move_floor_mps: float = v1.MOVE_FLOOR_MPS,
    session_id: int | None = None, hoehe: list | None = None,
) -> dict:
    """Rechnet die Erkennung v2 auf einer fertigen Zeitachse. Alle Zeiten im Ergebnis sind
    SESSION-Millisekunden. Schreibt nichts, liest nichts nach."""
    gps = tb.gps
    if len(gps) < 2:
        return _leeres_ergebnis(tb)

    t_ms = tb.t_gps_ms.astype(float)
    lat = np.array([float(s[1]) for s in gps])
    lon = np.array([float(s[2]) for s in gps])
    hr = np.array([float(s[4]) if len(s) > 4 and s[4] is not None else np.nan for s in gps])
    # Stehengebliebene Werte sind keine Messwerte — vor ALLEM anderen herausnehmen, damit weder
    # Kurve noch Kacheln noch die Fremdkraft-Regel darauf hereinfallen (s. Funktion).
    hr = puls_ohne_eingefrorene(t_ms, hr)
    hacc = np.array([float(s[5]) if len(s) > 5 and s[5] is not None else np.nan for s in gps])
    # Dieselbe Logik wie eine Zeile darueber beim Puls: was sich ueber die GANZE Aufnahme nicht
    # bewegt, ist kein Messwert. Meldet ein Geraet durchgehend denselben Genauigkeitswert, ist er
    # ein Platzhalter — dann darf das Gate unten (`hacc > MAX_HACC`) nicht darauf hereinfallen.
    #
    # Belegt am 19.09.2026 an Session A (Wear OS 1.2.29): 6926-mal exakt 125,0 m, zwei (Fall 2026-09-19-i)
    # Stunden ohne jede Streuung, waehrend andere Wear-Uhren 3-25 m mit normaler Schwankung
    # liefern. Jedes Fenster wurde damit als RUHE eingestuft — 0 Laeufe, 0 km/h, „kein Pumpfoil",
    # obwohl in der Spur 20 echte Laeufe bis 18,1 km/h stecken. Ein konstanter Wert UNTER der
    # Schwelle aendert nichts (Garmin meldet fest 4 und passiert ohnehin); im ganzen Bestand
    # sind genau 3 Sessions von 2 Nutzern betroffen, alle mit 125.
    # Dazu Platzhalter-ABSCHNITTE (Quellenwechsel mitten in der Aufnahme, Session B), s. v1.
    hacc = v1.hacc_platzhalter_weg(hacc)
    if np.isfinite(hacc).any() and float(np.ptp(hacc[np.isfinite(hacc)])) == 0.0:
        hacc = np.full_like(hacc, np.nan)
    speed_raw = np.array([float(s[3]) if len(s) > 3 and s[3] is not None else np.nan for s in gps])

    lat, lon = v1._fill_invalid_coords(lat, lon)
    lat, lon = v1._repair_spikes(lat, lon, t_ms)
    # Glitches nach Tempo statt nach 25 m je Schritt (26.10.2026, Session A Smart Recording) — s. v1.plausible_steps. (Fall 2026-10-26-g)
    step, speed_from_pos = v1.plausible_steps(lat, lon, t_ms, gps_hz)

    dt = np.diff(t_ms, prepend=t_ms[0]) / 1000.0
    dt = np.where(dt <= 0, 1.0 / max(gps_hz, 1), dt)
    speed = _clean_speed(np.where(np.isnan(speed_raw), speed_from_pos, speed_raw), gps_hz)

    win = max(int(round(v1.SMOOTH_WINDOW_S * gps_hz)), 1)
    speed_s = v1._running_median(speed, win)
    speed5 = v1._running_median(speed, max(int(round(5 * gps_hz)), 1))
    pos_speed_s = v1._running_median(speed_from_pos, win)
    quality_ok = np.isnan(hacc) | (hacc <= v1.MAX_HACC)

    # Puls-Veto gegen die Geraden-Regel (s. _mark_powered_straights): dieselbe Messung wie in
    # `sportauto`, auf derselben Achse — tb.gps traegt Session-ms, die Fenster ebenso.
    from ..sportauto import puls_antwort

    wins = label_windows(window_grid(tb), enter_speed, exit_speed, max_foil=max_foil_speed,
                         puls=lambda a, b: puls_antwort(tb.gps, a, b))

    # Fenster-Label -> Sample-Maske. Ein Sample gehört zu einem Lauf, wenn es in mindestens
    # einem Foil-Fenster liegt; die Überlappung von 50 % macht die Ränder weich statt hart.
    mask = np.zeros(t_ms.size, dtype=bool)
    for w in wins:
        if w["label"] in FOIL_LABELS:
            mask |= (t_ms >= w["t_start_ms"]) & (t_ms <= w["t_end_ms"])
    # Veto PRO SAMPLE, nicht pro Fenster: über der Bandgrenze trägt kein Foil (v1: MAX_FOIL_SPEED).
    # Aus dem Fenster-Label übernommen war das viel zu grob — ein einzelner Wert über der Grenze
    # schlug ein ganzes 10-s-Fenster (plus Überlappung) heraus und zerlegte damit schnelle Sessions:
    # Session A (Wing, bis 36 km/h) fiel so von 11 auf 89 Läufe, der längste von 1226 s auf 133 s. (Fall 2026-08-01-r)
    # v1 prüft dieselbe Grenze sample-weise; genau das tut v2 jetzt auch.
    veto = speed_s > max_foil_speed
    # Wo es Accel gibt, ist das trainierte On-Foil-Modell die QUELLE der Maske — die Fenster sind
    # nur die Schranke (Fremdkraft-Veto). Genau so steht es im Entwurf: „Physik als Schranke, nicht
    # als Detektor" (docs/detector-v2.md, Abschnitt 3). Der erste v2-Bau hat das Modell ganz
    # weggelassen und allein aus Fenstern entschieden; über den Bestand gemessen hat das die
    # Laufzahl systematisch aufgebläht und `model`-Sessions Foil-Zeit geschenkt.
    # Verundet man beides (Fenster UND Modell), wird es zu streng — zwei Detektoren zu schneiden
    # verliert jeden Lauf, über den sie uneins sind (gemessen an #1310: 113 s -> 46 s).
    modell = model_mask_on_timebase(tb) if use_model else None
    # Hat das Modell (Accel) die Laeufe bestimmt, entscheidet es im Pumpfoil-Tempo auch ueber Fremdkraft (Jan 11.11.2026:
    # „rein gps anders behandeln als mit accel-daten … dann koennte das pump-model pruefen und entscheiden ohne die anderen
    # regeln"): es sieht die Bewegung selbst, ein Auto pumpt nicht. Details in `_fremdkraft_laeufe`.
    mit_modell = modell is not None and modell.size == mask.size
    if modell is not None and modell.size == mask.size:
        # Kurze Modell-Lücken schließen wie in v1 (gps.py:331) — eine Gleitpause zerteilt keinen
        # Lauf. Ohne das zerfällt die Maske und die Bruchstücke fallen unter MIN_SEGMENT_S:
        # gemessen an #1310 kostet das allein 11 Läufe -> 4 und 113 s -> 46 s.
        # Zu kurze Modell-Keime retten, wo die Fenster den Lauf unabhaengig belegen (s. oben).
        modell = _rette_keime(modell, wins, t_ms, min_segment_s, gps_hz)
        mask = v1._close_gaps(modell, max(int(round(v1.GAP_FILL_S * gps_hz)), 1))
    else:
        # OHNE Accel (gps_only) nimmt v2 dieselbe Heuristik wie v1 statt der Fenster-Labels.
        # Grund, gemessen über den Bestand: die Fenster-Maske zerlegt genau diese Sessions
        # systematisch — Session A ging von 11 auf 89 Läufe, der längste Lauf von 1226 s auf 133 s. (Fall 2026-08-01-s)
        # Für die Fenster-Maske gibt es kein einziges Label als Beleg, für v1s Automaten (Speed-Band
        # + Glätte + Dwell) die gesamte bisherige Praxis. v2 ändert damit bei gps_only NICHT mehr,
        # WIE on-foil erkannt wird, sondern nur, was danach als Fremdkraft abgetrennt wird — und
        # genau das war der Auftrag. Die Fenster bleiben als Merkmale und für das Veto erhalten.
        cv = v1._running_cv(speed_s, win)
        mask = v1._heuristic_mask(speed_s, cv, quality_ok, gps_hz, enter_speed, exit_speed, max_foil_speed,
                                  exit_dwell_s)
    mask &= ~veto
    # Dieselben physischen Böden wie v1 (gps.py): unter EXIT_SPEED trägt kein Foil, eine
    # unbrauchbare Position ist wertlos, und ohne echte Positionsbewegung gibt es keinen Vortrieb.
    # `move_floor_mps` weicht nur beim Paddeln ohne Foil ab (analysis/paddellauf.py, 25.10.2026: SUP faehrt 5-8 km/h).
    mask &= (speed_s >= exit_speed) & quality_ok & (pos_speed_s >= move_floor_mps)

    speeds = {"1": speed, "3": speed_s, "5": speed5}
    segments = v1._segments_from_mask(mask, t_ms, gps_hz, step, speeds,
                                      min_segment_s, min_seg_avg_speed)
    # Nachbearbeitung WORTGLEICH wie v1 — mit den echten Geschwindigkeiten.
    # Ursprünglich standen hier künstlich auf 0 gesetzte Werte an den Veto-Stellen, damit kein Lauf
    # über eine Autofahrt hinwegwächst. Das ist überflüssig, seit die Fremdkraft je LAUF entschieden
    # wird — und es war schädlich: die Nullen verhinderten das Zusammenführen an jeder Stelle über
    # der Bandgrenze und zerlegten schnelle Sessions noch weiter (Session A: 89 -> 207 Läufe). (Fall 2026-08-01-t)
    segments = v1._merge_no_stop(segments, speed_s, t_ms, step, speeds, gps_hz, pos_speed_s=pos_speed_s)
    segments = v1._extend_starts_back(segments, speed_s, t_ms, step, speeds, enter_speed)
    segments = v1._extend_ends_forward(segments, speed_s, t_ms, step, speeds, exit_speed, max_foil_speed)
    segments = v1._merge_no_stop(segments, speed_s, t_ms, step, speeds, gps_hz, pos_speed_s=pos_speed_s)
    segments = v1._repair_deadreckoning(segments, lat, lon, t_ms, step, speeds, gps_hz)
    segments = v1._trim_fall_tail(segments, lat, lon, t_ms, step, speeds, gps_hz)
    # Physik-Schranke (zu schnell fuer die Sportart). Seit 25.10.2026 nicht mehr still verworfen: die Laeufe stehen mit
    # quelle "tempo" in fremdkraft_laeufe und ein Tipp holt sie zurueck (keep_windows) — Jan, nach dem Senken der
    # Grenzen fuer Snowkite/ATB: echte schnelle Fahrten duerfen nicht unwiderruflich verschwinden.
    segments, zu_schnell = v1.gate_mit_verworfenen(segments, run_max_kmh, max_foil_speed)
    zurueck = [q for q in zu_schnell if keep_windows and any(ka < q["t_end_ms"] and kb > q["t_start_ms"]
                                                                for ka, kb in keep_windows)]
    if zurueck:
        segments = sorted(segments + zurueck, key=lambda q: q["t_start_ms"])
    n_gated = len(zu_schnell) - len(zurueck)
    tempo_eintraege = []
    for q in zu_schnell:
        if q in zurueck:
            continue
        spitze = (q.get("max_speed_mps") or 0.0) * 3.6
        schnitt = (q.get("avg_speed_mps") or 0.0) * 3.6
        tempo_eintraege.append({
            "t_start_ms": int(q["t_start_ms"]), "t_end_ms": int(q["t_end_ms"]),
            "dauer_s": q.get("duration_s"), "kmh": round(spitze, 1), "schnitt_kmh": round(schnitt, 1),
            "grenze_kmh": round(run_max_kmh, 1), "quelle": "tempo",
            "grund": (f"Spitze {spitze:.0f} km/h ueber der Grenze {run_max_kmh:.0f} km/h" if spitze > run_max_kmh
                      else f"Schnitt {schnitt:.0f} km/h ueber dem Band {max_foil_speed * 3.6:.0f} km/h"),
        })

    # LIFTFAHRTEN (Fassung 002, s. Modulkopf): Lift-Punkte aus den Fahrten nehmen und die Fahrten neu schneiden —
    # ohne Zusammenfuehren, sonst wuechse die Fahrt ueber den Lift wieder zusammen.
    _lift = lifte_bestimmen(t_ms, lat, lon, speed_s, hoehe)
    lifte = _lifte(_lift, t_ms, step)
    if lifte:
        _fm = np.zeros(t_ms.size, dtype=bool)
        for seg in segments:
            _fm[seg["i_start"]: seg["i_end"] + 1] = True
        segments = v1._segments_from_mask(_fm & ~_lift, t_ms, gps_hz, step, speeds, min_segment_s, min_seg_avg_speed)
    # Regel 3: Abschnitte, die insgesamt bergauf gehen, sind keine Abfahrt (nur mit Hoehe).
    _z = hoehe_auf_spur(t_ms, hoehe)
    if _z is not None:
        segments = [sg for sg in segments if not (_z[sg["i_end"]] - _z[sg["i_start"]] > HL_MIN_HM / 2)]
    # Fassung 005: Fusswege (Parkplatz, Weg zum Lift) sind keine Abfahrt
    segments, fusswege = fusswege_abtrennen(segments)

    # Fremdkraft-Entscheidung JE LAUF — erst hier, nicht im Fenster-Raster (Begründung in
    # `_fremdkraft_laeufe`). Vorgeschlagen, nicht verhängt: die betroffenen Läufe verlassen die
    # Auswertung, stehen aber vollständig in `metrics["fremdkraft_laeufe"]` samt Messwerten.
    if judge_fremdkraft:
        segments, fremd_laeufe = _fremdkraft_laeufe(segments, t_ms, hr, gerade_je_sample(lat, lon),
                                                    keep=keep_windows, lat=lat, lon=lon, session_id=session_id,
                                                    mit_modell=mit_modell)
    else:
        # Session ist menschlich einer anderen Sportart zugeordnet -> Fremdkraft-Frage ist
        # beantwortet, alle Laeufe zaehlen fuer IHRE Sportart.
        fremd_laeufe = []
    fremd_laeufe = fremd_laeufe + tempo_eintraege

    mask = np.zeros(t_ms.size, dtype=bool)
    for seg in segments:
        mask[seg["i_start"]: seg["i_end"] + 1] = True

    for seg in segments:
        seg["end_type"], seg["end_decel_mps2"] = v1._classify_end(seg["i_end"], speed_s, v1._ende_step(step), gps_hz)
        st = seg.pop("_start_t_exact", None)
        st = float(t_ms[seg["i_start"]]) if st is None else st
        seg["start_pt"] = v1._interp_lonlat(t_ms, lat, lon, st)
        ie = seg["i_end"]
        seg["end_pt"] = [round(float(lon[ie]), 6), round(float(lat[ie]), 6)]
        _annotate_run(seg, wins)

    total_distance = float(step.sum())
    # Ohne den Schritt VOR dem ersten Punkt jedes Laufs (wie _seg_fields, 25.10.2026) — sonst zaehlte er je Lauf mit.
    _schritte = mask.copy()
    for _sg in segments:
        _schritte[_sg["i_start"]] = False
    foiling_distance = float(step[_schritte].sum())
    foiling_time = float(sum(s["t_end_ms"] - s["t_start_ms"] for s in segments) / 1000.0)
    # Hoechstgeschwindigkeit NUR aus den erkannten LAEUFEN: der 3-s-Wert je Lauf, der ohnehin
    # schon berechnet und in der Lauf-Liste angezeigt wird. Vorher war es das schnellste
    # Einzel-Sample im ganzen Trim-Fenster — damit standen Autofahrt-Reste in der Bestenliste
    # (gemessen 07.08.: Session A mit 73 km/h und Session B mit 61,6, waehrend der schnellste ECHTE Lauf (Fall 2026-08-07-a)
    # im gesamten Bestand bei 28,9 km/h liegt). Die Kennzahl bedeutet jetzt „schnellste drei
    # Sekunden auf dem Foil": robust gegen Einzel-Spitzen und immun gegen alles ausserhalb der
    # Laeufe. Die Segmente sind hier bereits durch _gate_implausible_runs gelaufen — ein
    # verworfener Lauf kann das Maximum also nicht mehr setzen.
    max_speed = max((float(s.get("max_speed_mps") or 0.0) for s in segments), default=0.0)

    def _stat(arr, fn, nd=2):
        a = arr[mask]
        a = a[~np.isnan(a)]
        return round(float(fn(a)), nd) if a.size else None

    hr_valid = hr[~np.isnan(hr)]
    metrics = {
        "num_segments": len(segments),
        "gated_runs": n_gated,
        "avg_hr": int(round(float(hr_valid.mean()))) if hr_valid.size else None,
        "max_hr": int(np.nanmax(hr)) if hr_valid.size else None,
        "avg_speed_mps": _stat(speed_s, np.mean),
        "max_speed_5s_mps": _stat(speed5, np.max),
        "min_speed_5s_mps": _stat(speed5, np.min),
        "longest_segment_s": round(max((s["duration_s"] for s in segments), default=0.0), 1),
        "farthest_segment_m": round(max((s["distance_m"] for s in segments), default=0.0), 1),
        "num_windows": len(wins),
        "window_labels": {k: sum(1 for w in wins if w["label"] == k)
                          for k in (PUMPEN, GLEITEN, RUHE, FREMDKRAFT)},
        # Anteil Fremdkraft an allen Fenstern MIT Vortrieb. Rein beschreibend (entscheidet nichts),
        # trennt aber auf dem beschrifteten Material die transport-lastigen Sessions sauber von
        # den echten: gemessen 48 % / 49 % / 40 % (Autofahrt bzw. Zug) gegen 0-12 % bei den
        # echten Sessions. Taugt als Kandidat für die Admin-Verdachtsliste.
        "powered_share": _powered_share(segments, fremd_laeufe),
        # Vorschlag, keine Entscheidung: was v2 für Fremdkraft hält, wandert NICHT still in die
        # Daten (Entwurf, „Was NICHT gemacht wird"), sondern wird als Fenster angeboten.
        "powered_ranges_ms": [[f["t_start_ms"], f["t_end_ms"]] for f in fremd_laeufe],
        # Die abgetrennten Laeufe vollstaendig mit Messwerten und Begruendung — Grundlage
        # fuer einen Vorschlag an den Nutzer und fuer die Admin-Sicht.
        "fremdkraft_laeufe": fremd_laeufe,
        # Fassung 002: Liftfahrten (Session-ms) und Zahl der Abfahrten
        "lifte": lifte,
        "abfahrten": len(segments),
        # Fassung 005: abgetrennte Fusswege (Session-ms)
        "fusswege": fusswege,
    }
    metrics.update(tb.provenance())

    coords = [[float(lo), float(la)] for la, lo in zip(lat, lon)]
    speeds_by_win = {w: [round(float(v), 2) for v in np.nan_to_num(speeds[w])] for w in ("1", "3", "5")}
    hrs = [int(v) if not np.isnan(v) else None for v in hr]
    return {
        "algo_version": ALGO_VERSION,
        "total_distance_m": round(total_distance, 1),
        "foiling_distance_m": round(foiling_distance, 1),
        "foiling_time_s": round(foiling_time, 1),
        "max_speed_mps": round(max_speed, 2),
        "track_geojson": v1._track_geojson(coords, speeds_by_win, hrs),
        "segments": segments,
        "metrics": metrics,
        "windows": wins,
    }


def analyze_session_v2(session, *, gps=None, accel=None, rebase: bool = True,
                       judge_fremdkraft: bool = True, **preset) -> dict:
    """Wie detect_v2_004.analyze_session_v2 mit dem detect_v2 dieser Fassung; Hoehe ueber app/gelaende.fuer_session (Datei, sonst Gelaendemodell)."""
    tb = build_timebase_for_session(session, gps=gps, accel=accel)
    keep = []
    try:
        for item in (json.loads(session.fremdkraft_keep) if getattr(session, "fremdkraft_keep", None) else []):
            a, b = int(item[0]), int(item[1])
            if b > a:
                keep.append((a, b))
    except (ValueError, TypeError, IndexError):
        keep = []
    _band, _spitze = v1.grenzen_fuer(getattr(session, "sport_class", None))
    preset.setdefault("max_foil_speed", _band)
    preset.setdefault("run_max_kmh", _spitze)
    hoehe = None
    try:
        from ... import gelaende
        hoehe, _info = gelaende.fuer_session(session)
    except Exception:  # noqa: BLE001 — ohne Hoehe rechnet die Geometrie wie in Fassung 002
        hoehe = None
    res = detect_v2(tb, gps_hz=session.gps_hz or 1, keep_windows=keep or None, session_id=getattr(session, "id", None),
                    judge_fremdkraft=judge_fremdkraft, hoehe=hoehe, **preset)
    res["algo_version"] = ALGO_VERSION
    for seg in res["segments"]:
        seg["t_start_session_ms"] = int(seg["t_start_ms"])
        seg["t_end_session_ms"] = int(seg["t_end_ms"])
    if rebase and tb.window_start_ms:
        off = int(tb.window_start_ms)
        for seg in res["segments"]:
            seg["t_start_ms"] = int(seg["t_start_ms"]) - off
            seg["t_end_ms"] = int(seg["t_end_ms"]) - off
    res["timebase"] = tb
    return res
