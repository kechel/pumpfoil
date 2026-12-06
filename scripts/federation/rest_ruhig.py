#!/usr/bin/env python3
"""Ruhiger REST-Betrieb fuer einen kopflosen Knoten (Jan 20.11.2026: „erzeuge mal 'natuerlichen' traffik auf allen
nodes fuer 1h"). Ein Anbieter mit wenigen Fahrern: alle paar Minuten eine Fahrt hochladen, ab und zu Bestenliste, Rekorde
und Ereignisse abrufen — wie eine kleine Plattform, nicht wie ein Lasttest.

    python3 rest_ruhig.py --url http://127.0.0.1:8090 --schluessel-datei key.txt --dauer 3600 --fahrer 10

Laeuft auf dem Knoten selbst (spricht nur mit ihm). Ausgabe: eine JSON-Zeile je Aktion.
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rest_messung  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--schluessel-datei", required=True)
    ap.add_argument("--dauer", type=int, default=3600)
    ap.add_argument("--fahrer", type=int, default=10)
    ap.add_argument("--seed", default="r1")
    a = ap.parse_args()
    rest_messung.URL["ruhig"] = a.url.rstrip("/")
    api = rest_messung.Api("ruhig", Path(a.schluessel_datei).read_text().strip())
    rnd = random.Random(a.seed)

    def log(**d):
        print(json.dumps({"t": datetime.now(timezone.utc).isoformat(timespec="seconds"), **d}, ensure_ascii=False), flush=True)

    fahrer = []
    for i in range(a.fahrer):
        eid = f"ruhig-{a.seed}-{i}"
        st, d, _ = api.rufen("PUT", f"/fahrer/{eid}", {"name": f"Ruhig {a.seed} {i}", "land": rnd.choice(["DE", "AT", "CH", "NL"])})
        if st != 200:
            log(aktion="fahrer", fehler=st, d=str(d)[:200])
            continue
        if rnd.random() < 0.7:                       # die meisten wollen netzweit erscheinen, manche auch mit Details
            api.rufen("POST", f"/fahrer/{eid}/einwilligung", {"art": "netzweit", "wert": "erteilt", "textfassung": "netzweit-1"})
            if rnd.random() < 0.4:
                api.rufen("POST", f"/fahrer/{eid}/einwilligung", {"art": "details_netzweit", "wert": "erteilt",
                                                                    "textfassung": "details-netzweit-1"})
        fahrer.append(eid)
    log(aktion="start", fahrer=len(fahrer))
    ende, cursor, n = time.time() + a.dauer, 0, 0
    while time.time() < ende:
        r = rnd.random()
        try:
            if r < 0.45:                             # Fahrt hochladen (Start vor 30–240 min)
                eid = rnd.choice(fahrer)
                start = (datetime.now(timezone.utc) - timedelta(minutes=rnd.randint(30, 240))).replace(microsecond=0)
                st, d, _ = api.rufen("POST", f"/fahrer/{eid}/sessions",
                                     datei=("fahrt.gpx", rest_messung.gpx(start, rnd.randint(2, 7), rnd.uniform(4.0, 5.4), rnd.random())),
                                     felder={"fremd_id": f"{eid}-{int(time.time())}", "warten": "20"})
                n += 1
                log(aktion="upload", fahrer=eid, status=st, ergebnis=(d or {}).get("status") if isinstance(d, dict) else str(d)[:80])
            elif r < 0.7:
                st, d, _ = api.rufen("GET", "/bestenlisten")
                log(aktion="bestenliste", status=st)
            elif r < 0.85:
                st, d, _ = api.rufen("GET", "/rekorde")
                log(aktion="rekorde", status=st)
            else:
                st, d, _ = api.rufen("GET", f"/ereignisse?since={cursor}")
                if st == 200 and isinstance(d, dict):
                    cursor = d.get("bis", cursor)
                log(aktion="ereignisse", status=st, bis=cursor)
        except Exception as exc:  # noqa: BLE001 — ruhiger Betrieb: weitermachen
            log(aktion="fehler", fehler=f"{type(exc).__name__}: {exc}"[:200])
        time.sleep(rnd.uniform(40, 150))
    log(aktion="ende", uploads=n)


if __name__ == "__main__":
    main()
