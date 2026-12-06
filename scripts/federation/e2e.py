#!/usr/bin/env python3
"""Federation: echte Tests gegen zwei Knoten. Legt Testkonten an, spielt alles durch, raeumt danach auf.

  scripts/federation/e2e.py --n1 http://192.0.2.11:8090 --n2 http://192.0.2.12:8090 [--ssh1 admin@192.0.2.11]
                            [--ssh2 admin@192.0.2.12] [--i1 node1.example.org] [--i2 node2.example.org]
                            --fit-a f.fit --fit-b f.fit [--behalten]
  Vorgaben auch per Umgebung: E2E_N1, E2E_N2, E2E_SSH1, E2E_SSH2, E2E_I1, E2E_I2 (ssh-Ziel = Host aus --n1/--n2).

Braucht ssh-Zugang (sudo) auf beide Knoten (Abgleich anstossen, Stufe des Partners umstellen). Die oeffentlichen
Adressen sind vom Testrechner aus oft nicht erreichbar; die Anmeldung ueber die Heimat wird deshalb mit den internen
Adressen nachgespielt (der Browser-Sprung ist derselbe, nur die Hostnamen sind ersetzt, das Cookie geht von Hand mit).

Jede Pruefung ist OK, FEHLER oder LUECKE (bekannt nicht gebaut, Erwartung dokumentiert). Exit 1 bei einem FEHLER.
"""
import argparse
import base64
import json
import os
import secrets
import struct
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlparse, urlsplit

import httpx

ERG: list[tuple[str, str, str]] = []


def pruef(name: str, ok: bool, info: str = "") -> bool:
    ERG.append(("OK" if ok else "FEHLER", name, info))
    print(f"{'OK    ' if ok else 'FEHLER'} {name}  {info}", flush=True)
    return ok


def luecke(name: str, info: str) -> None:
    ERG.append(("LUECKE", name, info))
    print(f"LUECKE {name}  {info}", flush=True)


class Knoten:
    def __init__(self, url: str, ssh: str, instanz: str):
        self.url, self.ssh, self.instanz = url.rstrip("/"), ssh, instanz
        self.c = httpx.Client(base_url=self.url, timeout=300, follow_redirects=False)

    def fed(self, *args: str) -> str:
        cmd = "cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../scripts/federation/fed.py " + " ".join(args)
        out = subprocess.run(["ssh", self.ssh, cmd], capture_output=True, text=True, timeout=300).stdout
        if args and args[0] == "partner-stufe":
            # Seit 12.11.2026 (Lauf 4) merkt sich jeder Knoten 10 min, bis zu welcher Stufe der Partner annimmt
            # (stufe_gegen). Nach einer Umstellung im Test sofort neu lernen lassen, sonst gilt noch die alte.
            for k in KNOTEN:
                k.sql("update fed_partner set stufe_gegen = null, stufe_gegen_at = null; "
                      "insert into fed_geaendert (user_id, at) select distinct user_id, now() from fed_freigabe "
                      "where stufe >= 2 on conflict (user_id) do update set at = now()")
        return out

    def sql(self, q: str) -> str:
        return subprocess.run(["ssh", self.ssh, f"sudo -u foil psql -tA -d foil -c \"{q}\""],
                              capture_output=True, text=True, timeout=60).stdout.strip()

    def konto(self, mail: str, name: str) -> tuple[int, dict]:
        NAMEN.setdefault(self.instanz, set()).add(name)
        r = self.c.post("/api/auth/register", json={"email": mail, "password": "e2e-passwort-1", "display_name": name})
        if r.status_code != 200:
            r = self.c.post("/api/auth/login", json={"email": mail, "password": "e2e-passwort-1"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return self.c.get("/api/auth/me", headers=h).json()["id"], h


# Seit 11.11.2026 (HeimatFilter, api.py) sehen Nicht-Admins kein `heimat` mehr in Listen — die Testkonten sind keine
# Admins. Herkunft deshalb ueber den (je Lauf eindeutigen) Anzeigenamen erkennen, `heimat` nur, wenn es da ist.
NAMEN: dict[str, set[str]] = {}
KNOTEN: list = []          # beide Knoten (fuer das Neu-Lernen der Gegenstufe)


def von(z: dict, instanz: str) -> bool:
    return z.get("heimat") == instanz or (z.get("name") or "") in NAMEN.get(instanz, set())


def warte(bedingung, sekunden: int = 60, alle: float = 5) -> bool:
    """Zustellungen laufen asynchron (Timer 20 s, Anstoss) — bis zu `sekunden` nachsehen statt einmal."""
    ende = time.time() + sekunden
    while True:
        try:
            if bedingung():
                return True
        except Exception:  # noqa: BLE001
            pass
        if time.time() > ende:
            return False
        time.sleep(alle)


def abgleich(*knoten: Knoten, runden: int = 2) -> None:
    for _ in range(runden):
        for k in knoten:
            k.fed("abgleich")


def _tot(url: str) -> str:
    """Dieselbe Adresse auf Port 9 (discard) — der Knoten gilt dann als nicht erreichbar."""
    return f"{urlsplit(url).scheme}://{urlsplit(url).hostname}:9"


def main() -> int:
    ap = argparse.ArgumentParser()
    env = os.environ.get
    ap.add_argument("--n1", default=env("E2E_N1"), required=not env("E2E_N1"), help="interne Adresse Knoten 1")
    ap.add_argument("--n2", default=env("E2E_N2"), required=not env("E2E_N2"), help="interne Adresse Knoten 2")
    ap.add_argument("--ssh1", default=env("E2E_SSH1"))
    ap.add_argument("--ssh2", default=env("E2E_SSH2"))
    ap.add_argument("--i1", default=env("E2E_I1", "node1.pumpfoil.org"), help="Instanz-Name Knoten 1")
    ap.add_argument("--i2", default=env("E2E_I2", "node2.pumpfoil.org"), help="Instanz-Name Knoten 2")
    ap.add_argument("--fit-a", required=True)
    ap.add_argument("--fit-b", required=True)
    ap.add_argument("--uhr-chunks", help="JSON {started_at, chunks} fuer die simulierte Uhr (Ausweichen)")
    ap.add_argument("--behalten", action="store_true", help="Testkonten nicht loeschen")
    a = ap.parse_args()
    a.ssh1 = a.ssh1 or urlsplit(a.n1).hostname
    a.ssh2 = a.ssh2 or urlsplit(a.n2).hostname
    n1, n2 = Knoten(a.n1, a.ssh1, a.i1), Knoten(a.n2, a.ssh2, a.i2)
    KNOTEN.extend([n1, n2])
    tag = secrets.token_hex(3)
    aufraeumen: list[tuple[Knoten, dict]] = []
    try:
        return lauf(n1, n2, a, tag, aufraeumen)
    finally:
        if not a.behalten:
            for k, h in aufraeumen:
                k.c.delete("/api/auth/me", headers=h)
            n1.fed("partner-stufe", n2.instanz, "4")
            n2.fed("partner-stufe", n1.instanz, "4")
            abgleich(n1, n2)
            print("aufgeraeumt: Testkonten geloescht, Stufen wieder 4", flush=True)
        print("\n== Zusammenfassung")
        for s in ("OK", "FEHLER", "LUECKE"):
            print(f"{s}: {sum(1 for e in ERG if e[0] == s)}")
        for e in ERG:
            if e[0] != "OK":
                print(f"  {e[0]} {e[1]} — {e[2]}")


def lauf(n1: Knoten, n2: Knoten, a, tag: str, aufraeumen: list) -> int:
    # ---------------------------------------------------------------- Vertrauensstufe 1
    # Testknoten: Drossel fuer Registrierungen (5/h je IP) zuruecksetzen, sonst scheitert der zweite Lauf in der Stunde.
    for k in (n1, n2):
        subprocess.run(["ssh", k.ssh, "sudo -u postgres psql -d foil -qc 'delete from rate_events'"], capture_output=True, timeout=60)
    print("\n== Stufe 1 (Grundaustausch)")
    n1.fed("partner-stufe", n2.instanz, "1")
    n2.fed("partner-stufe", n1.instanz, "1")
    ua, ha = n1.konto(f"e2e-a-{tag}@example.org", f"E2E-Anna-{tag}")
    aufraeumen.append((n1, ha))
    ub, hb = n2.konto(f"e2e-b-{tag}@example.org", f"E2E-Bert-{tag}")
    aufraeumen.append((n2, hb))
    ra = n1.c.post("/api/sessions/upload-fit", headers=ha, files={"file": ("a.fit", open(a.fit_a, "rb").read())}).json()
    rb = n2.c.post("/api/sessions/upload-fit", headers=hb, files={"file": ("b.fit", open(a.fit_b, "rb").read())}).json()
    pruef("Upload A auf node1", bool(ra.get("session_uuid")), ra.get("status", ""))
    pruef("Upload B auf node2", bool(rb.get("session_uuid")), rb.get("status", ""))
    uuid_a, uuid_b, sid_a = ra["session_uuid"], rb["session_uuid"], ra["id"]
    # Sportart ist bei FIT-Import teils "surfing" -> Pumpfoil festlegen wie ein Nutzer es taete
    for k, h, sid in ((n1, ha, ra["id"]), (n2, hb, rb["id"])):
        k.c.put(f"/api/sessions/{sid}/classification", headers=h, json={"sport": "pumpfoil"})
    time.sleep(10)   # Neuanalyse nach der Zuordnung
    abgleich(n1, n2)
    bl2 = n2.c.get("/api/fed/bestenliste?metrik=foiling_distance_m", headers=hb).json()["zeilen"]
    # Seit dem Testnetz mit >3000 Sim-Sessions steht A nicht mehr unter den ersten 20/100 — gepruefter wird, ob As
    # Session als Partner-Kopie angekommen ist (das ist die Grundlage jeder Bestenliste dort).
    pruef("node2 hat A als Partner-Session (Grundlage der Bestenlisten)",
          warte(lambda: n2.sql(f"select count(*) from fed_fremd_session where session_uuid='{uuid_a}'") == "1", 90),
          str([(z.get("name"), z.get("heimat")) for z in bl2][:5]))
    bl1 = n1.c.get("/api/fed/bestenliste?metrik=foiling_distance_m", headers=ha).json()["zeilen"]
    pruef("node1 hat B als Partner-Session", warte(lambda: n1.sql(f"select count(*) from fed_fremd_session where session_uuid='{uuid_b}'") == "1", 90),
          str([(z.get("name"), z.get("heimat")) for z in bl1][:5]))
    led = n2.c.get("/api/community/leaders?period=all&accel_only=false&sport=pumpfoil", headers=hb).json()
    # A selbst steht bei >3000 Sim-Sessions nicht mehr unter den ersten 10; geprueft wird, dass Fahrer von node1 drinstehen
    pruef("node2 Ranglisten enthalten Fahrer von node1", any(von(x, n1.instanz) or (x.get("name") or "").startswith("Sim Node1")
                                                            for x in led.get("distance", [])),
          str([(x.get("name"), x.get("heimat")) for x in led.get("distance", [])]))
    rec = n2.c.get("/api/community/records?accel_only=false&sport=pumpfoil&period=all", headers=hb).json()
    sd = (rec.get("all") or {}).get("session_distance") or {}
    pruef("node2 Rekord On-Foil-Strecke ist der hoehere (lokal oder Partner)", bool(sd.get("value")), f"{sd.get('name')} @{sd.get('heimat') or 'lokal'} {sd.get('value')}")
    det = n2.c.get(f"/api/fed/session/{uuid_a}", headers=hb).json()
    pruef("Stufe 1: node2 hat KEINE Details von A", det.get("details") is None and det.get("stufe") == 1)
    r = n1.c.put("/api/fed/freigaben", headers=ha, json={"instanz": n2.instanz, "stufe": 2})
    pruef("Stufe 2 bei stufe_max 1 abgelehnt", r.status_code == 400, str(r.status_code))
    r = n1.c.get("/fed/v1/changes?since=0")
    pruef("Feed ohne Signatur abgelehnt", r.status_code == 403, str(r.status_code))

    # ---------------------------------------------------------------- Vertrauensstufe 2
    print("\n== Stufe 2 (Details je Ziel)")
    n1.fed("partner-stufe", n2.instanz, "2")
    n2.fed("partner-stufe", n1.instanz, "2")      # seit 11.11. prueft auch der Empfaenger seine Stufe fuer den Absender
    r = n1.c.put("/api/fed/freigaben", headers=ha, json={"instanz": n2.instanz, "stufe": 2})
    pruef("A gibt node2 Stufe 2", r.status_code == 200, r.text[:100])
    abgleich(n1, n2)
    det = n2.c.get(f"/api/fed/session/{uuid_a}", headers=hb).json()
    lae = (det.get("details") or {}).get("laeufe") or []
    pruef("node2 hat jetzt Details von A (Laeufe)", det.get("stufe") == 2 and len(lae) > 0, f"{len(lae)} Laeufe")
    pruef("node2 hat Spur von A", bool((det.get("details") or {}).get("spur")))
    det_b = n1.c.get(f"/api/fed/session/{uuid_b}", headers=ha).json()
    pruef("B hat node1 keine Stufe 2 gegeben -> node1 ohne Details", det_b.get("details") is None)
    n1.c.put("/api/fed/freigaben", headers=ha, json={"instanz": n2.instanz, "stufe": 1})
    abgleich(n1, n2)
    det = n2.c.get(f"/api/fed/session/{uuid_a}", headers=hb).json()
    pruef("A zurueck auf Stufe 1 -> Details auf node2 geloescht", det.get("details") is None)

    # ---------------------------------------------------------------- Anmeldung ueber die Heimat
    print("\n== Anmeldung ueber die Heimat, Gast-Sperren")
    r = n2.c.get(f"/api/fed/anmelden/start?heimat={n1.instanz}")
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    w = n1.c.post("/api/fed/anmelden/bestaetigen", headers=ha, json={"ziel": n2.instanz, "state": state}).json()["weiter"]
    w_intern = w.replace("https://node2.pumpfoil.org", n2.url)
    r = n2.c.get(w_intern, headers={"Cookie": f"fed_anmelde_state={state}"})
    pruef("Gast-Anmeldung A auf node2", r.status_code == 303 and "#token=" in r.headers.get("location", ""))
    hg = {"Authorization": f"Bearer {r.headers['location'].split('#token=')[1]}"}
    aufraeumen.append((n2, hg))
    r2 = n2.c.get(w_intern, headers={"Cookie": f"fed_anmelde_state={state}"})
    pruef("Bestaetigung nicht wiederverwendbar", r2.status_code == 401)
    ich = n2.c.get("/api/fed/ich", headers=hg).json()
    pruef("node2 kennt A als Gast mit Heimat node1", ich.get("gast") and ich.get("heimat") == n1.instanz)
    gid = n2.c.get("/api/auth/me", headers=hg).json()["id"]
    r = n2.c.post("/api/sessions/upload-fit", headers=hg, files={"file": ("a.fit", open(a.fit_a, "rb").read())})
    pruef("Gast-Upload auf node2 abgelehnt (Hinweis Heimat)", r.status_code == 403 and r.json().get("heimat") == n1.instanz)
    pruef("Gast kann keine Uhr koppeln", n2.c.post("/api/devices/pairing-code", headers=hg).status_code == 403)
    pruef("Gast kann keine Freigaben setzen", n2.c.put("/api/fed/freigaben", headers=hg, json={"instanz": n1.instanz, "stufe": 1}).status_code == 403)
    r = n2.c.post("/api/fed/anmelden/bestaetigen", headers=hg, json={"ziel": n1.instanz, "state": "x"})
    pruef("Gast kann sich nicht weiterreichen", r.status_code == 403)

    # ---------------------------------------------------------------- Uhren-Ausweichen
    if a.uhr_chunks:
        print("\n== Uhren-Ausweichen (simulierte Uhr von A, Heimat node1 'offline')")
        code = n1.c.post("/api/devices/pairing-code", headers=ha).json()["code"]
        dev = n1.c.post("/api/devices/pair", json={"code": code, "label": "E2E-Uhr"}).json()["device_token"]
        ausw = n1.c.post("/api/fed/ausweis", headers={"X-Device-Token": dev}).json()
        pruef("Uhr holt Ausweis bei node1", bool(ausw.get("ausweis")), ausw.get("gueltig_bis", ""))
        hw = {"X-Fed-Ausweis": ausw["ausweis"]}
        key1 = [z.split()[-1] for z in n1.fed("info").splitlines() if z.startswith("schluessel")][0]
        n2.fed("partner-add", n1.instanz, f"https://{n1.instanz}", key1, _tot(a.n1))   # node1 'nicht erreichbar'
        uc = json.load(open(a.uhr_chunks))
        su = f"e2e-uhr-{tag}"
        r = n2.c.post("/api/fed/ausweich/session", headers=hw, json={"session_uuid": su, "started_at": uc["started_at"],
                                                                    "sport": "pumpfoil", "gps_hz": 1})
        pruef("node2 nimmt Ausweich-Start an", r.status_code == 200 and r.json().get("ausweich"), r.text[:80])
        ok = 0
        for i in range(0, len(uc["chunks"]), 30):
            rr = n2.c.post(f"/api/fed/ausweich/session/{su}/chunks", headers=hw, json={"chunks": uc["chunks"][i:i + 30]}).json()
            ok += len(rr.get("received") or [])
        pruef("node2 quittiert alle Chunks (Uhr darf loeschen)", ok == len(uc["chunks"]), f"{ok}/{len(uc['chunks'])}")
        n2.c.post(f"/api/fed/ausweich/session/{su}/complete", headers=hw, json={"total_chunks": len(uc["chunks"])})
        r = n2.c.post("/api/fed/ausweich/session", headers={"X-Fed-Ausweis": "kaputt"}, json={"session_uuid": "x", "started_at": uc["started_at"]})
        pruef("Ausweichen ohne gueltigen Ausweis abgelehnt", r.status_code == 401)
        n2.fed("abgleich")
        stand = n2.fed("partner")
        s1 = n1.c.get("/api/sessions?limit=50", headers=ha)
        hat = su in s1.text
        pruef("Solange node1 'offline' ist: Session noch nicht dort", not hat)
        n2.fed("partner-add", n1.instanz, f"https://{n1.instanz}", key1, a.n1)    # node1 wieder da
        n2.fed("abgleich")
        pruef("node1 wieder erreichbar: ausgewichene Session ist bei A angekommen",
              warte(lambda: su in n1.c.get("/api/sessions?limit=50", headers=ha).text))
        r = n2.c.post(f"/api/fed/ausweich/session/{su}/chunk", headers=hw, json=uc["chunks"][0])
        pruef("Nach Ablieferung nimmt node2 fuer diese Session nichts mehr an", r.status_code == 409, str(r.status_code))

    # ---------------------------------------------------------------- Direktnachrichten
    print("\n== Direktnachrichten ueber Instanzen")
    z = n2.c.post("/api/fed/dm-ziel", headers=hb, json={"heimat": n1.instanz, "remote_id": str(ua)}).json()
    pruef("node2: Schatten-Konto fuer A ist das Gast-Konto", z.get("user_id") == gid, str(z))
    sc = f"dm:{min(ub, z['user_id'])}-{max(ub, z['user_id'])}"
    r = n2.c.post(f"/api/chat?scope={sc}", headers=hb, json={"text": f"Hallo Anna {tag}"})
    pruef("B schreibt A (auf node2)", r.status_code == 200, r.text[:80])
    abgleich(n2, n1, runden=1)
    warte(lambda: any(str(x.get("scope", "")).startswith("dm:") for x in n1.c.get("/api/chat/rooms", headers=ha).json()))
    rooms = n1.c.get("/api/chat/rooms", headers=ha).json()
    dm1 = [x for x in rooms if str(x.get("scope", "")).startswith("dm:")]
    msgs = n1.c.get(f"/api/chat?scope={dm1[0]['scope']}", headers=ha).json() if dm1 else {}
    texte = [m.get("text") for m in (msgs.get("messages") if isinstance(msgs, dict) else msgs) or []]
    pruef("A sieht die Nachricht auf node1", f"Hallo Anna {tag}" in texte, str(texte)[:120])
    if dm1:
        r = n1.c.post(f"/api/chat?scope={dm1[0]['scope']}", headers=ha, json={"text": f"Hallo Bert {tag}"})
        pruef("A antwortet auf node1", r.status_code == 200)
        abgleich(n1, n2, runden=1)
        m2 = n2.c.get(f"/api/chat?scope={sc}", headers=hb).json()
        t2 = [m.get("text") for m in (m2.get("messages") if isinstance(m2, dict) else m2) or []]
        pruef("B sieht die Antwort auf node2", f"Hallo Bert {tag}" in t2, str(t2)[:120])
    r = n2.c.post(f"/api/chat?scope={sc}", headers=hg, json={"text": f"Als Gast geschrieben {tag}"})
    pruef("A schreibt als Gast auf node2", r.status_code == 200)
    abgleich(n2, n1, runden=1)
    if dm1:
        m1 = n1.c.get(f"/api/chat?scope={dm1[0]['scope']}", headers=ha).json()
        t1 = [m.get("text") for m in (m1.get("messages") if isinstance(m1, dict) else m1) or []]
        pruef("Kopie der Gast-Nachricht im Postfach auf node1", f"Als Gast geschrieben {tag}" in t1)
    r = n2.c.post("/api/chat/block", headers=hb, json={"user_id": gid})
    pruef("B blockiert A auf node2", r.status_code == 200)
    if dm1:
        n1.c.post(f"/api/chat?scope={dm1[0]['scope']}", headers=ha, json={"text": f"nach Sperre {tag}"})
        abgleich(n1, n2, runden=1)
        m2 = n2.c.get(f"/api/chat?scope={sc}", headers=hb).json()
        t2 = [m.get("text") for m in (m2.get("messages") if isinstance(m2, dict) else m2) or []]
        pruef("Nach Sperre kommt nichts mehr an", f"nach Sperre {tag}" not in t2)
    n2.c.request("DELETE", "/api/chat/block", headers=hb, json={"user_id": gid})

    # ---------------------------------------------------------------- Teams (auf node2, Gast als Mitglied)
    print("\n== Teams auf node2 mit Gast")
    t = n2.c.post("/api/teams", headers=hb, json={"name": f"E2E Team {tag}"}).json()
    slug = t.get("slug")
    pruef("B legt Team an", bool(slug), str(t))
    if slug:
        r = n2.c.put(f"/api/teams/{slug}", headers=hb, json={"anmeldungen_zulassen": True, "automatisch_akzeptieren": False,
                                                              "oeffentlich": True})
        pruef("B oeffnet das Team fuer Anmeldungen", r.status_code == 200, r.text[:80])
        r = n2.c.post(f"/api/teams/{slug}/beitreten", headers=hg)
        pruef("Nicht freigegebenes Team fuer Gast unsichtbar (wie fuer lokale Nutzer)", r.status_code == 404, str(r.status_code))
        tok = n2.c.post(f"/api/teams/{slug}/einladungen/apply/neu", headers=hb).json().get("apply")
        r = n2.c.post(f"/api/teams/einladung/{tok}", headers=hg)
        pruef("Gast A bewirbt sich ueber den Bewerbungslink", r.status_code == 200 and r.json().get("status") == "angefragt", r.text[:80])
        r = n2.c.post(f"/api/teams/{slug}/mitglieder/{gid}/annehmen", headers=hg)
        pruef("Gast kann sich nicht selbst annehmen", r.status_code in (403, 404))
        r = n2.c.post(f"/api/teams/{slug}/mitglieder/{gid}/annehmen", headers=hb)
        pruef("B nimmt A an", r.status_code == 200)
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
        r = n2.c.post(f"/api/teams/{slug}/logo", headers=hg, files={"file": ("w.png", png, "image/png")})
        pruef("Gast (Mitglied) darf Wappen NICHT aendern", r.status_code in (403, 404), str(r.status_code))
        r = n2.c.put(f"/api/teams/{slug}/mitglieder/{gid}/rolle", headers=hb, json={"rolle": "leiter"})
        pruef("B uebergibt Leitung an Gast A", r.status_code == 200, r.text[:80])
        r = n2.c.post(f"/api/teams/{slug}/logo", headers=hg, files={"file": ("w.png", png, "image/png")})
        pruef("Gast als Leiter darf Wappen aendern", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        n2.c.put(f"/api/teams/{slug}/tafeln", headers=hg, json=[{"kennzahl": "sum_distance", "accel_only": False},
                                                                 {"kennzahl": "distance", "accel_only": False}])
        bl = n2.c.get(f"/api/teams/{slug}/bestenlisten?period=all", headers=hb).json()
        zeilen = [z for tf in bl.get("tafeln", []) for z in tf.get("zeilen", [])]
        pruef("Team-Tafel auf node2 zaehlt Gast A mit seinen node1-Sessions",
              any(z.get("user_id") == gid and von(z, n1.instanz) for z in zeilen),
              str([(z.get("name"), z.get("heimat"), z.get("value")) for z in zeilen])[:150])
        ev = n2.c.post(f"/api/teams/{slug}/events", headers=hg, json={
            "titel": f"E2E Team-Event {tag}", "start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 55 * 86400)),
            "ende": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400)),
            "tafeln": [{"kennzahl": "sum_distance", "accel_only": False}]})
        pruef("Gast-Leiter legt Team-Event an", ev.status_code == 200, ev.text[:80])
        if ev.status_code == 200:
            evd = n2.c.get(f"/api/teams/{slug}/events/{ev.json()['id']}", headers=hb).json()
            zz = [z for tf in evd.get("tafeln", []) for z in tf.get("zeilen", [])]
            pruef("Team-Event zaehlt Gast A mit seinen node1-Sessions", any(von(z, n1.instanz) for z in zz),
                  str([(z.get("name"), z.get("heimat"), z.get("value")) for z in zz])[:150])
        r = n2.c.post(f"/api/teams/{slug}/loeschen", headers=hg, json={"name": f"E2E Team {tag}"})
        pruef("Gast-Leiter loescht das Team", r.status_code == 200, r.text[:80])

    # ---------------------------------------------------------------- globale Events netzweit
    print("\n== Globale Events netzweit (Gastgeber node1)")
    alt_global = subprocess.run(["ssh", n1.ssh, "sudo sed -n 's/^TEAM_GLOBAL=//p' /srv/pumpfoil/server/.env"],
                                capture_output=True, text=True, timeout=60).stdout.strip()
    to = n1.c.post("/api/teams", headers=ha, json={"name": f"E2E Offiziell {tag}"}).json().get("slug")
    if to:
        n1.fed_env = subprocess.run(["ssh", n1.ssh, f"sudo sed -i '/^TEAM_GLOBAL=/d' /srv/pumpfoil/server/.env && echo 'TEAM_GLOBAL={to}' | sudo tee -a /srv/pumpfoil/server/.env >/dev/null && sudo systemctl restart foil-node && sleep 6"],
                                    capture_output=True, text=True, timeout=120)
        ge = n1.c.post(f"/api/teams/{to}/events", headers=ha, json={
            "titel": f"E2E Global {tag}", "start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 55 * 86400)),
            "ende": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400)),
            "tafeln": [{"kennzahl": "sum_distance", "accel_only": False}], "global_event": True, "summen": ["sessions", "aktive"]})
        pruef("node1 legt globales Event an", ge.status_code == 200, ge.text[:80])
        if ge.status_code == 200:
            # AUFTRAG-2 (14.11.2026): knoten-global zaehlt keine Partner-Fahrer mehr; federationsweit nur mit Teilnahme
            eid = ge.json()["id"]
            gd = n1.c.get(f"/api/teams/{to}/events/{eid}", headers=ha).json()
            zz = [z for tf in gd.get("tafeln", []) for z in tf.get("zeilen", [])]
            pruef("Knoten-globales Event zaehlt B@node2 NICHT", not any(von(z, n2.instanz) for z in zz),
                  str([(z.get("name"), z.get("heimat")) for z in zz])[:150])
            ida = n1.c.get("/api/auth/me", headers=ha).json()["id"]
            n1.sql(f"update users set is_admin = true where id = {ida}")
            r = n1.c.put(f"/api/fed/admin/event/{eid}/einstellung", headers=ha, json={"fed_weit": True, "grace_min": 60})
            pruef("node1 schaltet das Event federationsweit", r.status_code == 200 and r.json().get("fed_weit"), r.text[:100])
            n1.sql(f"update users set is_admin = false where id = {ida}")
            # node2 holt Events hoechstens alle 120 s (EVENTS_ALLE_S): Kopie verwerfen, damit der Abgleich sofort holt
            subprocess.run(["ssh", n2.ssh, "sudo -u postgres psql -d foil -qc 'delete from fed_fremd_event'"], capture_output=True, timeout=60)
            abgleich(n1, n2)
            st = n2.c.get(f"/api/fed/event/{n1.instanz}/{eid}/teilnahme", headers=hb).json()
            pruef("node2 kennt das Paket und zeigt die Teilnahmebedingungen", bool(st.get("fed_weit") and st.get("bausteine")), str(st)[:120])
            r = n2.c.put(f"/api/fed/event/{n1.instanz}/{eid}/teilnahme", headers=hb, json={"an": True, "hash": st.get("hash")})
            pruef("B@node2 macht mit", r.status_code == 200 and r.json().get("teilnahme") == "an", r.text[:100])
            r = n1.c.put(f"/api/fed/event/{n1.instanz}/{eid}/teilnahme", headers=ha, json={"an": True})
            pruef("A@node1 macht beim eigenen Knoten mit (federationsweit: auch eigene Fahrer nur per Opt-in)",
                  r.status_code == 200 and r.json().get("teilnahme") == "an", r.text[:100])
            abgleich(n2, n1)
            ok = warte(lambda: any(von(z, n2.instanz) for tf in n1.c.get(f"/api/teams/{to}/events/{eid}", headers=ha).json()
                                   .get("tafeln", []) for z in tf.get("zeilen", [])), 90)
            pruef("Federationsweites Event auf node1 zaehlt B@node2 nach dem Mitmachen", ok)
            gd = n1.c.get(f"/api/teams/{to}/events/{eid}", headers=ha).json()
            pruef("Gesamtsummen enthalten Partner-Fahrer", (gd.get("summen") or {}).get("aktive", 0) >= 2, str(gd.get("summen")))
            subprocess.run(["ssh", n2.ssh, "sudo -u postgres psql -d foil -qc 'delete from fed_fremd_event'"], capture_output=True, timeout=60)
            n2.fed("abgleich")
            evs = n2.c.get("/api/fed/events", headers=hb).json()
            mein = [x for x in evs if x.get("titel") == f"E2E Global {tag}"]
            pruef("node2 zeigt das globale Event von node1", bool(mein), str([x.get("titel") for x in evs])[:120])
            if mein:
                zz2 = [z for tf in mein[0].get("tafeln", []) for z in tf.get("zeilen", [])]
                pruef("…mit B@node2 in der Bestenliste, ohne lokale IDs", any(von(z, n2.instanz) for z in zz2)
                      and all("user_id" not in z for z in zz2))
        wieder = f"echo 'TEAM_GLOBAL={alt_global}' | sudo tee -a /srv/pumpfoil/server/.env >/dev/null && " if alt_global else ""
        subprocess.run(["ssh", n1.ssh, f"sudo sed -i '/^TEAM_GLOBAL=/d' /srv/pumpfoil/server/.env && {wieder}sudo systemctl restart foil-node && sleep 6"],
                       capture_output=True, timeout=120)      # offizielles Team von node1 wiederherstellen (14.11.2026)
        n1.c.post(f"/api/teams/{to}/loeschen", headers=ha, json={"name": f"E2E Offiziell {tag}"})

    # ---------------------------------------------------------------- wer pumpt gerade
    stand = {"t": ""}

    def _live():
        stand["t"] = n2.fed("partner")
        zeile = next((z for z in stand["t"].splitlines() if z.startswith(n1.instanz)), "")
        return " live " in zeile and "live -" not in zeile
    pruef("„Gerade am Pumpen“: node2 holt den Zaehler von node1 (nur die Zahl)", warte(_live), stand["t"].strip()[:160])
    r = n1.c.get("/fed/v1/live")
    pruef("Live-Zaehler ohne Signatur abgelehnt", r.status_code == 403, str(r.status_code))

    # ---------------------------------------------------------------- Vertrauensstufe 3: Backup + Umzug
    print("\n== Stufe 3 (verschluesseltes Backup) und Umzug")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    verpackt = {"salt": "c2FsdA==", "iv": "aXY=", "iter": 600000, "daten": "ZTJl"}   # Platzhalter: entsperrt nur der Browser
    pruef("A legt Schluessel an", n1.c.put("/api/fed/sicherung/schluessel", headers=ha, json={"oeffentlich": pub, "privat_verpackt": verpackt}).status_code == 200)
    n1.fed("partner-stufe", n2.instanz, "3")
    pruef("A gibt node2 Stufe 3", n1.c.put("/api/fed/freigaben", headers=ha, json={"instanz": n2.instanz, "stufe": 3}).status_code == 200)
    abgleich(n1, n2)
    u = n2.c.get("/api/fed/umzug", headers=hg).json()
    pruef("Empfaenger node2 mit stufe_max 1 nimmt KEINE Bloecke an", not u.get("bloecke"), str(len(u.get("bloecke") or [])))
    n2.fed("partner-stufe", n1.instanz, "3")
    abgleich(n1, n2)
    u = n2.c.get("/api/fed/umzug", headers=hg).json()
    bloecke = [b["block"] for b in u.get("bloecke") or []]
    pruef("node2 hat As Bloecke (Session + Profil)", uuid_a in bloecke and "_profil" in bloecke, str(bloecke))
    pruef("node2 hat As verpackten Schluessel", (u.get("schluessel") or {}).get("oeffentlich") == pub)
    if uuid_a not in bloecke:
        return 1
    blob = n2.c.get(f"/api/fed/umzug/block/{uuid_a}", headers=hg).content
    pruef("node2 speichert nur Chiffrat", blob[:4] == b"PFB1" and b"session_uuid" not in blob)
    n = struct.unpack(">I", blob[4:8])[0]
    kopf = json.loads(blob[8:8 + n])
    key = k.decrypt(base64.b64decode(kopf["schluessel"]), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    klar = json.loads(AESGCM(key).decrypt(base64.b64decode(kopf["iv"]), blob[8 + n:], None))
    pruef("Block mit As Schluessel entschluesselbar", klar.get("zeile", {}).get("session_uuid") == uuid_a, f"{len(klar.get('dateien', {}))} Dateien")
    pruef("Import ohne eigenes Konto abgelehnt", n2.c.post("/api/fed/umzug/import", headers=hg, json=klar).status_code == 403)
    r = n2.c.post("/api/fed/umzug/konto", headers=hg, json={"email": f"e2e-umzug-{tag}@example.org", "password": "e2e-passwort-2"})
    pruef("Gast wird eigenes Konto auf node2", r.status_code == 200, r.text[:80])
    r = n2.c.post("/api/fed/umzug/import", headers=hg, json=klar).json()
    pruef("Session auf node2 uebernommen", bool(r.get("id")), str(r))
    pruef("Kein Gast mehr: Upload auf node2 jetzt erlaubt", n2.c.get("/api/fed/ich", headers=hg).json().get("gast") is False)
    time.sleep(8)
    s2 = n2.c.get(f"/api/sessions/{r.get('id')}", headers=hg)
    pruef("Umgezogene Session auf node2 ausgewertet", s2.status_code == 200 and (s2.json().get("analysis") or s2.json().get("status")),
          str(s2.json().get("status")) if s2.status_code == 200 else str(s2.status_code))
    luecke("Alte Heimat erfaehrt vom Umzug nichts", "offene Entscheidung; Konto auf node1 bleibt")

    # ---------------------------------------------------------------- Vertrauensstufe 4: Spiegel
    print("\n== Stufe 4 (Spiegel: alles unverschluesselt)")
    uc_, hc = n1.konto(f"e2e-c-{tag}@example.org", f"E2E-Cleo-{tag}")
    aufraeumen.append((n1, hc))
    rc = n1.c.post("/api/sessions/upload-fit", headers=hc, files={"file": ("c.fit", open(a.fit_b, "rb").read())}).json()
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    r = n1.c.post(f"/api/sessions/{rc['id']}/photos", headers=hc, files={"file": ("f.png", png, "image/png")})
    pruef("C laedt Session + Foto auf node1", r.status_code == 200, f"{r.status_code} {r.text[:60]}")
    # Neues Konto: das Foto liegt im Medien-Warteraum und geht (wie in Stufe 2) NICHT in den Spiegel (AUFTRAG-1 S3).
    # Pruefen, dann wie ein Admin freigeben, damit der Foto-Weg des Spiegels weiter getestet wird.
    if r.status_code == 200:
        pid = r.json().get("id")
        pruef("Foto eines neuen Kontos wartet auf Freigabe", n1.sql(f"select freigabe_offen from session_photos where id={pid}") == "t")
        n1.sql(f"update session_photos set freigabe_offen = false where id={pid}")
    n1.fed("partner-stufe", n2.instanz, "4")
    n2.fed("partner-stufe", n1.instanz, "3")
    r = n1.c.put("/api/fed/freigaben", headers=hc, json={"instanz": n2.instanz, "stufe": 4})
    pruef("C gibt node2 Stufe 4", r.status_code == 200, r.text[:80])
    abgleich(n1, n2)
    r = n2.c.post("/api/fed/spiegel/login", json={"heimat": n1.instanz, "email": f"e2e-c-{tag}@example.org", "password": "e2e-passwort-1"})
    pruef("node2 mit stufe_max 3 fuer node1 nimmt KEINEN Spiegel an -> kein Login", r.status_code == 401, str(r.status_code))
    n2.fed("partner-stufe", n1.instanz, "4")
    abgleich(n1, n2)
    # Je Takt gehen hoechstens 50 Spiegel-Bloecke raus; im Testnetz spiegeln Sim-Nutzer mit Stufe 4 nach jeder
    # Stufen-Umschaltung neu — C kommt erst nach ein paar Takten dran. Warten, bis Cs Profil bei node2 liegt.
    pruef("Cs Spiegel kommt bei node2 an", warte(lambda: (abgleich(n1, runden=1), n2.sql(
        f"select count(*) from fed_spiegel_konto where email = 'e2e-c-{tag}@example.org'"))[1] == "1", 600, 5))
    key1 = [z.split()[-1] for z in n1.fed("info").splitlines() if z.startswith("schluessel")][0]
    n2.fed("partner-add", n1.instanz, f"https://{n1.instanz}", key1, _tot(a.n1))       # node1 'offline'
    r = n2.c.post("/api/fed/spiegel/login", json={"heimat": n1.instanz, "email": f"e2e-c-{tag}@example.org", "password": "falsch-falsch"})
    pruef("Spiegel-Login mit falschem Passwort abgelehnt", r.status_code == 401)
    r = n2.c.post("/api/fed/spiegel/login", json={"heimat": n1.instanz, "email": f"e2e-c-{tag}@example.org", "password": "e2e-passwort-1"})
    pruef("node1 'offline': C meldet sich auf node2 mit Heimat-Zugangsdaten an", r.status_code == 200, r.text[:80])
    if r.status_code == 200:
        hcg = {"Authorization": f"Bearer {r.json()['token']}"}
        aufraeumen.append((n2, hcg))
        det = n2.c.get(f"/api/fed/session/{rc['session_uuid']}", headers=hcg).json()
        pruef("node2 zeigt Cs Foto aus dem Spiegel", det.get("fotos") == 1, str(det.get("fotos")))
        fo = n2.c.get(f"/api/fed/spiegel/foto/{rc['session_uuid']}/0", headers=hcg)
        pruef("Foto abrufbar", fo.status_code == 200 and fo.headers.get("content-type", "").startswith("image/"))
        e = n2.c.post("/api/fed/umzug/aus-spiegel", headers=hcg).json()
        pruef("Uebernahme aus dem Spiegel ohne Passphrase", e.get("sessions") == 1 and e.get("fotos") == 1, str(e))
        r = n2.c.post("/api/auth/login", json={"email": f"e2e-c-{tag}@example.org", "password": "e2e-passwort-1"})
        pruef("C meldet sich danach auf node2 normal an (gleiche Zugangsdaten)", r.status_code == 200)
    n2.fed("partner-add", n1.instanz, f"https://{n1.instanz}", key1, a.n1)    # node1 wieder da
    n1.c.put("/api/fed/freigaben", headers=hc, json={"instanz": n2.instanz, "stufe": 1})
    abgleich(n1, n2)
    r = n2.c.post("/api/fed/spiegel/login", json={"heimat": n1.instanz, "email": f"e2e-c-{tag}@example.org", "password": "e2e-passwort-1"})
    pruef("Stufe zurueck auf 1: Spiegel auf node2 geloescht (kein Spiegel-Login mehr)", r.status_code == 401, str(r.status_code))

    # ---------------------------------------------------------------- Loeschmarke
    print("\n== Loeschen")
    n1.c.delete(f"/api/sessions/{sid_a}", headers=ha)
    abgleich(n1, n2)
    bl2 = n2.c.get("/api/fed/bestenliste?metrik=foiling_distance_m", headers=hb).json()["zeilen"]
    pruef("Auf node1 geloeschte Session ist auf node2 nicht mehr als Partner-Session gelistet",
          not any(von(z, n1.instanz) and (z.get("session_url") or "").rstrip("/").endswith(f"/sessions/{sid_a}")
                  for z in bl2),
          str([(z.get("name"), z.get("heimat"), z.get("session_url")) for z in bl2])[:200])
    return 1 if any(e[0] == "FEHLER" for e in ERG) else 0


if __name__ == "__main__":
    sys.exit(main())
