#!/usr/bin/env python3
"""Federation verwalten. Aufruf aus server/:

  .venv/bin/python ../scripts/federation/fed.py schluessel            Schluesselpaar anlegen (einmalig)
  .venv/bin/python ../scripts/federation/fed.py info                  eigene Instanz + oeffentlicher Schluessel
  .venv/bin/python ../scripts/federation/fed.py partner-holen <url>   Partner per /fed/v1/info eintragen (fragt nach)
  .venv/bin/python ../scripts/federation/fed.py partner-add <instanz> <basis_url> <schluessel> [<abruf_url>]
  .venv/bin/python ../scripts/federation/fed.py partner-schluessel <instanz>   neuen Schluessel uebernehmen (nur wenn die Serverliste ihn nennt)
                     abruf_url = Adresse fuer Server-zu-Server, wenn die oeffentliche von innen nicht geht
  .venv/bin/python ../scripts/federation/fed.py partner                Partner auflisten
  .venv/bin/python ../scripts/federation/fed.py partner-aus <instanz>  Daten dieses Knotens blockieren (auch kein Relay)
  .venv/bin/python ../scripts/federation/fed.py partner-stufe <instanz> <1-4>   hoechste Stufe, die Nutzer ihm geben duerfen
  .venv/bin/python ../scripts/federation/fed.py partner-eigen <instanz> <an|aus> gleicher Betreiber: alle Nutzer spiegeln
  .venv/bin/python ../scripts/federation/fed.py zwilling               Stufe 5: Partnerliste/Ankuendigung jetzt senden
  .venv/bin/python ../scripts/federation/fed.py zwilling-uebernehmen <instanz>   Ernstfall: alle Nutzer des Zwillings
                     aus dem Spiegel uebernehmen (Konten, Sessions, Fotos, Uhren, Verknuepfungen, DMs), dann DNS umstellen
  .venv/bin/python ../scripts/federation/fed.py abgleich               eigenes Log nachziehen, anstossen, alle holen
                                                                      (das macht der Timer foil-fed-abgleich jede Minute)
  .venv/bin/python ../scripts/federation/fed.py vollabgleich           alle teilenden Fahrer neu vergleichen (nach einem
                                                                      Update, das die Ausgabe aendert; portioniert im Takt)
  .venv/bin/python ../scripts/federation/fed.py rest-anbieter <name> [tage]   REST-Anbieter anlegen + neuer Schluessel
                     (nur einmal sichtbar; bis zu zwei gueltig, der dritte widerruft den aeltesten) — AUFTRAG-6
  .venv/bin/python ../scripts/federation/fed.py rest-liste             REST-Anbieter + Schluessel (Praefix, zuletzt benutzt)
  .venv/bin/python ../scripts/federation/fed.py rest-widerrufen <praefix>   Schluessel sofort ungueltig
  .venv/bin/python ../scripts/federation/fed.py serverliste-einspielen <datei>   signierte Serverliste oder Dokument des Arbeitsschluessels (Paketliste, Fassungen der
                     Auswertung) hier uebernehmen — nur gueltig signiert und mit hoeherer v; die Partner holen sie sich dann
  .venv/bin/python ../scripts/federation/fed.py auswertung            Auswertungsstand: Fingerabdruck, eigene Sessions, Fassung
Liest server/.env (DATABASE_URL, BASE_URL, FED_INSTANZ, FED_SCHLUESSEL).
"""
import json
import os
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2] / "server"
sys.path.insert(0, str(SERVER))
env = SERVER / ".env"
if env.exists():
    for z in env.read_text().splitlines():
        if "=" in z and not z.lstrip().startswith("#"):
            k, v = z.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd, args = sys.argv[1], sys.argv[2:]
    from app.federation import konfig
    if cmd == "schluessel":
        print("angelegt:", konfig.schluessel_erzeugen())
        print("oeffentlich:", konfig.oeffentlich_b64())
        return 0
    if not konfig.aktiv():
        print("FED_INSTANZ ist nicht gesetzt (server/.env)")
        return 1
    if cmd == "hotswap" and os.environ.get("FED_HOTSWAP_ORIGINAL"):      # reiner Ersatzserver: keine eigene Datenbank
        from app.federation import hotswap
        ergebnis = hotswap.lauf(None)
        if "-v" in args:
            print(ergebnis)
        return 0
    from app.db import SessionLocal, init_db
    from app.federation import abgleich, ausgabe
    from app.federation.modelle import FedPartner
    init_db()
    from app.federation.modelle import schema_nachziehen
    schema_nachziehen()
    db = SessionLocal()
    if cmd == "info":
        print(f"instanz:     {konfig.instanz()}\nbasis_url:   {konfig.basis_url()}\nschluessel:  {konfig.oeffentlich_b64()}")
    elif cmd == "partner-holen":
        import httpx
        url = args[0].rstrip("/")
        j = httpx.get(f"{url}/fed/v1/info", timeout=15).json()
        print(f"instanz:    {j['instanz']}\nbasis_url:  {j['basis_url']}\nschluessel: {j['schluessel']}")
        print("Schluessel auf anderem Weg gegenpruefen (z. B. per fed.py info auf dem Partner).")
        if input("eintragen? [j/N] ").strip().lower() != "j":
            return 1
        _add(db, j["instanz"], j["basis_url"], j["schluessel"])
    elif cmd == "partner-add":
        _add(db, *args[:4])
    elif cmd == "partner-schluessel":            # Baustein 7: Partner mit NEUEM Schluessel wieder aufnehmen (12.11.2026)
        # Nur mit gueltiger signierter Serverliste, die genau diesen neuen Schluessel fuer die Instanz nennt — ein
        # Schluesselwechsel ist sicherheitsrelevant (sonst koennte sich jeder mit der Domain als Partner ausgeben).
        import httpx
        from app.federation import serverliste
        inst = args[0].lower()
        p = db.query(FedPartner).filter_by(instanz=inst).first()
        if p is None:
            raise SystemExit(f"{inst} ist kein Partner")
        quelle = (p.abruf_url or p.basis_url).rstrip("/")
        neu = httpx.get(f"{quelle}/fed/v1/info", timeout=15).json().get("schluessel")
        gelistet = serverliste.schluessel_von(inst)
        if not gelistet or neu != gelistet:
            raise SystemExit(f"{inst}: neuer Schluessel nicht durch die signierte Serverliste gedeckt — nichts geaendert")
        if serverliste.gesperrt(inst, neu):
            raise SystemExit(f"{inst}: auch der neue Schluessel ist gesperrt — nichts geaendert")
        konfig.lade_oeffentlich(neu)
        p.schluessel, p.gesperrt_liste_at, p.aktiv, p.cursor = neu, None, True, 0
        db.commit()
        print(f"{inst}: neuer Schluessel {neu[:12]}… uebernommen (Serverliste v{serverliste.aktuell()['v']}), Partner wieder an, Abgleich ab Anfang")
    elif cmd == "serverliste-einspielen":       # 27.11.2026: Fassungen der gemeinsamen Auswertung verteilen
        from app.federation import serverliste
        # 02.12.2026: erkennt die Art — Serverliste (Wurzel) oder eigenes Dokument des Arbeitsschluessels (pakete/fassungen)
        p = json.loads(Path(args[0]).read_text())
        art = serverliste.einspielen(p)
        if art == "serverliste":
            d = serverliste.aktuell() or {}
            print(f"Serverliste v{d.get('v')} uebernommen ({len(serverliste.arbeitsschluessel())} Arbeitsschluessel)")
        elif art:
            d = serverliste.dokument(art) or {}
            print(f"{art} v{d.get('v')} uebernommen (signiert: {serverliste.signiert_von(serverliste.dokument_paket(art), art)})")
        else:
            print("NICHT uebernommen: Signatur ungueltig (Wurzel bzw. Arbeitsschluessel nicht in der Serverliste, falscher "
                  "Zweck, entzogen/abgelaufen) oder nicht hoeher als die vorhandene Version")
            return 1
    elif cmd == "auswertung":
        from app.federation import netzprofil
        print(json.dumps(netzprofil.stand(db), indent=1, ensure_ascii=False))
    elif cmd == "partner":
        for p in db.query(FedPartner).order_by(FedPartner.instanz):
            # Rueckmeldung Fremdknoten 27.11.2026: vorher band das `if/else` die ganze Zeile, ohne live_at fehlte der Name
            live = f"{p.live_anzahl}@{p.live_at:%H:%M:%S}" if p.live_at else "-"
            print(f"{p.instanz:30} {'an ' if p.aktiv else 'aus'} cursor {p.cursor:6}  {p.basis_url}  "
                  f"{('abruf ' + p.abruf_url) if p.abruf_url else ''}  live {live}  "
                  f"{'nur Relay  ' if p.nur_relay else ''}{p.letzter_abgleich_at or '-'}  {p.letzter_fehler or ''}")
    elif cmd == "partner-nur":                  # Testnetz umbauen (netz.py --nur-diese): nur diese Partner (Komma-Liste)
        soll = {x.strip().lower() for x in (args[0] if args else "").split(",") if x.strip()}
        for p in db.query(FedPartner).filter(FedPartner.nur_relay.isnot(True)):
            # alles auf „neutral": gelernte/angekuendigte Herkunft weg, kein Zwilling (netz.py setzt „eigen" danach neu)
            p.vertritt_id, p.ueber_zwilling, p.eigener_betreiber = None, None, False
            if p.aktiv != (p.instanz in soll):
                print(("an " if p.instanz in soll else "aus") + ":", p.instanz)
            p.aktiv = p.instanz in soll
        db.commit()
    elif cmd == "partner-aus":
        p = db.query(FedPartner).filter_by(instanz=args[0].lower()).one()
        p.aktiv = False
        db.commit()
        print("abgeschaltet:", p.instanz)
    elif cmd == "partner-stufe":
        p = db.query(FedPartner).filter_by(instanz=args[0].lower()).one()
        p.stufe_max = int(args[1])
        db.commit()
        print(f"{p.instanz}: stufe_max {p.stufe_max}")
    elif cmd == "partner-eigen":
        p = db.query(FedPartner).filter_by(instanz=args[0].lower()).one()
        if args[1] == "an":
            # Review B14 (01.12.2026): stehen beide in der signierten Serverliste, muss der Betreiber dort gleich sein
            from app.federation import konfig, serverliste
            if not serverliste.gleicher_betreiber_moeglich(konfig.instanz(), p.instanz):
                sys.exit(f"{p.instanz}: laut Serverliste ein anderer Betreiber — eigener Betreiber/Stufe 5 nicht moeglich")
        p.eigener_betreiber = args[1] == "an"
        if p.eigener_betreiber:
            p.stufe_max = 4
        db.commit()
        print(f"{p.instanz}: eigener Betreiber {p.eigener_betreiber}, stufe_max {p.stufe_max}")
    elif cmd == "partner-interaktionen":       # Likes & Kommentare mit diesem Partner an|aus
        p = db.query(FedPartner).filter_by(instanz=args[0].lower()).one()
        p.interaktionen = args[1] == "an"
        db.commit()
        print(f"{p.instanz}: interaktionen {p.interaktionen}")
    elif cmd == "zwilling-uebernehmen":         # Stufe 5: alle Nutzer des ausgefallenen Zwillings aktiv uebernehmen
        from app.federation import zwilling
        print(json.dumps(zwilling.uebernehmen(db, args[0], analysen_abwarten_s=3600), ensure_ascii=False, indent=1))
    elif cmd == "volumen":                     # Datenvolumen je Schnittstelle + Partner seit Prozessstart (FedVolumen)
        from app.config import get_settings
        import time as _t
        d = json.load(open(get_settings().data_dir / "fed-volumen.json"))
        h = max(1e-9, (d["stand"] - d["seit"]) / 3600)
        print(f"seit {_t.strftime('%H:%M', _t.localtime(d['seit']))}, {h:.2f} h")
        for k, (n, b) in sorted(d["zaehler"].items(), key=lambda x: -x[1][1]):
            print(f"  {k:55} {n:6d} Anfragen {b / 1024:9.1f} KiB  ({b / 1024 / h:8.1f} KiB/h)")
    elif cmd == "relay-daten":                 # Relay-Stufe 2: Eintraege anderer Knoten weitergeben an|aus (relay2.py)
        from app.federation import relay2
        print("relay-daten", relay2.relay_setzen(db, args[0] == "an", 0))
    elif cmd == "relay-zahlen":                # Relay-Stufe 1: Summen anderer Knoten weitergeben an|aus (zahlen.py)
        from app.federation import zahlen
        print("relay-zahlen", zahlen.relay_setzen(db, args[0] == "an", 0))
    elif cmd == "relay":                       # globale Events weiterreichen an|aus (events.relay_setzen)
        from app.federation import events as fev
        print("relay", fev.relay_setzen(db, args[0] == "an", 0))
    elif cmd == "rest-anbieter":               # AUFTRAG-6: REST-Schnittstelle Stufe 1
        from app.federation import rest
        a = rest.anbieter_anlegen(db, args[0])
        k = rest.schluessel_anlegen(db, a, int(args[1]) if len(args) > 1 else 365)
        db.commit()
        print(json.dumps({"anbieter": a.name, "schluessel": k}))
    elif cmd == "rest-liste":
        from app.federation import rest
        for a in db.query(rest.FedRestAnbieter).order_by(rest.FedRestAnbieter.id):
            n = db.query(rest.FedRestFahrer).filter_by(anbieter_id=a.id).count()
            print(f"{a.id} {a.name} aktiv={a.aktiv} fahrer={n}")
            for k in db.query(rest.FedRestSchluessel).filter_by(anbieter_id=a.id).order_by(rest.FedRestSchluessel.id):
                print(f"   {k.praefix} angelegt={k.angelegt_at:%Y-%m-%d} ab={k.laeuft_ab and k.laeuft_ab.date()} "
                      f"zuletzt={k.zuletzt_at and k.zuletzt_at.isoformat(timespec='seconds')} "
                      f"{'WIDERRUFEN' if k.widerrufen_at else 'gueltig'}")
    elif cmd == "rest-widerrufen":
        from app.federation import rest
        print("widerrufen" if rest.schluessel_widerrufen(db, args[0]) else "nicht gefunden")
        db.commit()
    elif cmd == "vollabgleich":                # 10.12.2026: nach Updates, die Stufe 1/2 aendern (z. B. Sprint-Fenster)
        from app.federation import ausgabe
        n = ausgabe.alle_markieren(db)
        db.commit()
        print(f"{n} Fahrer vorgemerkt; der Takt arbeitet sie portioniert ab")
    elif cmd == "hotswap":                     # eigener Takt (foil-hotswap.timer, 22.12.2026)
        from app.federation import hotswap
        ergebnis = hotswap.lauf(db)
        if "-v" in args:
            print(ergebnis)
    elif cmd == "abgleich":
        # Stufe fuer Stufe in fester Reihenfolge, jeder Schritt fuer sich (app/federation/sync.py).
        from app.federation import sync
        ergebnis = sync.lauf(db)
        geholt = ergebnis.get("holen") if isinstance(ergebnis.get("holen"), dict) else {}
        if "-v" in args or any(v for k, v in ergebnis.items() if k != "holen" and v) or any(geholt.values()):
            print("; ".join(f"{k}: {v}" for k, v in ergebnis.items()))
    else:
        print(__doc__)
        return 1
    return 0


def _add(db, instanz, basis_url, schluessel, abruf_url=None):
    from app.federation import konfig
    from app.federation.modelle import FedPartner
    instanz = instanz.lower()
    if instanz == konfig.instanz():
        raise SystemExit("das ist die eigene Instanz")
    konfig.lade_oeffentlich(schluessel)   # wirft bei kaputtem Schluessel
    p = db.query(FedPartner).filter_by(instanz=instanz).first()
    if p:
        if p.schluessel != schluessel:
            raise SystemExit(f"{instanz} ist schon mit ANDEREM Schluessel eingetragen — erst klaeren, nichts geaendert")
        p.basis_url, p.abruf_url, p.aktiv = basis_url, (abruf_url or None), True
        # Lauf 11 (19.11.2026): war er bisher nur als Relay-Herkunft bekannt, ist er jetzt DIREKTER Partner — sonst holt
        # der Abgleich nie bei ihm ab (filtert nur_relay) und Stufe 2 kommt nie an.
        p.nur_relay = False
        if p.ausliefern_ab is None:          # Stichtag (stichtag.py): als Relay-Herkunft hatte er keinen -> Beitritt = heute
            from app.federation.stichtag import heute
            p.ausliefern_ab = heute()
    else:
        db.add(FedPartner(instanz=instanz, basis_url=basis_url, schluessel=schluessel, abruf_url=abruf_url))
    db.commit()
    print("eingetragen:", instanz)


if __name__ == "__main__":
    sys.exit(main())
