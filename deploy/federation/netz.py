#!/usr/bin/env python3
"""Ein Testnetz aus beliebig vielen Knoten verbinden, mit Stufe, Interaktionen und Relay je Knoten/Paar.

    deploy/federation/netz.py <netz.json>            nur anzeigen, was passieren wuerde
    deploy/federation/netz.py <netz.json> --echt     wirklich eintragen (idempotent, beliebig oft)
    Ohne Datei: Umgebungsvariable NETZ_JSON, sonst netz.beispiel.json neben diesem Skript (nur zum Ansehen).
    … --nur-diese      zusaetzlich alle anderen Partner abschalten, Zwillings-Kennzeichen zuruecknehmen (Umbau, Lauf 2)

netz.json (Beispiel: netz.beispiel.json):
  {"knoten": [{"name": "node1", "ssh": "admin@192.0.2.11", "ssh_port": 22, "host": "host-a",
               "intern": "http://192.0.2.11:8090", "relay": true}, …],
   "verbindungen": ["node1-node2", "node1-node3"],     # fehlt = jeder mit jedem
   "standard_stufe": 2,
   "stufen": {"node1>node2": 4, "node3>node1": 2},      # A erlaubt B hoechstens diese Stufe (Richtung zaehlt)
   "eigen": ["node3>node4", "node4>node3"],             # gleicher Betreiber (Stufe 5), beide Richtungen eintragen
   "ohne_interaktionen": ["node2-node3"]}               # Likes & Kommentare zwischen diesen beiden aus

Abruf-URL: gleicher `host` -> interne Adresse des Partners (kein Hairpin-NAT am Host); anderer Host -> keine, dann geht
der Abruf ueber die oeffentliche Basis-URL (Proxy mit TLS). Instanz, Schluessel und Basis-URL kommen von /fed/v1/info
(von DIESER VM aus ueber die interne bzw. per SSH erreichbare Adresse).

Jan, 11.11.2026: „2-3 weitere VMs aufsetzen damit wir dann ein richtiges netzwerk mit unterschiedlichen leveln testen
koennen".
"""
import json
import os
import subprocess
import sys


def _ssh(k: dict) -> list[str]:
    return ["ssh", "-o", "ConnectTimeout=10", "-p", str(k.get("ssh_port", 22)), k["ssh"]]


def info(k: dict) -> dict:
    r = subprocess.run(_ssh(k) + ["curl -s http://127.0.0.1:8090/fed/v1/info"], capture_output=True, text=True, timeout=30)
    return json.loads(r.stdout)


def fed(k: dict, *args: str, echt: bool) -> str:
    befehl = "cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../scripts/federation/fed.py " + " ".join(
        "'" + a.replace("'", "'\\''") + "'" for a in args)
    if not echt:
        return f"(trocken) {k['name']}: fed.py {' '.join(args[:3])}"
    r = subprocess.run(_ssh(k) + [befehl], capture_output=True, text=True)
    return f"{k['name']}: " + ((r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else "(keine Ausgabe)")


def _netz_datei() -> str:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        return args[0]
    return os.environ.get("NETZ_JSON") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "netz.beispiel.json")


def main() -> None:
    cfg = json.load(open(_netz_datei()))
    echt = "--echt" in sys.argv
    knoten = {k["name"]: k for k in cfg["knoten"]}
    std = int(cfg.get("standard_stufe", 2))
    stufen, eigen = cfg.get("stufen", {}), set(cfg.get("eigen", []))
    ohne = {frozenset(v.split("-")) for v in cfg.get("ohne_interaktionen", [])}
    verb = cfg.get("verbindungen")
    paare = ([tuple(v.split("-")) for v in verb] if verb is not None
             else [(a, b) for a in knoten for b in knoten if a < b])
    i = {n: info(k) for n, k in knoten.items()}
    for n in knoten:
        print(f"{n}: {i[n]['instanz']}  {i[n]['schluessel'][:16]}…  protokoll {i[n].get('protokoll')}")
    if "--nur-diese" in sys.argv:       # Testnetz umbauen (Lauf 2, Kette): alles andere abschalten, Zwillinge zurueck
        for n, k in knoten.items():
            nach = sorted(i[b]["instanz"] for a, b in paare + [(y, x) for x, y in paare] if a == n)
            print(fed(k, "partner-nur", ",".join(nach), echt=echt))
    for x, y in paare:
        for a, b in ((x, y), (y, x)):
            ka, kb, ib = knoten[a], knoten[b], i[b]
            abruf = kb.get("intern", "") if ka.get("host") == kb.get("host") else ""
            print(fed(ka, "partner-add", ib["instanz"], ib["basis_url"], ib["schluessel"], abruf, echt=echt))
            paar = f"{a}>{b}"
            print(fed(ka, "partner-stufe", ib["instanz"], str(int(stufen.get(paar, std))), echt=echt))
            if paar in eigen:
                print(fed(ka, "partner-eigen", ib["instanz"], "an", echt=echt))
            print(fed(ka, "partner-interaktionen", ib["instanz"],
                      "aus" if frozenset((a, b)) in ohne else "an", echt=echt))
    for n, k in knoten.items():
        print(fed(k, "relay", "an" if k.get("relay", True) else "aus", echt=echt))
    if not echt:
        print("TROCKENLAUF — mit --echt eintragen.")


if __name__ == "__main__":
    main()
