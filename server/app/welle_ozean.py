"""Surffoil (Welle, sport_class surf_wave): Wellen innerhalb der Laeufe erkennen (NUR ANZEIGE wie welle_pumpen.py).

Jan, 28.11.2026: „man schwimmt oder pumpt raus, faehrt auf eine welle und foilt dann auf der welle, wenn man nicht
reinfaellt pumpt man am stueck wieder raus zur naechsten oder uebernaechsten welle" — „auch die anzahl der gesurften
wellen, vielleicht sogar bottom-turns … die geschwindigkeit der welle in wellenrichtung ist ja recht konstant" —
„die wellen kommen ja auch nicht immer senkrecht richtung strand, die duenung kann auch 45 grad schraeg sein …
nur der konstante anteil waehrend des surfens sollte die wellenrichtung bestimmen".

Bis hierher galt „jeder Lauf = eine Welle" (sportzahlen.wellen): ein Lauf mit Rauspumpen und Welle zurueck wurde EINE
lange Welle, und auf der Welle zaehlten Pumps, obwohl nur das Board nachgesteuert wird (Feedback eines Nutzers,
28.11.2026).

Verfahren (Befund an der einzigen Wellen-Session mit Accel und an ~290 von Fahrern eingeordneten GPS-Sessions,
Analyse 28.11.2026 — Schwellen deshalb vorlaeufig):
  1.+2. Richtung = in der die Geschwindigkeit am staerksten gegenlaeufig zum Pumptakt ist (−Kovarianz; Wellen
     ~1,0/s, Rauspumpen ~1,7/s), ohne Pumps gleichlaeufig zum Tempozuwachs (Welle +5,7 km/h je Phase, Rauspumpen
     −5,3 km/h). KEINE Kuestenlinie — die Duenung laeuft oft schraeg zum Strand, und die grobe
     Kuestenlinie lag 80–150 m daneben; eine reine Hin-und-zurueck-Achse war zu schwach (Kurven).
  3. Nachschaerfen: Wellenrichtung = mittlere Bewegungsrichtung der erkannten Wellenstuecke (der gleichbleibende
     Anteil beim Surfen, ~4 m/s), zweimal.
  4. Wellenphase: Anteil in Wellenrichtung >= SV_MIN fuer >= MIN_S und >= MIN_M, Luecken <= LUECKE_S verbunden; mit
     Pumps zusaetzlich niedriger Takt (< PUMP_WELLE) ODER Tempo steigt (>= DV_MIN) — sonst „zurueckgepumpt".
  5. Kurven (Beta): Richtungsaenderung >= KURVE_GRAD bei >= KURVE_RATE °/s und >= KURVE_KMH; Bottom-Turn = im ersten
     Drittel der Welle, Cutback = >= 90° mit Wechsel der Seitwaertsrichtung. 1-Hz-GPS am Handgelenk, ohne Vergleichs-
     daten — nur als „Beta" zeigen.
Trennt keine Richtung deutlich (TRENNUNG_*) oder gibt es zu wenig Bewegung: None — die Anzeige bleibt bei „Lauf = Welle".
"""
from __future__ import annotations

import math

import numpy as np

# Hochzaehlen, wenn sich hier etwas aendert -> alle Cache-Eintraege (data/welle_ozean/) ungueltig.
VERSION = "o3"   # o3: Kurven mit Lage/Art/Winkel (Marker auf der Karte, Jan 28.11.2026); o2: o2: Hoechsttempo aus 3-Punkt-Median, GPS-Spruenge > V_GLITCH raus (Rekord 155,8 km/h, 28.11.2026)

SV_MIN = 1.5          # m/s in Wellenrichtung, damit ein Stueck als Welle zaehlt
MIN_S = 4.0
MIN_M = 20.0
LUECKE_S = 4.0
PUMP_WELLE = 1.4      # Pumps/s: darueber ist es zurueckgepumpt, keine Welle (Rauspumpen ~1,7/s, Welle ~1,0/s)
DV_MIN = 2.0 / 3.6    # m/s Tempozuwachs im Stueck, der auch mit hoeherem Takt eine Welle anzeigt
TRENNUNG_PUMPS = 0.15 # |Korrelation| Geschwindigkeit in Wellenrichtung gegen Pumptakt, darunter keine Richtung
TRENNUNG_DV = 0.10    # |Korrelation| gegen den Tempozuwachs (nur GPS)
DV_GRENZE = 0.6       # m/s², staerkere Tempoaenderungen (Wendepunkte, GPS-Spruenge) zaehlen fuer die Richtung nicht
BEWEGT = 3.0          # m/s, langsamere Punkte zaehlen fuer die Achse nicht
KURVE_GRAD = 45.0
KURVE_RATE = 20.0
KURVE_WEITER = 10.0
KURVE_KMH = 10.0
BOTTOM_ANTEIL = 0.35
V_GLITCH = 60.0 / 3.6 # m/s: schneller ist auf einer Welle ein GPS-Sprung, kein Fahrer


def _xy(gps, lat0: float, lon0: float):
    k = math.cos(math.radians(lat0))
    x = np.array([(g[2] - lon0) * 111320.0 * k for g in gps])
    y = np.array([(g[1] - lat0) * 111320.0 for g in gps])
    return x, y


def _glatt(a: np.ndarray, n: int = 3) -> np.ndarray:
    if len(a) < n:
        return a
    return np.convolve(a, np.ones(n) / n, "same")


def _pumprate(pumps_t: np.ndarray, t: np.ndarray, halb: float = 2.0) -> np.ndarray:
    if pumps_t is None or not len(pumps_t):
        return np.zeros(len(t))
    pumps_t = np.sort(pumps_t)
    lo = np.searchsorted(pumps_t, t - halb)
    hi = np.searchsorted(pumps_t, t + halb)
    return (hi - lo) / (2 * halb)


def _stuecke(maske: np.ndarray, t: np.ndarray) -> list[tuple[int, int]]:
    """Zusammenhaengende True-Stuecke [i, j) mit Luecken <= LUECKE_S verbunden."""
    out: list[list[int]] = []
    i = 0
    n = len(maske)
    while i < n:
        if not maske[i]:
            i += 1
            continue
        j = i
        while j < n and maske[j]:
            j += 1
        if out and t[i] - t[out[-1][1] - 1] <= LUECKE_S:
            out[-1][1] = j
        else:
            out.append([i, j])
        i = j
    return [(a, b) for a, b in out]


def auswerten(gps: list, laeufe: list[dict]) -> dict | None:
    """`gps`: [[t_ms, lat, lon, tempo_mps|None, …], …] in Session-ms; `laeufe`: [{"lo": s, "hi": s, "pumps_t": [s, …]
    oder None}] in Session-Sekunden. None, wenn sich keine Wellenrichtung bestimmen laesst."""
    pkt = [g for g in gps if g and g[1] is not None and g[2] is not None]
    if len(pkt) < 30 or not laeufe:
        return None
    T = np.array([g[0] / 1000.0 for g in pkt])
    on = np.zeros(len(pkt), bool)
    for l in laeufe:
        on |= (T >= l["lo"]) & (T <= l["hi"])
    if on.sum() < 20:
        return None
    lat0 = float(np.median([g[1] for g, o in zip(pkt, on) if o]))
    lon0 = float(np.median([g[2] for g, o in zip(pkt, on) if o]))
    X, Y = _xy(pkt, lat0, lon0)
    mit_pumps = any(l.get("pumps_t") is not None for l in laeufe)

    # Je Lauf Geschwindigkeit aus den Positionen (3 s geglaettet), Pumprate, Tempoaenderung
    roh = []
    for li, l in enumerate(laeufe):
        m = np.flatnonzero((T >= l["lo"]) & (T <= l["hi"]))
        if len(m) < 5:
            continue
        t = T[m]
        dt = np.gradient(t)
        dt[dt <= 0] = 1.0
        vx = _glatt(np.gradient(X[m]) / dt)
        vy = _glatt(np.gradient(Y[m]) / dt)
        v = np.hypot(vx, vy)
        pr = _pumprate(np.array(l["pumps_t"], float), t) if l.get("pumps_t") is not None else None
        dv = np.gradient(_glatt(v, 5)) / dt
        roh.append(dict(lauf=li, m=m, t=t, vx=vx, vy=vy, v=v, pr=pr, dv=dv))
    if not roh:
        return None
    VX = np.concatenate([r["vx"] for r in roh])
    VY = np.concatenate([r["vy"] for r in roh])
    V = np.hypot(VX, VY)
    bew = V >= BEWEGT
    if bew.sum() < 15:
        return None
    # 1.+2. Richtung aus den Daten (28.11.2026): die Richtung, in der die Geschwindigkeit am staerksten GEGENLAEUFIG
    # zum Pumptakt ist — geschlossen als −Kovarianz(Geschwindigkeit, Takt), ueber alle bewegten Punkte. Ohne Pumps
    # +Kovarianz(Geschwindigkeit, Tempozuwachs). Eine erste Fassung suchte in 5°-Schritten den groessten Takt-
    # Unterschied zwischen „mit" und „gegen" und landete schraeg (nur die reinsten Punkte lagen ueber der Schwelle);
    # eine reine Hin-und-zurueck-Achse war zu schwach (Kurven). Sicherheit = Betrag der Korrelation.
    DV = np.concatenate([r["dv"] for r in roh])
    if mit_pumps:
        PR = np.concatenate([r["pr"] if r["pr"] is not None else np.full(len(r["t"]), np.nan) for r in roh])
        ok = bew & np.isfinite(PR)
        if ok.sum() < 15 or np.std(PR[ok]) < 1e-6:
            mit_pumps = False
    quelle = "pumps" if mit_pumps else "gps"
    if mit_pumps:
        ok = bew & np.isfinite(PR)
        z = PR[ok] - PR[ok].mean()
        vec = -np.array([np.mean((VX[ok] - VX[ok].mean()) * z), np.mean((VY[ok] - VY[ok].mean()) * z)])
    else:
        # Wendepunkte (Tempo bricht kurz ein und steigt wieder) erzeugen grosse Ausschlaege im Tempozuwachs, die den
        # eigentlichen Unterschied (Welle beschleunigt, Rauspumpen bremst) ueberdecken: begrenzen, nur gleichmaessige Fahrt
        ok = bew & (np.abs(DV) <= DV_GRENZE)
        if ok.sum() < 15:
            return None
        z = DV[ok] - DV[ok].mean()
        vec = np.array([np.mean((VX[ok] - VX[ok].mean()) * z), np.mean((VY[ok] - VY[ok].mean()) * z)])
    norm = float(np.hypot(*vec))
    if norm <= 0 or np.std(z) <= 0:
        return None
    d = vec / norm
    proj = VX[ok] * d[0] + VY[ok] * d[1]
    trennung = abs(float(np.corrcoef(proj, z)[0, 1])) if np.std(proj) > 0 else 0.0
    if not np.isfinite(trennung) or trennung < (TRENNUNG_PUMPS if quelle == "pumps" else TRENNUNG_DV):
        return None
    axe = trennung

    def phasen(richtung):
        out = []
        for r in roh:
            sv = r["vx"] * richtung[0] + r["vy"] * richtung[1]
            for i, j in _stuecke(sv >= SV_MIN, r["t"]):
                tt = r["t"][i:j]
                dauer = float(tt[-1] - tt[0]) + 1.0
                mm = r["m"][i:j]
                meter = float(np.hypot(np.diff(X[mm]), np.diff(Y[mm])).sum())
                if dauer < MIN_S or meter < MIN_M:
                    continue
                welle = True
                if r["pr"] is not None and mit_pumps:
                    takt = float(np.mean(r["pr"][i:j]))
                    zuwachs = float(r["v"][j - 1] - r["v"][i])
                    welle = takt < PUMP_WELLE or zuwachs >= DV_MIN
                out.append(dict(r=r, i=i, j=j, dauer=dauer, meter=meter, welle=welle))
        return out
    # 3. Nachschaerfen aus den Wellenstuecken
    for _ in range(2):
        ph = [p for p in phasen(d) if p["welle"]]
        if not ph:
            return None
        sx = np.concatenate([p["r"]["vx"][p["i"]:p["j"]] for p in ph])
        sy = np.concatenate([p["r"]["vy"][p["i"]:p["j"]] for p in ph])
        n = math.hypot(sx.mean(), sy.mean())
        if n < 0.5:
            break
        d = np.array([sx.mean() / n, sy.mean() / n])
    alle = phasen(d)
    wellen = [p for p in alle if p["welle"]]
    if not wellen:
        return None
    quer = np.array([-d[1], d[0]])

    je_lauf: dict[int, int] = {}
    turns = {"kurven": 0, "bottom": 0, "cutback": 0}
    liste, linien = [], []
    kurven_liste: list[dict] = []
    tempo_in_richtung = []
    richtung_m = entlang_m = 0.0
    vmax = 0.0
    pumps_welle = 0
    for p in wellen:
        r, i, j = p["r"], p["i"], p["j"]
        je_lauf[r["lauf"]] = je_lauf.get(r["lauf"], 0) + 1
        sv = r["vx"][i:j] * d[0] + r["vy"][i:j] * d[1]
        sq = r["vx"][i:j] * quer[0] + r["vy"][i:j] * quer[1]
        tt = r["t"][i:j]
        dt = np.r_[np.diff(tt), 1.0]
        richtung_m += float(np.sum(np.clip(sv, 0, None) * dt))
        entlang_m += float(np.sum(np.abs(sq) * dt))
        tempo_in_richtung.append(float(np.median(sv)))
        vv = r["v"][i:j]
        if len(vv) >= 3:
            vv = np.array([np.median(vv[max(0, q - 1):q + 2]) for q in range(len(vv))])
        vv = vv[vv <= V_GLITCH]
        v_max = float(vv.max()) if len(vv) else 0.0
        vmax = max(vmax, v_max)
        l = laeufe[r["lauf"]]
        if l.get("pumps_t"):
            pumps_welle += sum(1 for q in l["pumps_t"] if tt[0] <= q <= tt[-1])
        k = _kurven(r["vx"][i:j], r["vy"][i:j], tt, quer)
        for key in turns:
            turns[key] += k[key]
        for typ, q, winkel in k["liste"]:          # Lage fuer die Karte (wie Wenden/Halsen beim Wind)
            g = pkt[r["m"][i + q]]
            kurven_liste.append({"typ": typ, "lat": g[1], "lon": g[2], "t_ms": int(g[0]), "winkel": round(winkel)})
        liste.append({"lauf": r["lauf"], "t0_ms": int(round(tt[0] * 1000)), "dauer_s": round(p["dauer"]),
                      "strecke_m": round(p["meter"]), "vmax_kmh": round(v_max * 3.6, 1),
                      "tempo_kmh": round(float(np.median(sv)) * 3.6, 1), "kurven": k["kurven"]})
        linien.append([[pkt[q][1], pkt[q][2]] for q in r["m"][i:j]])
    reiten_s = sum(p["dauer"] for p in wellen)
    foil_s = sum(max(0.0, l["hi"] - l["lo"]) for l in laeufe)
    alle_pumps = sum(len(l.get("pumps_t") or []) for l in laeufe) if mit_pumps else None
    lang = max(wellen, key=lambda p: p["dauer"])
    weit = max(wellen, key=lambda p: p["meter"])
    grad = (math.degrees(math.atan2(d[0], d[1])) + 360.0) % 360.0      # Kompass: wohin die Wellen laufen
    return {
        "anzahl": len(wellen),
        "laeufe_mit_welle": len(je_lauf),
        "verbunden_max": max(je_lauf.values()),
        "laengste_s": round(lang["dauer"]), "laengste_m": round(lang["meter"]), "weiteste_m": round(weit["meter"]),
        "vmax_kmh": round(vmax * 3.6, 1),
        "wellentempo_kmh": round(float(np.median(tempo_in_richtung)) * 3.6, 1),
        "richtung_m": round(richtung_m), "entlang_m": round(entlang_m),
        "reiten_s": round(reiten_s),
        "rauspumpen_s": round(max(0.0, foil_s - reiten_s)),
        "anteil": round(min(1.0, reiten_s / foil_s), 3) if foil_s else None,
        "pumps_raus": (alle_pumps - pumps_welle) if alle_pumps is not None else None,
        "pumps_welle": pumps_welle if alle_pumps is not None else None,
        "kurven": turns["kurven"], "bottom_turns": turns["bottom"], "cutbacks": turns["cutback"],
        "richtung_grad": round(grad), "quelle": quelle, "trennung": round(axe, 3),
        "wellen": liste,
        "kurven_liste": kurven_liste,
        "linien": [ln for ln in linien if len(ln) >= 2],
    }


def _kurven(vx: np.ndarray, vy: np.ndarray, t: np.ndarray, quer: np.ndarray) -> dict:
    """Kurven in einer Welle (Beta): Drehrate >= KURVE_RATE startet, laeuft bis < KURVE_WEITER, zaehlt ab KURVE_GRAD."""
    out = {"kurven": 0, "bottom": 0, "cutback": 0, "liste": []}
    v = np.hypot(vx, vy)
    if len(v) < 3:
        return out
    kurs = np.unwrap(np.arctan2(vy, vx))
    dt = np.r_[np.diff(t), 1.0]
    dt[dt <= 0] = 1.0
    rate = np.degrees(np.abs(np.gradient(kurs) / dt))
    seite = np.sign(vx * quer[0] + vy * quer[1])
    i, n = 0, len(v)
    dauer = float(t[-1] - t[0]) or 1.0
    while i < n:
        if rate[i] >= KURVE_RATE and v[i] * 3.6 >= KURVE_KMH:
            j = i
            while j + 1 < n and rate[j + 1] >= KURVE_WEITER:
                j += 1
            winkel = abs(math.degrees(kurs[j] - kurs[max(i - 1, 0)]))
            if winkel >= KURVE_GRAD:
                out["kurven"] += 1
                typ = "kurve"
                if (t[i] - t[0]) / dauer <= BOTTOM_ANTEIL:
                    out["bottom"] += 1
                    typ = "bottom"
                elif winkel >= 90 and seite[max(i - 1, 0)] != seite[min(j + 1, n - 1)]:
                    out["cutback"] += 1
                    typ = "cutback"
                out["liste"].append((typ, (i + j) // 2, winkel))
            i = j + 1
        else:
            i += 1
    return out
