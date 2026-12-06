#!/usr/bin/env python3
"""Signierte Serverliste erzeugen, signieren, verteilen (Baustein 7, 12.11.2026). Format: app/federation/serverliste.py.

Die WURZELSCHLUESSEL liegen NIE im Repo und nie auf einem Knoten — nur offline bei den Verwahrern. Seit 02.12.2026
(Review C1) gilt 2-von-3: drei Schluesselpaare, eine Liste braucht Signaturen von mindestens zwei (app/federation/
serverliste.py WURZELN/SCHWELLE). Jeder signierende Befehl nimmt `--wurzel` mehrfach: ein Schluessel = alte
Einzelsignatur `sig` (nur Testnetz, UEBERGANG solange VOR_LIVEGANG), zwei oder drei = `sigs` (2-von-3).
Fuers Testnetz weiter: ein eigener Test-Wurzelschluessel unter ~/.pumpfoil-wurzel-test.pem.

    python3 scripts/federation/serverliste.py wurzel-drei --verzeichnis /media/usb-wurzel          # 2-von-3, EINMAL
        Erzeugt wurzel-1.pem, wurzel-2.pem, wurzel-3.pem (0600) in einem Verzeichnis AUSSERHALB des Repos (bricht sonst
        ab, ueberschreibt nie) und druckt die drei oeffentlichen Schluessel fuer WURZELN. Danach je Datei auf einen
        eigenen Datentraeger bei einem eigenen Verwahrer; die Rechner-Kopie loeschen (macht das Skript nicht).
    python3 scripts/federation/serverliste.py teilsignieren /tmp/liste.json --wurzel /media/usb2/wurzel-2.pem --aus /tmp/liste-2.json
        Fuegt einer fertigen Liste die Signatur EINES weiteren Wurzelschluessels hinzu (Verwahrer an verschiedenen Orten).
    python3 scripts/federation/serverliste.py zusammenfuehren /tmp/liste-1.json /tmp/liste-2.json --aus /tmp/liste.json
        Teilsignaturen derselben Liste (gleicher Inhalt) zu einer Datei vereinen; jede Signatur wird geprueft.
    python3 scripts/federation/serverliste.py pruefen /tmp/liste.json --wurzeln <b64>,<b64>,<b64>        # 2-von-3
    python3 scripts/federation/serverliste.py wurzel-neu [--datei ~/.pumpfoil-wurzel-test.pem]   # EIN Test-Schluessel
    python3 scripts/federation/serverliste.py bauen --netz <netz.json> --v 1 [--sperre inst:grund ...] \
            --aus /tmp/liste.json [--wurzel ~/.pumpfoil-wurzel-test.pem]                          # holt /fed/v1/info je Knoten
    python3 scripts/federation/serverliste.py pruefen /tmp/liste.json --oeffentlich <b64>
    python3 scripts/federation/serverliste.py fassung /tmp/fassungen-alt.json --name 2026-12-a --gilt-ab 2026-12-08T00:00:00Z \
            (--fingerabdruck <16 hex> | --von-knoten <url>) [--commit <sha>] [--sofort] [--ersetzt <name> ...] \
            [--arbeit ~/.pumpfoil-arbeit-test.pem] --aus /tmp/fassungen-neu.json
        Neue Fassung der gemeinsamen Auswertung ankuendigen (27.11.2026, app/federation/netzprofil.py). Seit 02.12.2026
        ein EIGENES Dokument {art: fassungen, v, auswertung: [...]}, signiert mit dem ARBEITSSCHLUESSEL (nicht mehr die
        ganze Serverliste mit der Wurzel). Eingabe: das bisherige Dokument (Datei oder Antwort von GET /fed/v1/fassungen;
        leer `{}` beim ersten Mal). Traegt die Fassung ein, v+1.
        Regeln der Vereinbarung: gilt_ab mindestens 7 Tage nach jetzt (sonst Abbruch; --sofort nur fuers Testnetz) und
        nicht in einem laufenden federationsweiten Event (vorher pruefen). Verteilen: auf EINEM Knoten
        `fed.py serverliste-einspielen <datei>`, die anderen holen es sich (hoehere v gilt). `--ersetzt <name>` nimmt eine
        angekuendigte, noch NICHT geltende Fassung heraus (30.11.2026). Bereits geltende: Abbruch.
        --gilt-ab ist Pflicht (ISO UTC oder 'jetzt'); die Knoten rechnen bis dahin in die Schattenkopie vor und schalten
        am gilt_ab um. BIS ZUM LIVEGANG nur ohne 7-Tage-Mindestvorlauf (seit 02.12.2026 keine Sofort-Sonderregel mehr).
    python3 scripts/federation/serverliste.py fassung-auto /tmp/fassungen-alt.json \
            (--von-knoten <url> | --fingerabdruck <16 hex>) --commit <sha> [--arbeit <pem>] --aus /tmp/fassungen-neu.json \
            [--warten 180]
        AUTOMATISCH (02.12.2026, nach jedem Deploy): Fingerabdruck des Knotens (nach dem Deploy,
        Code-Teile gegen diesen Arbeitsbaum geprueft) gegen die zuletzt angekuendigte Fassung; weicht er ab, neue Fassung
        JJJJ-MM-TT-a/b/… mit Commit (gilt_ab = jetzt + 7 Tage oder --gilt-ab, --wirkt-ab ueberschreibt), sonst nichts
        („Fassung unveraendert", keine Ausgabedatei). Eingabe wie `fassung`.
    python3 scripts/federation/serverliste.py server /tmp/liste-alt.json --instanz <domain> --url https://<domain> \
            --schluessel <b64> [--betreiber <text>] [--manifest https://<domain> | --manifest-datei <json>] --aus /tmp/liste-neu.json
        Angenommenen Knoten eintragen (28.11.2026 — fehlte bei der ersten Aufnahme): Schluessel wird damit netzweit
        GEPINNT. Vorher an zwei Stellen abgleichen (gespeichert beim annehmenden Knoten + /fed/v1/info der Instanz +
        zweiter Weg mit dem Betreiber, KNOTEN-EINRICHTEN Abschnitt 7). Vorhandener Eintrag wird ersetzt, v+1.
        Betreiber-Manifest (Review C1/C17, 02.12.2026): holt /fed/v1/manifest, prueft es gegen --schluessel und traegt
        `manifest` (sha256), `rechtsraum`, `hosting_land`, `eu`, `drittland` ein. Unvollstaendig (z. B. Netzvereinbarung
        nicht in der aktuellen Fassung angenommen, Drittland ohne Grundlage) oder fehlend: Abbruch — vor dem Livegang nur
        Warnung (VOR_LIVEGANG).
    python3 scripts/federation/serverliste.py paket /tmp/pakete-alt.json --zip <datei.zip> --commit <sha> \
            --url <download-url> [--arbeit ~/.pumpfoil-arbeit-test.pem] --aus /tmp/pakete-neu.json
        Knoten-Paket freigeben (27.11.2026, Jan: „die checksumme vom verifizierten node holen damit da kein scheiss drin
        stehen kann"). Seit 02.12.2026 ein EIGENES Dokument {art: pakete, v, pakete: [{datei, sha256, groesse, commit,
        datum, url}]} (die letzten 10), signiert mit dem ARBEITSSCHLUESSEL. Eingabe: die bisherige Paketliste (Datei
        oder Antwort von GET /fed/v1/pakete; leer `{}` beim ersten Mal). Jeder Knoten liefert sie oeffentlich unter
        /fed/v1/pakete; pruefen: scripts/federation/paket-pruefen.py. (Bis 06.12.2026 wurde sie zusaetzlich in die
        Serverliste eingebettet — entfallen, alle Knoten holen das eigene Dokument.)

ARBEITSSCHLUESSEL (02.12.2026 — die drei Wurzelschluessel liegen offline bei Jan; Routine signiert ein Arbeitsschluessel,
den die Wurzel in der Serverliste einsetzt; Regeln: app/federation/serverliste.py, Abschnitt ARBEITSSCHLUESSEL):

    python3 scripts/federation/serverliste.py arbeit-neu --verzeichnis <ausserhalb des Repos>       # -> arbeit.pem
    python3 scripts/federation/serverliste.py arbeit-neu --datei ~/.pumpfoil-arbeit-test.pem        # Testnetz
        Neues Schluesselpaar (0600), nie ueberschreiben, nie im Repo. Druckt den oeffentlichen Schluessel.
    python3 scripts/federation/serverliste.py arbeit-einsetzen /tmp/liste-alt.json (--arbeit-oeffentlich <b64> | --arbeit <pem>) \
            [--zweck pakete,fassungen] [--gueltig-bis 2027-12-31T00:00:00Z] [--name <text>] [--entziehen <b64> ...] \
            --wurzel <wurzel-1.pem> [--wurzel <wurzel-2.pem>] --aus /tmp/liste-neu.json
        Arbeitsschluessel in die Serverliste aufnehmen (vorhandener Eintrag desselben Schluessels wird ersetzt) und/oder
        entziehen, v+1 — WURZEL-Aenderung wie jede andere (2-von-3; Verwahrer an getrennten Orten: teilsignieren +
        zusammenfuehren). Tausch ohne Luecke: neuen einsetzen, `umsignieren`, alten entziehen.
    python3 scripts/federation/serverliste.py neu-ausstellen /tmp/liste-alt.json --wurzel <w1.pem> --wurzel <w2.pem> \
            [--test-wurzel ~/.pumpfoil-wurzel-test.pem] --aus /tmp/liste-neu.json
        Serverliste mit unveraendertem Inhalt neu ausstellen (v+1), z. B. nach einem Wechsel der Wurzeln (06.12.2026).
    python3 scripts/federation/serverliste.py umsignieren /tmp/dok-alt.json [--arbeit <pem>] --aus /tmp/dok-neu.json
        Paketliste oder Fassungen unveraendert mit einem (neuen) Arbeitsschluessel neu signieren, v+1.
    Der Arbeitsschluessel fuer paket/fassung/umsignieren: --arbeit, sonst Env FED_ARBEIT_PEM, sonst
    ~/.pumpfoil-arbeit-test.pem (Testnetz, neben ~/.pumpfoil-wurzel-test.pem).

TESTNETZ (06.12.2026): `--testnetz` (oder Env FED_TESTNETZ=1) haelt die Testnetz-Lockerungen auch nach dem Livegang
(VOR_LIVEGANG=False): Fassungen ohne 7-Tage-Vorlauf, fehlendes Manifest nur Warnung. Die Testnetz-Knoten tragen dazu
FED_TESTNETZ=1 und FED_WURZELN=<drei Test-Wurzeln> in ihrer .env (app/federation/serverliste.py, Abschnitt TESTNETZ).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "server"))
from app.federation import kanon  # noqa: E402
from app.federation.serverliste import VOR_LIVEGANG  # noqa: E402  EINE Stelle (server/app/federation/serverliste.py)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

STANDARD = os.path.expanduser("~/.pumpfoil-wurzel-test.pem")
ARBEIT_STANDARD = os.path.expanduser("~/.pumpfoil-arbeit-test.pem")      # Testnetz; sonst --arbeit / FED_ARBEIT_PEM


def _locker() -> bool:
    """Testnetz-Lockerungen (06.12.2026): vor dem Livegang ODER mit FED_TESTNETZ=1 (Env bzw. --testnetz) — Fassungen ohne
    7-Tage-Vorlauf, fehlendes/unvollstaendiges Manifest nur als Warnung. Im echten Netz nach dem Livegang streng."""
    return bool(VOR_LIVEGANG) or os.environ.get("FED_TESTNETZ", "0").strip() == "1"


def _pub(k) -> str:
    return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _schluessel(wurzel) -> list:
    """--wurzel: ein Pfad oder eine Liste von Pfaden -> private Schluessel (doppelte weg)."""
    pfade = [wurzel] if isinstance(wurzel, (str, os.PathLike)) else list(wurzel or [])
    ks, gesehen = [], set()
    for pf in pfade:
        k = serialization.load_pem_private_key(Path(pf).expanduser().read_bytes(), password=None)
        if not isinstance(k, Ed25519PrivateKey):
            sys.exit(f"{pf} ist kein Ed25519-Schluessel")
        if _pub(k) not in gesehen:
            gesehen.add(_pub(k))
            ks.append(k)
    if not ks:
        sys.exit("kein Wurzelschluessel (--wurzel)")
    return ks


def _signiert(inhalt: str, wurzel, test_wurzel: str | None = None) -> dict:
    """Ein Schluessel -> {inhalt, sig} (alte Einzelsignatur, nur Testnetz/Uebergang). Mehrere -> {inhalt, sigs: [{key, sig}]}
    (2-von-3). --test-wurzel legt zusaetzlich die alte Einzelsignatur bei (UEBERGANG, nur vor dem Livegang)."""
    ks = _schluessel(wurzel)
    if len(ks) == 1 and not test_wurzel:
        if not VOR_LIVEGANG:
            print("WARNUNG: nur EIN Wurzelschluessel — nach dem Livegang gilt eine solche Liste nirgends (2-von-3)")
        return {"inhalt": inhalt, "sig": base64.b64encode(ks[0].sign(inhalt.encode())).decode()}
    out = {"inhalt": inhalt, "sigs": [{"key": _pub(k), "sig": base64.b64encode(k.sign(inhalt.encode())).decode()} for k in ks]}
    if test_wurzel:
        if not VOR_LIVEGANG:
            sys.exit("--test-wurzel gibt es nur vor dem Livegang (VOR_LIVEGANG)")
        t = _schluessel(test_wurzel)[0]
        out["sig"] = base64.b64encode(t.sign(inhalt.encode())).decode()
    return out


def _innerhalb_repo(pfad: Path) -> bool:
    pfad = pfad.resolve()
    return pfad == REPO or REPO in pfad.parents


def wurzel_drei(verzeichnis: str | None) -> None:
    """Drei Wurzelschluessel fuer 2-von-3 erzeugen — NUR ausserhalb des Repos, nie ueberschreiben."""
    if not verzeichnis:
        sys.exit("--verzeichnis fehlt (ein Verzeichnis ausserhalb des Repos, z. B. auf einem Datentraeger)")
    d = Path(verzeichnis).expanduser()
    if _innerhalb_repo(d):
        sys.exit(f"{d} liegt im Repo — Wurzelschluessel gehoeren nie ins Repo")
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    ziele = [d / f"wurzel-{i}.pem" for i in (1, 2, 3)]
    if any(z.exists() for z in ziele):
        sys.exit(f"in {d} liegen schon wurzel-*.pem — nicht ueberschrieben")
    pubs = []
    for z in ziele:
        k = Ed25519PrivateKey.generate()
        fd = os.open(z, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        pubs.append(_pub(k))
        print(f"{z}: oeffentlich {pubs[-1]}")
    print("\nIn server/app/federation/serverliste.py eintragen:\nWURZELN: tuple[str, ...] = (")
    for x in pubs:
        print(f'    "{x}",')
    print(")")
    print("Danach jede .pem auf einen eigenen Datentraeger bei einem eigenen Verwahrer, die Kopien hier loeschen.")


def _laden(datei: str) -> dict:
    p = json.loads(Path(datei).read_text())
    if not isinstance(p, dict) or not isinstance(p.get("inhalt"), str):
        sys.exit(f"{datei}: keine signierte Liste")
    return p


def _sig_ok(inhalt: str, key: str, sig: str) -> bool:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(base64.b64decode(sig), inhalt.encode())
        return True
    except Exception:  # noqa: BLE001
        return False


def _sigs_von(p: dict) -> list[dict]:
    """Gueltige Signaturen eines Pakets (jede gegen ihren eigenen Schluessel geprueft), je Schluessel einmal."""
    aus, gesehen = [], set()
    for e in p.get("sigs") or []:
        if isinstance(e, dict) and e.get("key") not in gesehen and _sig_ok(p["inhalt"], str(e.get("key")), str(e.get("sig"))):
            gesehen.add(e["key"])
            aus.append({"key": e["key"], "sig": e["sig"]})
    return aus


def teilsignieren(datei: str, wurzel, aus: str) -> None:
    """Signatur EINES weiteren Wurzelschluessels hinzufuegen (Inhalt bleibt)."""
    ks = _schluessel(wurzel)
    p = _laden(datei)
    d = json.loads(p["inhalt"])
    if kanon.jcs(d) != p["inhalt"]:
        sys.exit(f"{datei}: Inhalt nicht kanonisch — nicht signiert")
    sigs = _sigs_von(p)
    vorhanden = {e["key"] for e in sigs}
    for k in ks:
        if _pub(k) not in vorhanden:
            sigs.append({"key": _pub(k), "sig": base64.b64encode(k.sign(p["inhalt"].encode())).decode()})
    out = {"inhalt": p["inhalt"], "sigs": sigs}
    if VOR_LIVEGANG and isinstance(p.get("sig"), str):
        out["sig"] = p["sig"]                             # UEBERGANG: alte Einzelsignatur bleibt, solange der Inhalt gleich ist
    Path(aus).write_text(json.dumps(out))
    print(f"v{d.get('v')}: {len(sigs)} Signatur(en) ({', '.join(e['key'][:10] + '…' for e in sigs)}) -> {aus}")


def zusammenfuehren(dateien: list[str], aus: str) -> None:
    """Teilsignaturen derselben Liste vereinen. Alle muessen denselben Inhalt haben; ungueltige Signaturen fallen weg."""
    if len(dateien) < 2:
        sys.exit("mindestens zwei Dateien")
    pakete = [_laden(f) for f in dateien]
    inhalt = pakete[0]["inhalt"]
    if any(x["inhalt"] != inhalt for x in pakete):
        sys.exit("die Dateien haben verschiedenen Inhalt — erst dieselbe Fassung signieren (teilsignieren)")
    sigs, gesehen, verworfen = [], set(), 0
    for x in pakete:
        for e in x.get("sigs") or []:
            if not isinstance(e, dict) or e.get("key") in gesehen:
                continue
            if _sig_ok(inhalt, str(e.get("key")), str(e.get("sig"))):
                gesehen.add(e["key"])
                sigs.append({"key": e["key"], "sig": e["sig"]})
            else:
                verworfen += 1
    out = {"inhalt": inhalt, "sigs": sigs}
    alt = next((x["sig"] for x in pakete if isinstance(x.get("sig"), str)), None)
    if alt and VOR_LIVEGANG:
        out["sig"] = alt                                  # UEBERGANG: alte Einzelsignatur mitnehmen
    Path(aus).write_text(json.dumps(out))
    print(f"{len(sigs)} Signatur(en) zusammengefuehrt{f', {verworfen} ungueltige verworfen' if verworfen else ''} -> {aus}")
    if len(sigs) < 2:
        print("WARNUNG: weniger als zwei Signaturen — die Liste gilt so nirgends (2-von-3)")


def _manifest_holen(quelle: str | None, datei: str | None, instanz: str, schluessel: str) -> dict | None:
    """Betreiber-Manifest holen und gegen den Schluessel pruefen -> Felder fuer den Server-Eintrag (oder None)."""
    import urllib.request
    from app.federation import manifest
    if datei:
        paket = json.loads(Path(datei).read_text())
    elif quelle:
        with urllib.request.urlopen(quelle.rstrip("/") + "/fed/v1/manifest", timeout=15) as r:
            paket = json.load(r)
    else:
        return None
    d = manifest.pruefen(paket, schluessel, instanz)
    if d is None:
        sys.exit("Manifest ungueltig: Signatur passt nicht zum Schluessel, Instanz falsch oder Pflichtfelder fehlen")
    fehlt = manifest.fehlt(d)
    if fehlt:
        text = f"Manifest von {instanz} unvollstaendig: {', '.join(fehlt)}"
        if not _locker():
            sys.exit(text + " — nicht gelistet")
        print("WARNUNG (vor dem Livegang bzw. im Testnetz nur Hinweis):", text)
    e = {"manifest": manifest.hash_von(paket), "rechtsraum": d["rechtsraum"], "hosting_land": d["hosting_land"],
         "eu": bool(d.get("eu_ewr"))}
    if not d.get("eu_ewr"):
        e["drittland"] = (d.get("drittland") or {}).get("grundlage") or ""
    e["_betreiber"] = (d.get("betreiber") or {}).get("name") or ""
    return e


def wurzel_neu(datei: str) -> None:
    if os.path.exists(datei):
        sys.exit(f"{datei} gibt es schon — nicht ueberschrieben")
    k = Ed25519PrivateKey.generate()
    fd = os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    print("oeffentlich (FED_WURZEL):", _pub(k))


def _info(k: dict) -> dict:
    a = ["ssh", "-n", "-o", "BatchMode=yes", "-p", str(k.get("ssh_port", 22)), k["ssh"], "curl -s -m 10 http://127.0.0.1:8090/fed/v1/info"]
    return json.loads(subprocess.run(a, capture_output=True, text=True, timeout=60).stdout)


def _manifest_ssh(k: dict) -> dict | None:
    a = ["ssh", "-n", "-o", "BatchMode=yes", "-p", str(k.get("ssh_port", 22)), k["ssh"], "curl -sf -m 10 http://127.0.0.1:8090/fed/v1/manifest"]
    try:
        out = subprocess.run(a, capture_output=True, text=True, timeout=60).stdout
        return json.loads(out) if out.strip() else None
    except (ValueError, subprocess.SubprocessError):
        return None


def bauen(netz: str, v: int, sperren: list[str], aus: str, wurzel, sperre_schluessel: list[str] = (),
          vorher: str | None = None, test_wurzel: str | None = None) -> None:
    _schluessel(wurzel)                                    # frueh pruefen
    server = []
    for kn in json.load(open(netz))["knoten"]:
        i = _info(kn)
        e = {"id": i["instanz"], "url": i["basis_url"], "key": i["schluessel"],
             "rolle": ["root"], "region": "EU", "betreiber": kn.get("betreiber", "Testnetz")}
        m = _manifest_ssh(kn) if i.get("manifest") else None
        if m is not None:                                  # Betreiber-Manifest (Review C1) referenzieren
            tmp = Path(aus).with_suffix(".manifest.tmp")
            tmp.write_text(json.dumps(m))
            try:
                f = _manifest_holen(None, str(tmp), i["instanz"], i["schluessel"])
            finally:
                tmp.unlink(missing_ok=True)
            if f:
                f.pop("_betreiber", None)
                e.update(f, region="EU" if f["eu"] else f["hosting_land"])
        elif not _locker():
            sys.exit(f"{i['instanz']}: kein Betreiber-Manifest — nicht gelistet")
        server.append(e)
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    gesperrt = [{"id": s.split(":", 1)[0], "seit": jetzt, "grund": s.split(":", 1)[1] if ":" in s else ""} for s in sperren]
    # --sperre-schluessel inst:<b64>:grund — nur dieser Schluessel gesperrt (die Domain darf mit neuem Schluessel zurueck)
    for s in sperre_schluessel:
        inst, key, *grund = s.split(":", 2)
        gesperrt.append({"id": inst, "key": key, "seit": jetzt, "grund": grund[0] if grund else ""})
    neu = {"v": v, "ausgestellt": jetzt, "kanon": kanon.MARKE, "server": server, "gesperrt": gesperrt}
    if vorher:      # Arbeitsschluessel der bisherigen Liste behalten (Fassungen/Pakete sind seit 02.12.2026 eigene Dokumente)
        alt = json.loads(json.loads(Path(vorher).read_text())["inhalt"])
        if alt.get("arbeit"):
            neu["arbeit"] = alt["arbeit"]          # Arbeitsschluessel behalten (02.12.2026)
    inhalt = kanon.jcs(neu)
    paket = _signiert(inhalt, wurzel, test_wurzel)
    Path(aus).write_text(json.dumps(paket))
    print(f"v{v}: {len(server)} Server, {len(gesperrt)} gesperrt -> {aus} ({len(paket.get('sigs') or [1])} Signatur(en))")


# VOR_LIVEGANG kommt seit 02.12.2026 aus server/app/federation/serverliste.py (Import oben): beim Livegang dort auf False
# -> 7 Tage Vorlauf gilt wieder UND nur noch 2-von-3.


def _dok_laden(datei: str, art: str) -> tuple[dict, int]:
    """Bisheriges Dokument einer Art -> (Inhalt, v). Nimmt: das Dokument {inhalt, sigs} oder die Antwort des Knotens
    ({instanz, <art>: {...}}). Leer/null/andere Art -> ({}, 0). Die Signatur prueft hier niemand — der Knoten prueft
    beim Einspielen."""
    j = json.loads(Path(datei).read_text())
    if isinstance(j, dict) and art in j and "inhalt" not in j:
        j = j[art]
    if not isinstance(j, dict) or not isinstance(j.get("inhalt"), str):
        return {}, 0
    d = json.loads(j["inhalt"])
    if d.get("art") == art:
        return d, int(d.get("v") or 0)
    return {}, 0


def _arbeit_schluessel(arbeit: str | None) -> Ed25519PrivateKey:
    pf = arbeit or os.environ.get("FED_ARBEIT_PEM") or ARBEIT_STANDARD
    if not Path(pf).expanduser().exists():
        sys.exit(f"Arbeitsschluessel {pf} fehlt (--arbeit, FED_ARBEIT_PEM; erzeugen: arbeit-neu)")
    return _schluessel(pf)[0]


def _arbeit_signiert(inhalt: str, k: Ed25519PrivateKey) -> dict:
    return {"inhalt": inhalt, "sigs": [{"key": _pub(k), "sig": base64.b64encode(k.sign(inhalt.encode())).decode()}]}


def fassung(vorher: str, name: str, gilt_ab: str, fp: str | None, von_knoten: str | None, commit: str | None,
            sofort: bool, aus: str, arbeit: str | None = None, ersetzt: list[str] | None = None, wurzel=None,
            test_wurzel: str | None = None, erklaerung: dict | None = None, wirkt_ab: str | None = None,
            stichtage: list | None = None, notfall: bool = False, auch_laufende_events: bool = False,
            rechenwege: dict | None = None, geaendert: list | None = None) -> None:
    """Seit 02.12.2026 traegt jede Fassung: `erklaerung` {de, en} fuer Betreiber (Federation-Admin › Auswertung),
    `wirkt_ab` (ab welchem Session-Start sie anders rechnet; None = alle, rueckwirkend), `stichtage` (Liste aus
    analysis/stichtage.py), `auch_laufende_events` (nur per Schalter: Sessions laufender Events schalten mit um) und ggf.
    `notfall` + `notfall_beleg` (sofort, ohne 7-Tage-Vorlauf — gilt bei den Knoten NUR mit Wurzel-Signatur)."""
    import urllib.request
    from datetime import timedelta
    k = _arbeit_schluessel(arbeit)
    alt, v_alt = _dok_laden(vorher, "fassungen")
    if von_knoten:
        with urllib.request.urlopen(von_knoten.rstrip("/") + "/fed/v1/info", timeout=15) as r:
            fp = json.load(r)["auswertung"]["fingerabdruck"]
    if not fp or len(fp) != 16:
        sys.exit("Fingerabdruck fehlt oder ist kein 16-stelliger Hex-Wert (--fingerabdruck oder --von-knoten)")
    jetzt = datetime.now(timezone.utc)
    if notfall:
        if not wurzel and not test_wurzel:
            sys.exit("--notfall braucht die Wurzel (--wurzel, 2-von-3): der Arbeitsschluessel allein hebelt den Vorlauf nicht aus")
        if gilt_ab:
            sys.exit("--notfall gilt sofort — --gilt-ab weglassen")
        gilt_ab, sofort = jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"), True
    elif not gilt_ab:
        sys.exit("--gilt-ab fehlt (ISO-Zeit UTC; 'jetzt' = sofort, vor dem Livegang ohne 7-Tage-Vorlauf)")
    elif gilt_ab == "jetzt":
        gilt_ab = jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if _locker():
        sofort = True                              # vor dem Livegang/Testnetz kein 7-Tage-Mindestvorlauf (Knoten: umschalt_ab)
    ab = datetime.fromisoformat(gilt_ab.replace("Z", "+00:00"))
    if ab.tzinfo is None:
        ab = ab.replace(tzinfo=timezone.utc)
    if ab < jetzt + timedelta(days=7) and not sofort:
        sys.exit(f"gilt_ab {gilt_ab} liegt weniger als 7 Tage in der Zukunft (Vereinbarung) — --sofort nur fuers Testnetz")
    for e in ersetzt or []:
        f = next((f for f in alt.get("auswertung") or [] if f.get("fassung") == e), None)
        if f is None:
            sys.exit(f"--ersetzt {e}: keine solche Fassung im Dokument")
        if datetime.fromisoformat(f["gilt_ab"].replace("Z", "+00:00")) <= jetzt:
            sys.exit(f"--ersetzt {e}: gilt schon seit {f['gilt_ab']} — nur angekuendigte, noch nicht geltende ersetzbar")
    fassungen = [f for f in alt.get("auswertung") or [] if f.get("fassung") != name and f.get("fassung") not in (ersetzt or [])]
    if wirkt_ab in ("alle", ""):
        wirkt_ab = None
    if wirkt_ab:
        w = datetime.fromisoformat(wirkt_ab.replace("Z", "+00:00"))
        wirkt_ab = (w if w.tzinfo else w.replace(tzinfo=timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    eintrag = {"fassung": name, "fingerabdruck": fp, "angekuendigt": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "gilt_ab": ab.strftime("%Y-%m-%dT%H:%M:%SZ"), **({"commit": commit} if commit else {}),
               "wirkt_ab": wirkt_ab, "auch_laufende_events": bool(auch_laufende_events)}
    if erklaerung:
        eintrag["erklaerung"] = {"de": str(erklaerung.get("de") or ""), "en": str(erklaerung.get("en") or "")}
    if stichtage is not None:
        eintrag["stichtage"] = [{"id": e["id"], "ab": e["ab"]} for e in stichtage]
    if rechenwege:                                 # 03.12.2026: Fingerabdruck je Rechenweg (Sportart) + welche sich aendern
        eintrag["rechenwege"] = {str(k): str(v) for k, v in sorted(rechenwege.items())}
        if geaendert is not None:
            eintrag["geaendert"] = list(geaendert)
    if notfall:
        beleg = {"art": "notfall-fassung", "kanon": kanon.MARKE, "v": 1, "fassung": name, "fingerabdruck": fp,
                 "gilt_ab": eintrag["gilt_ab"], "wirkt_ab": wirkt_ab, "auch_laufende_events": bool(auch_laufende_events)}
        eintrag["notfall"] = True
        eintrag["notfall_beleg"] = _signiert(kanon.jcs(beleg), wurzel, test_wurzel)
        print("NOTFALL-Fassung: gilt sofort, mit Wurzel-Beleg" + (", auch laufende Events" if auch_laufende_events else ""))
    fassungen.append(eintrag)
    fassungen.sort(key=lambda f: f["gilt_ab"])
    neu = {"art": "fassungen", "v": v_alt + 1, "ausgestellt": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"), "kanon": kanon.MARKE,
           "auswertung": fassungen}
    Path(aus).write_text(json.dumps(_arbeit_signiert(kanon.jcs(neu), k)))
    print(f"Fassungen v{neu['v']}: {name} = {fp} gilt ab {ab.strftime('%Y-%m-%dT%H:%M:%SZ')} ({len(fassungen)} Fassungen, "
          f"Arbeitsschluessel {_pub(k)[:10]}…) -> {aus}")


def _code_teile_lokal() -> dict:
    """Die Teile des Fingerabdrucks, die allein aus dem Code dieses Arbeitsbaums folgen (Quellen der Analyse samt
    Import-Huelle, api-Funktionen, Modelle, Datentabellen) — derselbe Hash wie netzprofil._teile_code, ohne etwas zu importieren, das die
    Auswertung laedt. Geodaten und Bausteinversionen fehlen (die kennt nur der laufende Knoten)."""
    from app.federation import netzprofil as N
    return N.code_teile_statisch()   # seit 03.12.2026 inkl. Import-Huelle (ml/, sportarten.py …) und api-Funktionen


def _stand_holen(von_knoten: str, warten: float = 180.0, pause: float = 10.0) -> dict:
    """Auswertungsstand des Knotens (/fed/v1/info -> auswertung), der den NEUEN Code faehrt: wartet, bis der Knoten
    antwortet UND seine Code-Teile zu diesem Arbeitsbaum passen (nach einem Deploy startet der Dienst evtl. noch neu).
    Passt es bis `warten` nicht: Abbruch (Exit 3) — nie eine Fassung aus einem alten Stand ankuendigen."""
    import time
    import urllib.request
    soll = _code_teile_lokal()
    ende, letzter = time.monotonic() + max(warten, 0), "keine Antwort"
    while True:
        try:
            with urllib.request.urlopen(von_knoten.rstrip("/") + "/fed/v1/info", timeout=15) as r:
                a = json.load(r)["auswertung"]
            ist = {k: (a.get("teile") or {}).get(k) for k in soll}
            if ist == soll and len(str(a.get("fingerabdruck") or "")) == 16:
                return a
            letzter = f"Code-Teile des Knotens {ist} != Arbeitsbaum {soll}"
        except Exception as ex:  # noqa: BLE001
            letzter = f"{type(ex).__name__}: {ex}"
        if time.monotonic() >= ende:
            print(f"FEHLER: Auswertungsstand von {von_knoten} passt nicht zu diesem Arbeitsbaum ({letzter}) — keine Fassung "
                  "angekuendigt. Laeuft dort der neue Code?", file=sys.stderr)
            sys.exit(3)
        time.sleep(pause)


def _naechster_name(fassungen: list, jetzt) -> str:
    """JJJJ-MM-TT-a, -b, … (je Tag fortlaufend; nach -z: -za, -zb …)."""
    tag = jetzt.strftime("%Y-%m-%d")
    namen = {str(f.get("fassung")) for f in fassungen}
    buchst = "abcdefghijklmnopqrstuvwxyz"
    for kandidat in [tag + "-" + b for b in buchst] + [tag + "-z" + b for b in buchst]:
        if kandidat not in namen:
            return kandidat
    sys.exit(f"keine freie Fassungs-Bezeichnung fuer {tag} mehr")


def fassung_auto(vorher: str, von_knoten: str | None, commit: str | None, aus: str,
                 arbeit: str | None = None, wurzel=None, test_wurzel: str | None = None, fingerabdruck: str | None = None,
                 warten: float = 180.0, gilt_ab: str | None = None, wirkt_ab_vorgabe: str | None = None) -> str | None:
    """Neue Fassung AUTOMATISCH ankuendigen, wenn sich der Auswertungsstand geaendert hat (02.12.2026; Jan: „aber warum
    merken die nodes das nicht selber? kann ja nicht sein das wir das manuell anstossen muessen"). Laeuft in
    vom Freigabe-Skript des Netzes nach jedem Testnetz-Deploy.

    Vergleicht den Fingerabdruck des Knotens (`--von-knoten`, nach dem Deploy; Code-Teile gegen diesen Arbeitsbaum
    geprueft) mit der zuletzt angekuendigten Fassung (hoechstes gilt_ab im Dokument). Gleich -> nichts (Rueckgabe None, keine Ausgabedatei). Sonst neue Fassung JJJJ-MM-TT-a/b/… mit
    Commit, signiert vom Arbeitsschluessel, -> `aus` (Rueckgabe: Name):
      * gilt_ab = jetzt + 7 Tage (Vereinbarung; aufgerundet auf die volle Stunde) oder `gilt_ab` (ISO/'jetzt'; vor dem
        Livegang auch kuerzer). Die Knoten rechnen bis dahin in die Schattenkopie vor, schalten am gilt_ab um
        (app/federation/nachrechnen.py) und nie in laufenden Events. Seit 02.12.2026 auch vor dem Livegang so;
      * `wirkt_ab` ueberschreibt den aus analysis/stichtage.py abgeleiteten Wert ('alle' = rueckwirkend).
    Ein laufendes federationsweites Event prueft das Werkzeug nicht: Wertungen nehmen bei Events ohnehin den Stand zum
    Event-Beginn, und das Nachrechnen pausiert waehrend Events auf jedem Knoten."""
    from datetime import timedelta
    rechenwege = None
    if fingerabdruck:
        fp = fingerabdruck
    elif von_knoten:
        st_k = _stand_holen(von_knoten, warten)
        fp, rechenwege = st_k["fingerabdruck"], st_k.get("rechenwege")
    else:
        sys.exit("--von-knoten oder --fingerabdruck fehlt")
    alt, _ = _dok_laden(vorher, "fassungen")
    fs = sorted(alt.get("auswertung") or [], key=lambda f: (str(f.get("gilt_ab")), str(f.get("angekuendigt"))))
    if fs and fs[-1].get("fingerabdruck") == fp:
        print(f"Fassung unveraendert: {fs[-1].get('fassung')} = {fp} — nichts angekuendigt")
        return None
    jetzt = datetime.now(timezone.utc)
    name = _naechster_name(fs, jetzt)
    st = _stichtage_lokal()
    vorige = fs[-1] if fs else None
    if vorige is not None and isinstance(vorige.get("stichtage"), list):
        neu_e = [e for e in st if {str(x.get("id")): str(x.get("ab")) for x in vorige["stichtage"]}.get(e["id"]) != e["ab"]]
    else:
        neu_e = []                                 # vorige Fassung ohne Liste: nicht beurteilbar -> rueckwirkend
    if neu_e:
        wirkt_ab = min(e["ab"] for e in neu_e)
        erklaerung = {"de": " ".join(e["text"] for e in neu_e), "en": " ".join(e["text_en"] for e in neu_e)}
        print(f"wirkt ab {wirkt_ab} (neue Stichtage: {', '.join(e['id'] for e in neu_e)}) — aeltere Sessions bleiben gueltig")
    else:
        wirkt_ab = None
        erklaerung = {"de": f"Aenderung an der Auswertung (Commit {commit or '?'}), gilt rueckwirkend fuer alle Sessions.",
                      "en": f"Change to the analysis (commit {commit or '?'}), applies retroactively to all sessions."}
        if not wirkt_ab_vorgabe:
            print("WARNUNG: kein neuer Eintrag in analysis/stichtage.py — die Fassung wirkt RUECKWIRKEND auf alle Sessions "
                  "der geaenderten Sportarten (Knoten rechnen sie vor und schalten am Stichtag um)")
    if wirkt_ab_vorgabe:
        wirkt_ab = None if wirkt_ab_vorgabe == "alle" else wirkt_ab_vorgabe
        if wirkt_ab:
            erklaerung = {"de": f"Aenderung an der Auswertung (Commit {commit or '?'}), gilt fuer Sessions ab {wirkt_ab}.",
                          "en": f"Change to the analysis (commit {commit or '?'}), applies to sessions from {wirkt_ab}."}
        print(f"wirkt ab {wirkt_ab or 'allen Sessions (rueckwirkend)'} (vorgegeben)")
    # Je Rechenweg (Sportart, 03.12.2026): welche Sportarten aendern sich, und was steht in den Changelogs der neuen
    # Bausteine bzw. in den Gruenden rueckwirkender Freigaben (analysis/FREIGEGEBEN*.json) seit der vorigen Fassung.
    geaendert = None
    if isinstance(rechenwege, dict):
        alt_rw = (vorige or {}).get("rechenwege") if vorige else None
        geaendert = (sorted(rechenwege) if not isinstance(alt_rw, dict)
                     else sorted(k for k, v in rechenwege.items() if alt_rw.get(k) != v))
        zusatz = _aenderungen_seit((vorige or {}).get("angekuendigt"), geaendert, len(rechenwege))
        erklaerung = {sp: _saetze([zusatz[sp], erklaerung[sp]]) for sp in ("de", "en")}
        print(f"betroffene Sportarten: {', '.join(geaendert) if len(geaendert) < len(rechenwege) else 'alle'}")
    if not gilt_ab:
        gilt_ab = (jetzt + timedelta(days=7, hours=1)).replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"neue Fassung {name} angekuendigt: {fp} (vorher {fs[-1].get('fassung') + ' = ' + fs[-1].get('fingerabdruck') if fs else 'keine'}), "
          f"gilt ab {gilt_ab}")
    fassung(vorher, name, gilt_ab, fp, None, commit, False, aus, arbeit, None, wurzel, test_wurzel, erklaerung=erklaerung, wirkt_ab=wirkt_ab, stichtage=st, rechenwege=rechenwege, geaendert=geaendert)
    return name


def _sportnamen() -> dict[str, dict]:
    d = json.loads((REPO / "server" / "app" / "data" / "sportarten.json").read_text(encoding="utf-8"))
    return {e["id"]: e.get("namen") or {} for e in d.get("sportarten") or d.get("eintraege") or []}


def _aenderungen_seit(seit: str | None, geaendert: list[str], alle: int) -> dict:
    """Erklaerungstext je Sprache: betroffene Sportarten + Changelogs (AENDERUNGEN) neu freigegebener Bausteine + Gruende
    rueckwirkender Freigaben, jeweils seit `seit` (Ankuendigung der vorigen Fassung)."""
    import importlib.util
    ana = REPO / "server" / "app" / "analysis"
    namen = _sportnamen()
    if not geaendert:
        teil = {"de": "Keine Sportart rechnet anders.", "en": "No sport calculates differently."}
    elif len(geaendert) >= alle:
        teil = {"de": "Betrifft alle Sportarten.", "en": "Affects all sports."}
    else:
        teil = {sp: ("Betrifft: " if sp == "de" else "Affects: ")
                + ", ".join((namen.get(r) or {}).get(sp) or r for r in geaendert) + "." for sp in ("de", "en")}
    datei = ana / "FREIGEGEBEN.lokal.json"
    datei = datei if datei.exists() else ana / "FREIGEGEBEN.json"
    try:
        proto = json.loads(datei.read_text()).get("protokoll") or []
    except (OSError, ValueError):
        proto = []
    texte = {"de": [], "en": []}
    for e in proto:
        if seit and str(e.get("am") or "") <= str(seit):
            continue
        for pfad in e.get("neu") or []:
            if pfad.startswith("analysis/bausteine/") and pfad.endswith(".py"):
                spec = importlib.util.spec_from_file_location("_bs_text", REPO / "server" / "app" / pfad)
                m = importlib.util.module_from_spec(spec)
                try:
                    spec.loader.exec_module(m)
                except Exception:  # noqa: BLE001
                    continue
                for sp in ("de", "en"):
                    t = (getattr(m, "AENDERUNGEN", {}) or {}).get(sp)
                    if t:
                        texte[sp].append(f"{Path(pfad).stem}: {t}")
        if e.get("intern"):
            continue                       # abweichender Klon-Stand, keine Aenderung fuer Betreiber
        if e.get("rueckwirkend_alle") and e.get("grund"):
            texte["de"].append(str(e["grund"]))
            texte["en"].append(str(e.get("grund_en") or e["grund"]))
    return {sp: _saetze([teil[sp]] + texte[sp]) for sp in ("de", "en")}


def _saetze(teile: list[str]) -> str:
    """Saetze sauber aneinander: jeder endet mit einem Satzzeichen."""
    out = []
    for t in teile:
        t = str(t or "").strip()
        if t:
            out.append(t if t[-1] in ".!?" else t + ".")
    return " ".join(out)


def _stichtage_lokal() -> list[dict]:
    """analysis/stichtage.py dieses Arbeitsbaums — per Pfad geladen (das Paket app.analysis braucht eine Datenbank)."""
    import importlib.util
    pf = REPO / "server" / "app" / "analysis" / "stichtage.py"
    if not pf.exists():
        return []
    spec = importlib.util.spec_from_file_location("_stichtage_werkzeug", pf)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.liste()


def server_eintragen(vorher: str, instanz: str, url: str, schluessel: str, betreiber: str | None, aus: str, wurzel,
                     manifest_von: str | None = None, manifest_datei: str | None = None, test_wurzel: str | None = None) -> None:
    _schluessel(wurzel)
    alt = json.loads(json.loads(Path(vorher).read_text())["inhalt"])
    instanz = instanz.strip().lower()
    base64.b64decode(schluessel, validate=True)          # nur pruefen, dass es Base64 ist
    m = _manifest_holen(manifest_von, manifest_datei, instanz, schluessel)
    if m is None:
        if not _locker():
            sys.exit("Betreiber-Manifest fehlt (--manifest https://<domain> oder --manifest-datei) — nicht gelistet")
        print("WARNUNG (vor dem Livegang bzw. im Testnetz nur Hinweis): ohne Betreiber-Manifest eingetragen")
    eintrag = {"id": instanz, "url": url.rstrip("/"), "key": schluessel, "rolle": ["knoten"], "region": "EU",
               "betreiber": betreiber if betreiber is not None else ((m or {}).get("_betreiber") or "Testnetz-Partner")}
    if m:
        m.pop("_betreiber", None)
        eintrag.update(m, region="EU" if m["eu"] else m["hosting_land"])
    server = [x for x in alt.get("server") or [] if x.get("id") != instanz]
    server.append(eintrag)
    server.sort(key=lambda x: x["id"])
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    neu = {**alt, "v": int(alt["v"]) + 1, "ausgestellt": jetzt, "server": server}
    inhalt = kanon.jcs(neu)
    Path(aus).write_text(json.dumps(_signiert(inhalt, wurzel, test_wurzel)))
    print(f"v{neu['v']}: {instanz} eingetragen (Schluessel {schluessel[:12]}…), {len(server)} Server -> {aus}")


def paket_freigeben(vorher: str, zip_pfad: str, commit: str, url: str, aus: str, arbeit: str | None = None) -> None:
    import hashlib
    k = _arbeit_schluessel(arbeit)
    alt, v_alt = _dok_laden(vorher, "pakete")
    roh = Path(zip_pfad).read_bytes()
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    eintrag = {"datei": Path(zip_pfad).name, "sha256": hashlib.sha256(roh).hexdigest(), "groesse": len(roh),
               "commit": commit, "datum": jetzt, "url": url}
    pakete = [x for x in alt.get("pakete") or [] if x.get("sha256") != eintrag["sha256"]][-9:] + [eintrag]
    inhalt = kanon.jcs({"art": "pakete", "v": v_alt + 1, "ausgestellt": jetzt, "kanon": kanon.MARKE, "pakete": pakete})
    Path(aus).write_text(json.dumps(_arbeit_signiert(inhalt, k)))
    print(f"Paketliste v{v_alt + 1}: Paket {eintrag['datei']} sha256 {eintrag['sha256'][:16]}… freigegeben "
          f"({len(pakete)} Pakete, Arbeitsschluessel {_pub(k)[:10]}…) -> {aus}")


def umsignieren(datei: str, aus: str, arbeit: str | None = None) -> None:
    """Paketliste/Fassungen unveraendert mit dem (neuen) Arbeitsschluessel signieren, v+1 (nach einem Tausch)."""
    k = _arbeit_schluessel(arbeit)
    j = json.loads(Path(datei).read_text())
    for art in ("pakete", "fassungen"):
        if isinstance(j, dict) and isinstance(j.get(art), dict) and "inhalt" not in j:
            j = j[art]
    d = json.loads(j["inhalt"]) if isinstance(j, dict) and isinstance(j.get("inhalt"), str) else {}
    if d.get("art") not in ("pakete", "fassungen"):
        sys.exit(f"{datei}: weder Paketliste noch Fassungen")
    d.update(v=int(d["v"]) + 1, ausgestellt=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    Path(aus).write_text(json.dumps(_arbeit_signiert(kanon.jcs(d), k)))
    print(f"{d['art']} v{d['v']} mit Arbeitsschluessel {_pub(k)[:10]}… neu signiert -> {aus}")


def _neues_paar(ziel: Path) -> str:
    if _innerhalb_repo(ziel):
        sys.exit(f"{ziel} liegt im Repo — Schluessel gehoeren nie ins Repo")
    if ziel.exists():
        sys.exit(f"{ziel} gibt es schon — nicht ueberschrieben")
    k = Ed25519PrivateKey.generate()
    fd = os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return _pub(k)


def arbeit_neu(verzeichnis: str | None = None, datei: str | None = None) -> str:
    """Neuen Arbeitsschluessel erzeugen (0600, nie ueberschreiben, nie im Repo) -> oeffentlicher Schluessel."""
    if datei:
        ziel = Path(datei).expanduser()
    elif verzeichnis:
        d = Path(verzeichnis).expanduser()
        if _innerhalb_repo(d):
            sys.exit(f"{d} liegt im Repo — Schluessel gehoeren nie ins Repo")
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        ziel = d / "arbeit.pem"
    else:
        sys.exit("--verzeichnis (ausserhalb des Repos) oder --datei fehlt")
    pub = _neues_paar(ziel)
    print(f"{ziel}: oeffentlich {pub}")
    print("Einsetzen (Wurzel, 2-von-3): serverliste.py arbeit-einsetzen <liste> --arbeit-oeffentlich " + pub
          + " --zweck pakete,fassungen --wurzel ... --aus <neu>")
    return pub


ZWECKE = ("pakete", "fassungen")


def arbeit_einsetzen(vorher: str, aus: str, wurzel, oeffentlich: str | None = None, arbeit: str | None = None,
                     zweck: str | None = "pakete,fassungen", gueltig_bis: str | None = None, name: str | None = None,
                     entziehen: list[str] | None = None, test_wurzel: str | None = None) -> None:
    """Arbeitsschluessel in die Serverliste setzen/ersetzen und/oder entziehen — signiert von der WURZEL, v+1."""
    _schluessel(wurzel)
    alt = json.loads(json.loads(Path(vorher).read_text())["inhalt"])
    if arbeit and not oeffentlich:
        oeffentlich = _pub(_schluessel(arbeit)[0])
    eintraege = [e for e in alt.get("arbeit") or [] if isinstance(e, dict)]
    weg = set(entziehen or [])
    if oeffentlich:
        try:
            if len(base64.b64decode(oeffentlich, validate=True)) != 32:
                raise ValueError
        except Exception:  # noqa: BLE001
            sys.exit("--arbeit-oeffentlich ist kein Ed25519-Schluessel (32 Byte, Base64)")
        if oeffentlich in weg:
            sys.exit("derselbe Schluessel kann nicht zugleich eingesetzt und entzogen werden")
        zw = [z.strip() for z in (zweck or "").split(",") if z.strip()]
        if not zw or any(z not in ZWECKE for z in zw):
            sys.exit(f"--zweck: eine Auswahl aus {', '.join(ZWECKE)}")
        e = {"key": oeffentlich, "zweck": zw}
        if gueltig_bis:
            t = datetime.fromisoformat(gueltig_bis.replace("Z", "+00:00"))
            e["gueltig_bis"] = (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if name:
            e["name"] = name
        eintraege = [x for x in eintraege if x.get("key") != oeffentlich] + [e]
    fehlt = weg - {x.get("key") for x in eintraege}
    if fehlt:
        sys.exit(f"--entziehen: nicht in der Liste: {', '.join(k[:12] + '…' for k in fehlt)}")
    eintraege = [x for x in eintraege if x.get("key") not in weg]
    if not oeffentlich and not weg:
        sys.exit("nichts zu tun (--arbeit-oeffentlich/--arbeit oder --entziehen)")
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    neu = {**alt, "v": int(alt["v"]) + 1, "ausgestellt": jetzt, "arbeit": eintraege}
    if not eintraege:
        neu.pop("arbeit")
    paket = _signiert(kanon.jcs(neu), wurzel, test_wurzel)
    Path(aus).write_text(json.dumps(paket))
    print(f"v{neu['v']}: {len(eintraege)} Arbeitsschluessel ({', '.join(x['key'][:10] + '…:' + '/'.join(x['zweck']) for x in eintraege) or '-'})"
          f"{f', {len(weg)} entzogen' if weg else ''} -> {aus} ({len(paket.get('sigs') or [1])} Wurzel-Signatur(en))")


def neu_ausstellen(vorher: str, aus: str, wurzel, test_wurzel: str | None = None) -> None:
    """Serverliste mit UNVERAENDERTEM Inhalt (Server, Sperren, Arbeitsschluessel, Manifeste) neu ausstellen: v+1, neues
    `ausgestellt`, signiert von den angegebenen Wurzeln (06.12.2026 — z. B. Umstieg des Testnetzes auf drei Test-Wurzeln
    2-von-3, beim Livegang die erste Liste mit den echten Wurzeln). --test-wurzel legt (nur vor dem Livegang) zusaetzlich
    die alte Einzelsignatur bei, damit Knoten ohne die neuen Wurzeln die Liste weiter annehmen."""
    _schluessel(wurzel)
    alt = json.loads(_laden(vorher)["inhalt"])
    jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    neu = {**alt, "v": int(alt["v"]) + 1, "ausgestellt": jetzt}
    paket = _signiert(kanon.jcs(neu), wurzel, test_wurzel)
    Path(aus).write_text(json.dumps(paket))
    print(f"v{neu['v']}: {len(neu.get('server') or [])} Server, {len(neu.get('gesperrt') or [])} gesperrt, "
          f"{len(neu.get('arbeit') or [])} Arbeitsschluessel -> {aus} ({len(paket.get('sigs') or [])} Wurzel-Signatur(en)"
          f"{' + Einzelsignatur' if paket.get('sig') else ''})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["wurzel-neu", "wurzel-drei", "bauen", "pruefen", "fassung", "fassung-auto", "paket", "server",
                                    "teilsignieren", "zusammenfuehren", "arbeit-neu", "arbeit-einsetzen", "umsignieren",
                                    "neu-ausstellen"])
    ap.add_argument("datei", nargs="*")
    ap.add_argument("--netz")
    ap.add_argument("--v", type=int)
    ap.add_argument("--sperre", action="append", default=[])
    ap.add_argument("--sperre-schluessel", action="append", default=[])
    ap.add_argument("--aus")
    ap.add_argument("--wurzel", action="append", default=[], help="privater Wurzelschluessel (PEM), mehrfach fuer 2-von-3")
    ap.add_argument("--test-wurzel", help="UEBERGANG: zusaetzlich alte Einzelsignatur mit diesem Test-Schluessel")
    ap.add_argument("--testnetz", action="store_true", help="Testnetz-Lockerungen auch nach dem Livegang (= FED_TESTNETZ=1)")
    ap.add_argument("--verzeichnis", help="wurzel-drei/arbeit-neu: Zielverzeichnis ausserhalb des Repos")
    ap.add_argument("--datei", dest="zieldatei", help="arbeit-neu: Zieldatei (z. B. ~/.pumpfoil-arbeit-test.pem)")
    ap.add_argument("--wurzeln", help="pruefen: drei oeffentliche Wurzelschluessel, durch Komma getrennt (2-von-3)")
    ap.add_argument("--liste", help="pruefen eines Dokuments (Paketliste/Fassungen): die Serverliste mit den Arbeitsschluesseln")
    ap.add_argument("--manifest", help="server: Basis-URL des Knotens, dessen /fed/v1/manifest eingetragen wird")
    ap.add_argument("--manifest-datei", help="server: Manifest {inhalt, sig} als Datei")
    ap.add_argument("--oeffentlich")
    ap.add_argument("--vorher", help="bauen: bisherige Liste, deren Arbeitsschluessel uebernommen werden")
    ap.add_argument("--name")
    ap.add_argument("--gilt-ab")
    ap.add_argument("--fingerabdruck")
    ap.add_argument("--von-knoten")
    ap.add_argument("--commit")
    ap.add_argument("--sofort", action="store_true")
    ap.add_argument("--ersetzt", action="append", default=[])
    ap.add_argument("--zip")
    ap.add_argument("--instanz")
    ap.add_argument("--schluessel")
    ap.add_argument("--betreiber")
    ap.add_argument("--url")
    ap.add_argument("--arbeit", help="privater Arbeitsschluessel (PEM) fuer paket/fassung/umsignieren; arbeit-einsetzen: "
                                     "dessen oeffentlicher Teil wird eingesetzt")
    ap.add_argument("--arbeit-oeffentlich", help="arbeit-einsetzen: oeffentlicher Arbeitsschluessel (b64)")
    ap.add_argument("--zweck", default="pakete,fassungen", help="arbeit-einsetzen: pakete,fassungen")
    ap.add_argument("--gueltig-bis", help="arbeit-einsetzen: optionales Ablaufdatum (ISO, UTC)")
    ap.add_argument("--entziehen", action="append", default=[], help="arbeit-einsetzen: diesen Arbeitsschluessel (b64) entziehen")
    ap.add_argument("--warten", type=float, default=180.0, help="fassung-auto: so lange auf den neuen Stand des Knotens warten (s)")
    ap.add_argument("--erklaerung-de", help="fassung: Erklaerung fuer Betreiber (Pflicht, mit --erklaerung-en)")
    ap.add_argument("--erklaerung-en")
    ap.add_argument("--erklaerung-datei", help="fassung: JSON {de, en} statt der beiden Texte")
    ap.add_argument("--wirkt-ab", help="fassung: ab welchem Session-Start anders gerechnet wird (ISO, UTC) oder 'alle'")
    ap.add_argument("--notfall", action="store_true", help="fassung: sofort, ohne 7-Tage-Vorlauf — NUR mit --wurzel")
    ap.add_argument("--auch-laufende-events", action="store_true",
                    help="fassung: Sessions laufender Events schalten mit um (Event-Ergebnisse neu) — nie automatisch")
    a = ap.parse_args()
    if a.testnetz:
        os.environ["FED_TESTNETZ"] = "1"
    datei = a.datei[0] if a.datei else None
    wurzel = a.wurzel or [STANDARD]
    if a.cmd == "wurzel-neu":
        wurzel_neu(datei or (a.wurzel[0] if a.wurzel else STANDARD))
    elif a.cmd == "wurzel-drei":
        wurzel_drei(a.verzeichnis or datei)
    elif a.cmd == "arbeit-neu":
        arbeit_neu(a.verzeichnis, a.zieldatei or datei)
    elif a.cmd == "arbeit-einsetzen":
        arbeit_einsetzen(datei, a.aus, wurzel, a.arbeit_oeffentlich, a.arbeit, a.zweck, a.gueltig_bis, a.name, a.entziehen,
                         a.test_wurzel)
    elif a.cmd == "umsignieren":
        umsignieren(datei, a.aus, a.arbeit)
    elif a.cmd == "neu-ausstellen":
        neu_ausstellen(datei, a.aus, wurzel, a.test_wurzel)
    elif a.cmd == "teilsignieren":
        if not a.wurzel:
            sys.exit("--wurzel fehlt (der Schluessel, der hinzukommt)")
        teilsignieren(datei, a.wurzel, a.aus)
    elif a.cmd == "zusammenfuehren":
        zusammenfuehren(a.datei, a.aus)
    elif a.cmd == "fassung":
        erkl = (json.loads(Path(a.erklaerung_datei).read_text()) if a.erklaerung_datei
                else {"de": a.erklaerung_de, "en": a.erklaerung_en} if (a.erklaerung_de and a.erklaerung_en) else None)
        if not erkl or not erkl.get("de") or not erkl.get("en"):
            sys.exit("fassung: Erklaerung fuer Betreiber fehlt (--erklaerung-de + --erklaerung-en oder --erklaerung-datei)")
        if not a.wirkt_ab:
            sys.exit("fassung: --wirkt-ab fehlt (ISO-Zeit oder 'alle' fuer rueckwirkend)")
        fassung(datei, a.name, a.gilt_ab, a.fingerabdruck, a.von_knoten, a.commit, a.sofort, a.aus, a.arbeit, a.ersetzt,
                wurzel, a.test_wurzel, erklaerung=erkl, wirkt_ab=a.wirkt_ab,
                stichtage=_stichtage_lokal(), notfall=a.notfall, auch_laufende_events=a.auch_laufende_events)
    elif a.cmd == "fassung-auto":
        if len(a.datei) > 1:
            sys.exit("fassung-auto: nur noch EINE Eingabe (das bisherige Fassungen-Dokument) — die Serverliste als zweite "
                     "Datei (eingebettete Fassungen) gibt es seit 06.12.2026 nicht mehr")
        fassung_auto(datei, a.von_knoten, a.commit, a.aus, a.arbeit, wurzel, a.test_wurzel, a.fingerabdruck, a.warten,
                     gilt_ab=a.gilt_ab, wirkt_ab_vorgabe=a.wirkt_ab)
    elif a.cmd == "server":
        server_eintragen(datei, a.instanz, a.url, a.schluessel, a.betreiber, a.aus, wurzel, a.manifest, a.manifest_datei,
                         a.test_wurzel)
    elif a.cmd == "paket":
        if len(a.datei) != 1:
            sys.exit("paket: genau EINE Eingabe (die bisherige Paketliste, z. B. Antwort von /fed/v1/pakete)")
        paket_freigeben(datei, a.zip, a.commit, a.url, a.aus, a.arbeit)
    elif a.cmd == "bauen":
        bauen(a.netz, a.v, a.sperre, a.aus, wurzel, a.sperre_schluessel, a.vorher, a.test_wurzel)
    else:
        from app.federation import serverliste
        liste = [k.strip() for k in (a.wurzeln or "").split(",") if k.strip()] or None
        p = json.load(open(datei))
        art = None
        try:
            art = json.loads(p["inhalt"]).get("art")
        except Exception:  # noqa: BLE001
            pass
        if art in serverliste.ARTEN:              # eigenes Dokument: gegen die Arbeitsschluessel einer gueltigen Liste
            if not a.liste:
                sys.exit("Dokument des Arbeitsschluessels: --liste <serverliste.json> angeben (daraus die Arbeitsschluessel)")
            sl = serverliste.pruefen(json.load(open(a.liste)), a.oeffentlich, liste)
            if sl is None:
                sys.exit("--liste: Serverliste ungueltig (Wurzel)")
            d = serverliste.dok_pruefen(p, art, sl, liste)
        else:
            d = serverliste.pruefen(p, a.oeffentlich, liste)
            if liste and d is not None:
                n = len(serverliste.gueltige_signierer(p["inhalt"], p.get("sigs"), liste))
                print(f"GUELTIG: {n} von {len(set(liste))} Wurzelschluesseln (noetig {serverliste.SCHWELLE})", file=sys.stderr)
        print(json.dumps(d, indent=1, ensure_ascii=False))
