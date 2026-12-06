#!/usr/bin/env python3
"""Simulierte Federation-Uhren im Testnetz (20.11.2026): Kopplung ueber Knoten mit Zeitmessung.

Je Szenario „W>H": die Uhr wartet bei W (init + poll), ein REST-Fahrer bei H loest den Code ein, die Uhr holt ihr Token
bei H ab und meldet sich dort (devices/config, uhr/auftritt). Danach wird die Uhr per REST wieder abgekoppelt.

  python3 uhr_kopplung_sim.py --urls urls.json --schluessel rest-schluessel.json  3>5 1>5 2>2 4>1

urls.json: {"node1": "http://127.0.0.1:8090", ...} (so, wie der Rechner, auf dem das laeuft, die Knoten erreicht).
schluessel: {"node1": {"schluessel": "pfk_…"}, ...} — REST-Schluessel bzw. Master-Token je Heimat (nie ins Repo).
Ausgabe: eine JSON-Zeile je Szenario (Zeiten in ms, Fehler mit Status).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import time

import httpx


def lauf(urls: dict, keys: dict, w: str, h: str, n: int) -> dict:
    t0 = time.monotonic()
    ms = lambda: round((time.monotonic() - t0) * 1000)          # noqa: E731
    out: dict = {"szenario": f"{w}>{h}", "n": n}
    geheim = secrets.token_hex(16)
    c = httpx.Client(timeout=20)
    i = c.post(f"{urls[w]}/api/fed/uhr/init", json={"label": "Sim-Uhr", "platform": "garmin",
                                                     "geheim_hash": hashlib.sha256(geheim.encode()).hexdigest()})
    if i.status_code != 200:
        return {**out, "fehler": f"init {i.status_code} {i.text[:120]}"}
    i = i.json()
    out["anzeige"], out["init_ms"] = i["anzeige"].split("-")[0][:2] + "…-" + str(i["nr"]), ms()
    hk = {"Authorization": f"Bearer {keys[h]['schluessel']}"}
    fid = f"uhr-sim-{h}-{n}"
    r = c.put(f"{urls[h]}/api/fed/rest/v1/fahrer/{fid}", json={"name": f"Uhr Sim {n}"}, headers=hk)
    if r.status_code != 200:
        return {**out, "fehler": f"fahrer {r.status_code} {r.text[:120]}"}
    t_k = time.monotonic()
    r = c.post(f"{urls[h]}/api/fed/rest/v1/fahrer/{fid}/uhr", json={"code": i["anzeige"]}, headers=hk)
    out["koppeln_ms"] = round((time.monotonic() - t_k) * 1000)
    if r.status_code != 200:
        return {**out, "fehler": f"koppeln {r.status_code} {r.text[:160]}"}
    gid = r.json()["geraet_id"]
    tok = None
    for versuch in range(60):                                    # Uhr pollt alle 2 s (wie die Garmin-App)
        p = c.get(f"{urls[w]}/api/fed/uhr/poll", params={"claim_token": i["claim_token"]}).json()
        if p.get("fertig"):
            out["poll_ms"], out["heimat"] = ms(), p["heimat"]["id"]
            if p.get("device_token"):
                tok = p["device_token"]
            else:
                a = c.post(f"{urls[h]}/api/fed/uhr/abholen", json={"abhol": p["abhol"], "geheim": geheim})
                if a.status_code != 200:
                    return {**out, "fehler": f"abholen {a.status_code} {a.text[:120]}"}
                a = a.json()
                tok, out["auftritt"] = a["device_token"], a["auftritt"]
            break
        time.sleep(0.5 if versuch < 4 else 2)
    if not tok:
        return {**out, "fehler": "kein Token nach 2 min"}
    out["token_ms"] = ms()
    cfg = c.get(f"{urls[h]}/api/devices/config", headers={"X-Device-Token": tok})
    out["config"] = cfg.status_code
    out["auftritt_heimat"] = c.get(f"{urls[h]}/api/fed/uhr/auftritt", headers={"X-Device-Token": tok}).json()
    uh = c.get(f"{urls[h]}/api/fed/rest/v1/fahrer/{fid}/uhren", headers=hk).json()["uhren"]
    out["verbunden"] = any(x["geraet_id"] == gid and x["verbunden"] for x in uh)
    c.delete(f"{urls[h]}/api/fed/rest/v1/fahrer/{fid}/uhren/{gid}", headers=hk)
    out["nach_abkoppeln"] = c.get(f"{urls[h]}/api/devices/config", headers={"X-Device-Token": tok}).status_code
    out["gesamt_ms"] = ms()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", required=True)
    ap.add_argument("--schluessel", required=True)
    ap.add_argument("--je", type=int, default=1, help="Wiederholungen je Szenario")
    ap.add_argument("szenarien", nargs="+")
    a = ap.parse_args()
    urls = {k: v.rstrip("/") for k, v in json.load(open(a.urls)).items()}
    keys = json.load(open(a.schluessel))
    for s in a.szenarien:
        w, h = (("node" + x) if x.isdigit() else x for x in s.split(">"))
        for n in range(a.je):
            try:
                print(json.dumps(lauf(urls, keys, w, h, n), ensure_ascii=False), flush=True)
            except Exception as exc:  # noqa: BLE001
                print(json.dumps({"szenario": s, "n": n, "fehler": f"{type(exc).__name__}: {exc}"[:200]}), flush=True)


if __name__ == "__main__":
    sys.exit(main())
