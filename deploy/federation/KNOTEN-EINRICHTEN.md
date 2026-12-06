# Einen Pumpfoil-Federation-Knoten einrichten

Für Betreiber eines eigenen Knotens. Stand 27.11.2026.

Ein Knoten ist ein vollständiger Pumpfoil-Server: Er nimmt Aufnahmen an, wertet sie mit derselben offenen Auswertung
aus wie alle Knoten und tauscht mit seinen Partnern signiert nur das aus, was die Fahrer freigegeben haben (Stufe 1:
Kennzahlen für die Bestenlisten). Rohdaten bleiben auf dem eigenen Knoten. Er läuft mit eigener Webseite oder
**kopflos** (ohne Webseite und Registrierung; eure Plattform spricht per REST mit ihm, nur Admins melden sich im Web an).

## Voraussetzungen

| | |
|---|---|
| System | Debian 13 (minimal), root |
| RAM | 4 GB (2 GB plus Swap reichen unter Last nicht) |
| Platte | Datenbank plus Rohdateien; FIT-Dateien mit Bewegungsdaten haben einige MB je Session |
| Netz | öffentlicher Hostname, Reverse-Proxy mit TLS (nginx, Caddy …) vor Port 8090, ausgehend HTTPS zu den Partnern |
| Web bauen | Node.js (LTS), auf dem Knoten oder auf einem anderen Rechner |

Der **Instanzname ist der Hostname** (z. B. `node.example.org`). Er muss genau zur HTTPS-Adresse passen (Port 443),
sonst nehmen Partner die Signaturen nicht an.

## 1. Code auf den Knoten

Den Stand (Paket oder Repository) so nach `/srv/pumpfoil` legen, dass `server/`, `web/`, `scripts/` und `deploy/`
direkt darunter liegen. Dann das Web bauen, auf dem Knoten oder anderswo und `web/dist/` nach `/srv/pumpfoil/web/dist/`
kopieren:

    cd /srv/pumpfoil/web && npm ci && npm run build

(`node-deploy.sh` ist der Weg für unsere eigenen Knoten: rsync von einer Entwicklungsmaschine. Wer direkt auf dem Knoten
entpackt, braucht ihn nicht.)

## 2. Einrichten

Als root, Reverse-Proxy auf **derselben** Maschine:

    bash /srv/pumpfoil/deploy/federation/node-setup.sh node.example.org

Reverse-Proxy auf einer **anderen** Maschine: deren Adresse mitgeben, und das interne Netz, aus dem Port 8090 sonst noch
erreichbar sein soll (Vorgabe ist das Netz der Schnittstelle mit der Standardroute; besser ausdrücklich setzen):

    FED_PROXY_IP=192.0.2.10 KNOTEN_NETZ=192.0.2.10/32 bash /srv/pumpfoil/deploy/federation/node-setup.sh node.example.org

In diesem Fall zusätzlich `FED_PROXY_IP=192.0.2.10` in `server/.env` eintragen; sonst glaubt der Dienst der
weitergereichten Absenderadresse (`X-Forwarded-For`) nicht.

Das Skript installiert Pakete, Postgres, Python-venv und 2 GB Swap, legt den Nutzer `foil` an und erzeugt beim ersten
Lauf alle Geheimnisse selbst: DB-Passwort, `server/.env` mit Sitzungs- und Token-Schlüssel und den Ed25519-Schlüssel
des Knotens (`/srv/pumpfoil/fed-schluessel.pem`). Es härtet SSH (nur Schlüssel, kein root-Login; vorher einen
SSH-Schlüssel hinterlegen!), setzt die Firewall (SSH offen, 8090 nur vom Proxy) und startet die Dienste:
`foil-node` (Server), `foil-fed-abgleich.timer` (Abgleich mit den Partnern, jede Minute) und die Zeitgeber (Events
einfrieren, Spot-Namen, Rekorde, Heatmap, Speicher, Health). Am Ende zeigt es `/fed/v1/info` des neuen Knotens.

Es trägt außerdem `FED_WURZEL` ein, den öffentlichen Schlüssel, mit dem die Serverliste signiert ist (Sperren, Schlüssel
der Knoten, Fassungen der gemeinsamen Auswertung). Vorgabe ist der Schlüssel des Testnetzes; für das echte Netz kommt er
mit dem Livegang. Ohne ihn verwirft der Knoten die Serverliste und sieht keine Fassungen.

Knoten im **Testnetz** tragen zusätzlich `FED_TESTNETZ=1` und `FED_WURZELN=<drei öffentliche Test-Wurzelschlüssel,
durch Komma getrennt>` ein (`FED_TESTNETZ=1 FED_WURZELN=… bash node-setup.sh …` erledigt das): dann prüft der Knoten
die Serverliste mit 2 von 3 dieser Test-Wurzeln — auch nach dem Livegang, an dem das echte Netz nur noch die Wurzeln
aus dem Code annimmt. Im echten Netz `FED_TESTNETZ` nie setzen.

Wiederholbar: vorhandene Datenbank, `.env` und Schlüssel werden nie überschrieben. Bewusst **nicht** eingerichtet:
Mail, Web-Push, Verknüpfungen mit Garmin/Polar/Suunto/COROS und **Backups** (Sache des Betreibers, s. unten).

## 3. Geodaten

Ortsnamen ohne Netz (für Spot-Namen) und die Küstenlinie (für die Sportart-Regel) liegen unter
`deploy/federation/geodaten/`; `node-setup.sh` legt sie nach `server/data/geo/`. Alle Knoten nutzen genau diese Dateien,
sie gehen in den Fingerabdruck der gemeinsamen Auswertung ein — nicht selbst neu bauen. Herkunft und Lizenz:
`deploy/federation/geodaten/LIESMICH.md` (Natural Earth gemeinfrei, GeoNames CC BY 4.0).

## 4. Admin-Konto

Ein kopfloser Knoten hat keine Registrierung. Das erste Admin-Konto auf dem Knoten anlegen (fragt das Passwort ab,
mindestens 12 Zeichen):

    cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../deploy/federation/admin-anlegen.py admin@example.org

Anmelden unter `https://<instanz>/login`. Die Federation-Verwaltung steht unter Admin › Federation.

## 5. Kopflos betreiben und REST

- Kopflos: `FED_HEADLESS=1` in `server/.env` oder unter Admin › Federation › Einrichtung (mit Neustart-Knopf), sonst
  `systemctl restart foil-node`.
- REST-Schlüssel für eure Plattform: Admin › Federation › REST, oder `fed.py rest-anbieter <name>` (aus `server/`).
  Für den Betreiber selbst geht auch ein Master-Token `FED_REST_MASTER` (lang und zufällig, mindestens 32 Zeichen).
- Schnittstelle: `server/app/federation/rest_doku.md`.

## 6. Härten und sichern

- Prüfliste und Fallen: `deploy/federation/KNOTEN-HAERTEN.md` (die Adressen dort sind Beispiele).
- Firewall: `node-setup.sh` setzt seine nftables-Regeln nur auf einem Server ohne eigene Regeln (keine fremden
  Tabellen, `/etc/nftables.conf` unverändert oder schon unsere). Sonst bleibt die Firewall unangetastet und das Skript
  sagt, was von Hand zu tun ist; `FIREWALL_ERSETZEN=1` erzwingt das Ersetzen und löscht dabei alle vorhandenen Regeln.
- **Backups** selbst einrichten: Datenbank, `/srv/pumpfoil/data`, `/srv/pumpfoil/media`, `server/.env` und vor allem
  `fed-schluessel.pem`. Der Schlüssel ist die Identität des Knotens im Netz; geht er verloren, muss jeder Partner den
  neuen Schlüssel erst wieder bestätigen.

## 7. Mit dem Testnetz verbinden

Unser Testnetz: https://node1.pumpfoil.org bis https://node5.pumpfoil.org, nur mit Testfahrern. pumpfoil.org selbst
ist noch kein Knoten.

0. Admin › Federation › Auftritt › **Manifest & Netzvereinbarung**: Betreiber, Datenschutz-Kontakt, Rechtsraum und
   Hosting-Land (Ländercode), angebotene Stufen und AVV-Bereitschaft eintragen; liegt eines der Länder außerhalb von
   EU/EWR, ist die Grundlage der Übermittlung Pflicht. Dann die Netzvereinbarung lesen und die aktuelle Fassung
   **annehmen**. Das Manifest ist danach mit eurem Knotenschlüssel signiert öffentlich unter `/fed/v1/manifest`;
   ohne vollständiges Manifest kommt ein Knoten nicht in die Serverliste.
1. Admin › Federation › Anträge › **Antrag stellen** an `https://node1.pumpfoil.org`, Stufe 1, mit Betreiber, Kontakt,
   Impressum und Datenschutz. Der Antrag ist mit dem Schlüssel eures Knotens signiert.
2. Euren öffentlichen Schlüssel auf anderem Weg (Mail, Chat) an uns schicken:
   `cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../scripts/federation/fed.py info`
3. Wir gleichen den Schlüssel ab, vermerken die Vereinbarung und nehmen an. Beide Knoten tragen sich dabei gegenseitig
   ein; der Abgleich läuft ab dann jede Minute. Weitere Testknoten auf demselben Weg.
4. Wir tragen euren Knoten mit diesem Schlüssel und dem Verweis auf euer Manifest in die **signierte Serverliste** ein
   (`serverliste.py server --manifest`, gültig nur mit Signaturen von zwei der drei Wurzelschlüssel). Ab dann gilt euer Schlüssel im ganzen Netz als festgeschrieben: ein Angreifer mit eurer
   Domain, aber ohne euren Schlüssel, kommt nicht durch. Die Liste erreicht jeden Knoten von selbst (alle 10 min je
   Sprung). Wechselt ihr den Schlüssel, meldet euch vorher — sonst lehnen die anderen Knoten euch ab.

Ohne Web geht es auch per Kommandozeile: beide Seiten führen `fed.py partner-holen https://<anderer-knoten>` aus und
prüfen den angezeigten Schlüssel. Stand ansehen: `fed.py partner` (Cursor, letzter Abgleich, Fehler).

## 8. Format prüfen

Vor einer echten Verbindung prüft ein Knoten die Ausgabe des anderen gegen das Format k1 (`docs/federation/FORMATE.md`):

    cd /srv/pumpfoil/server && sudo -u foil .venv/bin/python ../scripts/federation/konform.py partner node1.pumpfoil.org

## Gemeinsame Auswertung (Pflicht)

Alle Knoten rechnen mit derselben offenen Auswertung. Der Knoten erzwingt das Profil selbst (`app/federation/netzprofil.py`),
sobald `FED_INSTANZ` gesetzt ist — Einträge wie `DETECTOR_V3=0` in der `.env` wirken nicht. `server/app/analysis/` und die
Geodaten nicht verändern: Beides geht in den Fingerabdruck ein. Den Stand zeigen Admin › Federation › Übersicht
(„x von y eigenen Sessions mit diesem Stand", gültige Fassung, angekündigte Fassung) und `fed.py auswertung`.

**Nach der Einrichtung** einmal alle vorhandenen Sessions mit dem Stand rechnen (auf einem frischen Knoten ist nichts zu tun):

    cd /srv/pumpfoil/server && sudo -u foil nice .venv/bin/python ../scripts/federation/auswertung-nachziehen.py

## Neue Fassung der Auswertung

Neue Fassungen kündigt der Aussteller beim Ausrollen selbst an (signiertes Dokument „fassungen", seit 03.12.2026 je
Sportart). Der Knoten macht den Rest **selbst**, im Abgleich-Takt:

- Er rechnet die betroffenen eigenen Sessions im Hintergrund vor (Schattenkopie) und schaltet am Stichtag um. Nach dem
  Livegang liegen mindestens 7 Tage dazwischen, im Testnetz oft „sofort". Laufende Events schalten erst nach dem Ende um,
  außer die Fassung sagt es ausdrücklich. Auch eine Notfall-Fassung nimmt diesen Weg, nur ohne Vorlauf.
- **Je Sportart:** jede Sportart hat ihren eigenen Stand. Eine Fassung nennt, welche Sportarten sie betrifft, und nur
  deren Sessions werden neu gerechnet. Sessions vor dem `wirkt_ab` einer Fassung bleiben mit ihrem Stand gültig.
- Die Last bleibt unter den Reglern in Admin › Federation › Auswertung (CPU/RAM). Abschalten nur zum Testen:
  `FED_AUTO_NACHRECHNEN=0`.

Ablauf beim Betreiber: neues Paket einspielen (s. „Updates"), `node-setup.sh` erneut laufen lassen, danach in
Admin › Federation › **Auswertung** prüfen: Fassung gültig, je Sportart „offen" geht auf 0 (je nach Menge Minuten bis
Stunden). `auswertung-nachziehen.py` ist nur noch für den Sonderfall gedacht, alles auf einmal von Hand zu rechnen.

Eine alte Fassung gilt noch 30 Tage nach dem Stichtag der neuen; danach zählen Einträge mit altem Stand bei den Partnern
nicht mehr, außer die neue Fassung ändert ihre Sportart nicht oder gilt erst für neuere Sessions. Bei Events zählt der
Stand zum Event-Beginn. Sessions ohne GPS-Rohdaten lassen sich nicht nachrechnen und zählen danach nicht mehr in
gemeinsamen Wertungen.

## Updates

**Erst prüfen, dann einspielen** (seit 27.11.2026): Jedes freigegebene Paket steht mit SHA-256, Größe und Commit in
einer signierten Paketliste; jeder Knoten liefert sie öffentlich unter `GET /fed/v1/pakete`. Seit 02.12.2026 signiert
sie ein **Arbeitsschlüssel**, den die Wurzel in der signierten Serverliste (`GET /fed/v1/serverliste`) mit dem Zweck
„pakete" eingesetzt hat; `paket-pruefen.py` prüft beides: die Serverliste gegen die Wurzelschlüssel (Code bzw. bis zum
Livegang `FED_WURZEL` in eurer `server/.env`), die Paketliste gegen einen Arbeitsschlüssel daraus.

    python3 /srv/pumpfoil/scripts/federation/paket-pruefen.py <paket.zip> --knoten http://127.0.0.1:8090 \
            --knoten https://node1.pumpfoil.org

Nur bei `FREIGEGEBEN` weitermachen. Wer das Skript noch nicht hat (Installation vor dem 27.11.2026), prüft einmal von
Hand mit dem Python des Knotens (Wurzelschlüssel aus der eigenen `.env`, nicht aus dem Paket; geht nur bis zum Livegang,
solange die Paketliste zusätzlich die alte Wurzel-Signatur `sig` trägt):

    cd /srv/pumpfoil/server && set -a && . ./.env && set +a && .venv/bin/python - <paket.zip> <<'PY'
    import base64, hashlib, json, os, sys, urllib.request
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    p = json.load(urllib.request.urlopen("https://node1.pumpfoil.org/fed/v1/pakete"))["pakete"]
    Ed25519PublicKey.from_public_bytes(base64.b64decode(os.environ["FED_WURZEL"])).verify(base64.b64decode(p["sig"]), p["inhalt"].encode())
    sha = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()
    print("FREIGEGEBEN" if any(x["sha256"] == sha for x in json.loads(p["inhalt"])["pakete"]) else "NICHT FREIGEGEBEN", sha)
    PY

Neuen Stand über `/srv/pumpfoil` legen (`server/.env`, `data/`, `media/` und den Schlüssel enthält kein Paket), Web neu
bauen und `node-setup.sh` mit denselben Angaben erneut laufen lassen: Es zieht die Python-Pakete nach und startet die
Dienste neu. Dabei legt es auch das **offizielle Team** an, falls es fehlt (seit 27.11.2026, `TEAM_GLOBAL` in
`server/.env`, Vorgabe `pumpfoil-<erster Teil der Instanz>`, Skript `scripts/federation/offizielles-team.py`): den Ort
der globalen und federationsweiten Events. Alle Admins werden Mitglieder (der erste Leitung, die weiteren Moderation) und
sehen dort beim Anlegen eines Events den Haken „Globales Event". Ändert der neue Stand die Auswertung, rechnet der Knoten
die betroffenen Sessions selbst nach (Abschnitt „Neue Fassung der Auswertung").
