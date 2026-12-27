#!/usr/bin/env python3
"""Live-Lauferkennung der Garmin-Uhr gegen die Server-Auswertung (rein lesend).

Anlass (Jan, 27.12.2026): die Garmin-App schreibt eigene Datenfelder in die Garmin-Aktivitaet (watch/source/FitFelder.mc:
Laeufe, Foil-Strecke, Foil-Zeit, laengster Lauf, Hoechsttempo). Sie sollen moeglichst dasselbe sagen wie pumpfoil.org.
Das Skript spielt `_updateRun` (SessionRecorder.mc) samt LaufLuecke.mc auf den hochgeladenen 1-Hz-Punkten nach und stellt
die Summen neben analysis_results. Nur eigene Aufnahmen der Garmin-App (keine Garmin-Connect-Sessions), Pumpfoil, ohne
Zuschnitt, ohne aussortierte Laeufe und ohne „Speicher sparen".

Varianten: `alt` = bis 1.0.106 · `neu` = Anfang/Ende samt Strecke zurueckdatiert (LaufRand.mc).

Aufruf:  cd server && .venv/bin/python ../scripts/uhr-laeufe-messen.py [--limit N] [--teil i/n]
"""
import argparse, json, math, os, sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
SERVER = HIER.parent / "server"
sys.path.insert(0, str(SERVER))
for z in (SERVER / ".env").read_text().splitlines():
    if "=" in z and not z.lstrip().startswith("#"):
        k, v = z.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

import numpy as np  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import storage  # noqa: E402

ENTER, EXIT, NOSTOP, MAXPL = 2.8, 2.5, 1.5, 8.89
VMIN = 3.5 / 3.6          # laufstart.VMIN_KMH
MAX_ZURUECK = 10          # laufstart.MAX_S


def ticks(g):
    """1-Hz-Sicht der Uhr: (t_ms, tempo, strecke, schlecht, neue Fixe)."""
    t = g[:, 0]
    la, lo, v, q = g[:, 1], g[:, 2], np.nan_to_num(g[:, 3]), np.nan_to_num(g[:, 5], nan=0.0)
    k = math.cos(math.radians(float(np.median(la))))
    st = np.r_[0.0, np.hypot(np.diff(la), np.diff(lo) * k) * 111195.0]
    dt = np.r_[1.0, np.maximum(np.diff(t) / 1000.0, 0.2)]
    st[st / dt > 15.0] = 0.0      # Positionssprung: Garmins Kilometerzaehler macht den nicht mit
    st[(v < 0.3)] = 0.0           # Stillstand: Garmin zaehlt kein Rauschen
    d = np.cumsum(st)
    j = 0
    for s in range(int(t[0] // 1000), int(t[-1] // 1000) + 1):
        ms = s * 1000 + 999
        neu = []
        while j < len(t) and t[j] <= ms:
            neu.append(j); j += 1
        i = j - 1
        if i < 0:
            continue
        yield ms, float(v[i]), float(d[i]), (q[i] < 3 or ms - t[i] > 60000), \
            [(float(t[x]), float(d[x]), float(la[x]), float(lo[x]), float(v[x]), float(q[x])) for x in neu]


def uhr(g, neu):
    """-> (laeufe [(start, ende, m)], vmax). `neu`: Rand wie der Server."""
    L = dict(gT=-1, gD=0.0, fT=-1, fLa=0.0, fLo=0.0, aT=-1, bT=-1, aV=0.0, pT=-1, pD=0.0, trennen=False)
    foil = fort = False
    enter = ex = 0
    endms, start, startd, minseit, vm = -100000, 0, 0.0, 99.0, 0.0
    kern, vorige = (0, 0.0), -1
    laeufe, vmax = [], 0.0
    ring3, ring15, ring, kand = [], [], [], []
    for t, v, d, poor, fixe in ticks(g):
        for (ft, fd, la, lo, fv, fq) in fixe:
            if fq < 3:
                continue
            if L["fT"] >= 0 and ft - L["fT"] > 3000:
                dla = math.radians(la - L["fLa"]); dlo = math.radians(lo - L["fLo"]) * math.cos(math.radians((la + L["fLa"]) / 2))
                m = 6371000 * math.hypot(dla, dlo)
                L.update(aT=L["fT"], bT=ft, aV=m / ((ft - L["fT"]) / 1000), pT=L["gT"], pD=L["gD"])
                if foil and ft - L["fT"] > 15000:
                    L["trennen"] = True
            L.update(fT=ft, fLa=la, fLo=lo)
            if fv >= 2.5:
                L.update(gT=ft, gD=fd)
        spd = 0.0 if poor else v
        ring15 = (ring15 + [spd])[-15:]
        med = sorted(ring15)[len(ring15) // 2]
        x = med if spd > med + 5.0 and spd > 7.78 else spd
        kand = (kand + [0.0 if x > MAXPL else x])[-3:]
        k3 = sorted(kand)[1] if len(kand) == 3 else 0.0
        ring3 = (ring3 + [spd])[-3:]
        v3 = sorted(ring3)[(len(ring3) - 1) // 2]
        ring = (ring + [(t, d, v3)])[-16:]
        if not foil:
            L["trennen"] = False
            minseit = min(minseit, spd)
            if t - endms < 25000 and minseit < NOSTOP:
                enter = 0
                continue
            enter = enter + 1 if v3 >= ENTER else 0
            if enter < 4:
                continue
            foil, ex = True, 0
            fort = bool(laeufe) and minseit >= NOSTOP
            minseit = 99.0
            if fort:
                l0 = laeufe[-1]
                if t <= l0[0] or d < l0[3] or (d - l0[3]) / ((t - l0[0]) / 1000) > MAXPL:
                    fort = False
            if fort:
                start, startd = laeufe[-1][0], laeufe[-1][3]
                vm = max(vm, laeufe[-1][4])
            else:
                start, startd, vm = t - 4000, d, k3
                kern = (start, startd)                        # Mindestmass wie bisher an der Kernzeit pruefen
                if neu:
                    i = max(len(ring) - 4, 0)                 # erster schneller Tick (v3 >= ENTER)
                    r = i
                    while r > 0 and ring[r - 1][2] >= VMIN and i - r < MAX_ZURUECK and ring[r - 1][0] > vorige:
                        r -= 1
                    if r > 0 and ring[r - 1][2] < VMIN and ring[r - 1][0] > vorige:   # Stillstand erreicht -> Losfahren
                        i = r - 1
                    start, startd = ring[i][0], ring[i][1]
        else:
            vm = max(vm, k3)
            ex = ex + 1 if v3 < EXIT else 0
            tr = L["trennen"]; L["trennen"] = False
            if ex < 3 and not tr:
                continue
            foil, enter = False, 0
            ende, ed = t - 3000, d
            kernende = (ende, ed)
            if neu and ex >= 3 and len(ring) >= 4:
                ende, ed = ring[-4][0], ring[-4][1]           # letzter Tick vor dem ersten langsamen
            minseit, endms = 99.0, t
            sn = None
            if L["fT"] >= 0 and t - L["fT"] > 3000:
                sn = (L["gT"], L["gD"]) if L["gT"] >= 0 and L["gT"] >= start else None
            elif not (L["aT"] < 0 or L["gT"] > L["bT"] + 3000 or L["pT"] < 0 or L["pT"] < start):
                if not (L["bT"] - L["aT"] <= 15000 and L["aV"] >= 2.5):
                    sn = (L["pT"], L["pD"])
            if sn:
                ende, ed = sn
                kernende = sn
                minseit = 0.0
                if tr:
                    endms = t - 25000
            dur, dist = max(ende - start, 0), max(ed - startd, 0.0)
            vorige = kernende[0]
            kd, km = kernende[0] - kern[0], kernende[1] - kern[1]
            if not fort and (kd < 5000 or km / (kd / 1000) < 2.0):
                continue
            if fort:
                laeufe.pop()
            laeufe.append((start, ende, dist, startd, vm))
            vmax = max(vmax, vm)
            fort = False
    return [(a, b, m) for a, b, m, _, _ in laeufe], vmax


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--teil", default="0/1")
    ap.add_argument("--json")
    a = ap.parse_args()
    ti, tn = (int(x) for x in a.teil.split("/"))
    db = SessionLocal()
    rows = db.execute(text(
        "select s.id, s.session_uuid, a.num_runs, a.foiling_distance_m, a.foiling_time_s, a.best_distance_m, a.max_speed_mps, a.segments_json "
        "from sessions s join analysis_results a on a.session_id=s.id join device_tokens d on d.id=s.device_id "
        "where s.sport_class='pumpfoil' and not coalesce(s.deleted,false) and s.merged_into is null and d.platform='garmin' "
        "and s.session_uuid ~ '^[0-9]+-' and s.excluded_ranges is null and s.trim_start_ms is null and s.fremdkraft_keep is null "
        "and coalesce(s.placement,'')<>'board' and s.started_at>='2026-09-01' and a.num_runs>0 order by s.id desc limit :n"), {"n": a.limit}).fetchall()
    aus = []
    for r in rows[ti::tn]:
        try:
            m = storage.session_dir(r[1]) / "meta.json"
            if m.exists() and json.loads(m.read_text()).get("accel_luecken"):
                continue
            g = np.array([[x if x is not None else np.nan for x in (list(p) + [None] * 6)[:6]] for p in storage.load_gps(r[1])], float)
        except Exception:  # noqa: BLE001
            continue
        if len(g) < 120:
            continue
        z = {"id": r[0], "server": [r[2], r[3], r[4], r[5], (r[6] or 0) * 3.6]}
        for name, neu in (("alt", False), ("neu", True)):
            la, vm = uhr(g, neu)
            z[name] = [len(la), sum(x[2] for x in la), sum(x[1] - x[0] for x in la) / 1000, max([x[2] for x in la], default=0.0), vm * 3.6]
            seg = [(s.get("t_start_session_ms"), s.get("t_end_session_ms"), s.get("distance_m")) for s in json.loads(r[7] or "[]")]
            p = []
            for (sa, sb, sm) in seg:
                if sa is None or sb is None:
                    continue
                tr = [x for x in la if x[0] < sb and x[1] > sa]
                if len(tr) == 1 and sum(1 for q in seg if q[0] is not None and tr[0][0] < q[1] and tr[0][1] > q[0]) == 1:
                    p.append([(tr[0][0] - sa) / 1000, (tr[0][1] - sb) / 1000, tr[0][2] - (sm or 0)])
            z[name + "_paare"] = p
        aus.append(z)
    if a.json:
        Path(a.json).write_text(json.dumps(aus)); return
    bericht(aus)


def bericht(aus):
    q = lambda x, p: float(np.percentile(x, p)) if len(x) else float("nan")  # noqa: E731
    print(len(aus), "Sessions")
    for n in ("alt", "neu"):
        S, U = np.array([z["server"] for z in aus], float), np.array([z[n] for z in aus], float)
        print(f"--- {n}")
        for i, f in enumerate(("Laeufe", "Foil-Strecke m", "Foil-Zeit s", "laengster m", "V-max km/h")):
            dd = U[:, i] - S[:, i]
            print(f"  {f:15s} Summe Uhr/Server {U[:, i].sum() / max(S[:, i].sum(), 1e-9):.3f}  Differenz Median {np.median(dd):+7.2f}"
                  f"  p10 {q(dd, 10):+7.1f}  p90 {q(dd, 90):+7.1f}  Median-Fehler {np.median(np.abs(dd) / np.maximum(S[:, i], 1)) * 100:5.1f} %"
                  f"  gleich {np.mean(np.abs(dd) < 0.5) * 100:3.0f} %")
        P = np.array([p for z in aus for p in z[n + "_paare"]], float)
        for i, f in enumerate(("Start s", "Ende s", "Strecke m")):
            print(f"  je Lauf {f:10s} Median {np.median(P[:, i]):+6.2f}  p10 {q(P[:, i], 10):+6.1f}  p90 {q(P[:, i], 90):+6.1f}   ({len(P)} Laeufe)")


if __name__ == "__main__":
    main()
