#!/bin/bash
# Pumpfoil-Knoten auf einem frischen Debian 13 (minimal) einrichten (Federation).
#
# Laeuft als root AUF dem Knoten. Der Code kommt vorher per node-deploy.sh (rsync vom Arbeitsrechner) nach /srv/pumpfoil.
# Wiederholbar: was schon da ist, bleibt (DB, .env, Schluessel werden nie ueberschrieben).
#
#   bash /srv/pumpfoil/deploy/federation/node-setup.sh node1.pumpfoil.org     (als root; Template + Erststart)
#
# Leeres VM-Template fuer neue Knoten (Jan 11.11.2026):
#   bash node-setup.sh --template          Pakete, Swap, Nutzer foil, Postgres (ohne Rolle/DB), venv — KEINE Geheimnisse;
#                                          richtet foil-erststart.service ein. Danach VM herunterfahren und klonen
#                                          (vorher: virt-sysprep --operations machine-id,ssh-hostkeys,logfiles,bash-history).
#   Im Klon: echo node3.pumpfoil.org > /etc/pumpfoil-instanz  (oder per cloud-init) -> beim naechsten Start erzeugt
#   foil-erststart DB-Passwort, .env, JWT/Token-Schluessel, Federation-Schluessel und startet die Dienste. Jeder Klon
#   bekommt so eigene Geheimnisse (ein gemeinsamer Schluessel wuerde Anmeldungen uebertragbar machen).
#   bash node-setup.sh --erststart [instanz]  (das macht der Dienst; Instanz sonst aus /etc/pumpfoil-instanz)
#
# Danach: Partner eintragen (fed.py partner-holen https://<anderer-knoten>), Web unter http://<ip>:8090 bzw. hinter
# dem Proxy unter https://<instanz>.
#
# Bewusst NICHT eingerichtet (Probelauf, getrennt vom Live-System): Mail (SMTP), Web-Push, Plattform-Verknuepfungen
# (Garmin/Polar/Suunto/COROS: deren Refresh-Tokens rotieren, eine Kopie wuerde die Live-Verknuepfungen brechen),
# Bot-Account, Backups, Social-Poll. Die Uhren-Apps kennen die Knoten nicht.
set -euo pipefail
MODUS=alles
case "${1:-}" in
  --template) MODUS=template; INSTANZ="" ;;
  --erststart) MODUS=erststart; INSTANZ="${2:-$(cat /etc/pumpfoil-instanz 2>/dev/null || true)}"
               [ -n "$INSTANZ" ] || { echo "keine Instanz (/etc/pumpfoil-instanz fehlt)"; exit 1; } ;;
  *) INSTANZ="${1:?Aufruf: node-setup.sh <instanz> | --template | --erststart [instanz]}" ;;
esac
BASIS=/srv/pumpfoil
ENVF=$BASIS/server/.env
# Oeffentlicher Wurzelschluessel der signierten Serverliste (Sperren, Schluessel-Pinning, Fassungen der gemeinsamen
# Auswertung). Vorgabe = TESTNETZ (27.11.2026); fuer das echte Netz beim Livegang durch den echten Schluessel ersetzen.
# Ueberschreiben: FED_WURZEL=<b64> bash node-setup.sh ...
WURZEL_TESTNETZ="e5MIfVRjTRTiuqN0XKBVwU4i1EQ78L+zpwyXuWcpaEU="

[ "$(id -u)" = 0 ] || { echo "bitte als root"; exit 1; }
[ -d $BASIS/server/app ] || { echo "$BASIS/server fehlt — erst node-deploy.sh vom Arbeitsrechner"; exit 1; }

if [ "$MODUS" != erststart ]; then
echo "== Pakete"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq postgresql python3-venv python3-dev build-essential libcairo2 rsync curl ca-certificates >/dev/null

echo "== Swap (2 GB, die VMs haben nur 2 GB RAM)"
if ! swapon --show | grep -q .; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Nutzer foil"
id foil >/dev/null 2>&1 || useradd --system --home $BASIS --shell /usr/sbin/nologin foil
mkdir -p $BASIS/data $BASIS/media
chown -R foil:foil $BASIS/data $BASIS/media
# Geodaten-Ordner (server/data/geo, nicht im Git): auch wer das Paket direkt auf dem Knoten entpackt, hat ihn so (27.11.2026)
install -d -o foil -g foil $BASIS/server/data $BASIS/server/data/geo
# Geodaten aus dem Paket (deploy/federation/geodaten, 27.11.2026): ueberall dieselben Dateien, sie gehen in den Fingerabdruck
# der gemeinsamen Auswertung ein. Nur kopieren, wenn sie fehlen oder anders sind (neu schreiben und tauschen).
for f in kueste_xyz.npy orte.npz; do
  q=$BASIS/deploy/federation/geodaten/$f; z=$BASIS/server/data/geo/$f
  if [ -f "$q" ] && ! cmp -s "$q" "$z"; then install -o foil -g foil -m 644 "$q" "$z.neu" && mv "$z.neu" "$z"; fi
done
[ -z "$(ls -A $BASIS/server/data/geo)" ] || chown -R foil:foil $BASIS/server/data/geo

echo "== Postgres (Dienst)"
systemctl enable --now postgresql >/dev/null

echo "== venv"
if [ ! -x $BASIS/server/.venv/bin/uvicorn ]; then
  python3 -m venv $BASIS/server/.venv
  $BASIS/server/.venv/bin/pip install -q --upgrade pip
fi
$BASIS/server/.venv/bin/pip install -q -r $BASIS/server/requirements-prod.txt
fi   # Ende Template-Teil

if [ "$MODUS" = template ]; then
  cat > /etc/systemd/system/foil-erststart.service <<EOF
[Unit]
Description=Pumpfoil-Knoten: Erststart (Geheimnisse, .env, Schluessel) — einmalig, sobald /etc/pumpfoil-instanz da ist
ConditionPathExists=/etc/pumpfoil-instanz
ConditionPathExists=!$ENVF
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/bash $BASIS/deploy/federation/node-setup.sh --erststart

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable foil-erststart.service >/dev/null
  rm -f "$BASIS/.dbpw"
  echo "Template fertig: keine Geheimnisse angelegt. Jetzt virt-sysprep + klonen; im Klon /etc/pumpfoil-instanz setzen."
  exit 0
fi

echo "== Postgres (Rolle + DB)"
if ! runuser -u postgres -- psql -Atc "select 1 from pg_roles where rolname='foil'" | grep -q 1; then
  PW=$(head -c 24 /dev/urandom | base64 | tr -d '/+=' | head -c 24)
  runuser -u postgres -- psql -qc "create role foil login password '$PW'"
  runuser -u postgres -- psql -qc "create database foil owner foil"
  echo "$PW" > $BASIS/.dbpw && chmod 600 $BASIS/.dbpw
fi

echo "== .env"
if [ ! -f $ENVF ]; then
  PW=$(cat $BASIS/.dbpw)
  TOKEN_KEY=$($BASIS/server/.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
  umask 077
  cat > $ENVF <<EOF
# Pumpfoil-Knoten $INSTANZ (Federation-Probelauf) — angelegt $(date -Is) von node-setup.sh
DATABASE_URL=postgresql+psycopg://foil:$PW@localhost:5432/foil
JWT_SECRET=$(head -c 48 /dev/urandom | base64 | tr -d '\n')
BASE_URL=https://$INSTANZ
DATA_DIR=$BASIS/data
MEDIA_DIR=$BASIS/media
WEB_DIST=$BASIS/web/dist
APP_BUILDS_DIR=$BASIS/keine-uhren-builds
FOIL_TOKEN_KEY=$TOKEN_KEY
BOT_EMAIL=
FED_INSTANZ=$INSTANZ
FED_SCHLUESSEL=$BASIS/fed-schluessel.pem
FED_WURZEL=${FED_WURZEL:-$WURZEL_TESTNETZ}
EOF
  chown foil:foil $ENVF
fi
# Aeltere .env ohne Wurzelschluessel: nachtragen (ohne ihn verwirft der Knoten die Serverliste und sieht keine Fassungen)
grep -q '^FED_WURZEL=' $ENVF || echo "FED_WURZEL=${FED_WURZEL:-$WURZEL_TESTNETZ}" >> $ENVF
# Testnetz (06.12.2026): FED_TESTNETZ=1 FED_WURZELN=<b64>,<b64>,<b64> bash node-setup.sh ... — drei Test-Wurzeln 2-von-3,
# gelten auch nach dem Livegang (KNOTEN-EINRICHTEN.md). Nur nachtragen, nie vorhandene Werte ueberschreiben.
if [ "${FED_TESTNETZ:-}" = 1 ] && [ -n "${FED_WURZELN:-}" ]; then
  grep -q '^FED_TESTNETZ=' $ENVF || echo "FED_TESTNETZ=1" >> $ENVF
  grep -q '^FED_WURZELN=' $ENVF || echo "FED_WURZELN=$FED_WURZELN" >> $ENVF
fi
# Offizielles Team (27.11.2026): Ort der globalen und federationsweiten Events (docs/TEAMS.md „Globale Events").
# Slug pumpfoil-<erster Teil der Instanz>; angelegt bzw. um neue Admins ergaenzt wird es unten, wenn der Server laeuft.
grep -q '^TEAM_GLOBAL=.' $ENVF || { sed -i '/^TEAM_GLOBAL=/d' $ENVF; echo "TEAM_GLOBAL=pumpfoil-$(echo "${INSTANZ%%.*}" | tr -cd 'a-z0-9-' | cut -c1-30)" >> $ENVF; }

echo "== Federation-Schluessel"
if [ ! -f $BASIS/fed-schluessel.pem ]; then
  $BASIS/server/.venv/bin/python $BASIS/scripts/federation/fed.py schluessel   # liest server/.env selbst
  chown foil:foil $BASIS/fed-schluessel.pem && chmod 600 $BASIS/fed-schluessel.pem
fi

# Versiegel-Schluessel (Event-Daten federationsweiter Events) gleich mit anlegen — der Dienst darf /srv/pumpfoil nicht
# beschreiben (27.11.2026: sonst 500 beim ersten federationsweiten Event)
if [ ! -f $BASIS/fed-schluessel.pem.x25519 ]; then
  (cd $BASIS/server && set -a && . ./.env && set +a && .venv/bin/python -c "from app.federation import versiegeln; versiegeln.oeffentlich_b64()")
  [ -f $BASIS/fed-schluessel.pem.x25519 ] && chown foil:foil $BASIS/fed-schluessel.pem.x25519 && chmod 600 $BASIS/fed-schluessel.pem.x25519
fi

echo "== Haertung (Security-Review 2, R2-N1/N2) — Anleitung + Pruefliste: deploy/federation/KNOTEN-HAERTEN.md"
# SSH nur mit Schluessel, root gar nicht; Firewall: SSH offen, 8090 nur aus dem internen Netz (Proxy + Partner per
# abruf_url). FED_PROXY_IP (Adresse des Reverse-Proxys) in .env eintragen, sonst glaubt der Dienst X-Forwarded-For
# niemandem (foil-node.service). Abschalten fuer Sonderfaelle: KEINE_HAERTUNG=1; anderes internes Netz: KNOTEN_NETZ=.
if [ "${KEINE_HAERTUNG:-0}" != 1 ]; then
  install -d /etc/ssh/sshd_config.d
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > /etc/ssh/sshd_config.d/10-pumpfoil.conf
  if sshd -t; then systemctl reload ssh 2>/dev/null || systemctl reload sshd || true
  else rm -f /etc/ssh/sshd_config.d/10-pumpfoil.conf; fi
  apt-get install -y -qq nftables >/dev/null
  # Vorgabe: das eigene Netz der Schnittstelle mit der Standardroute (z. B. 192.0.2.0/24); KNOTEN_NETZ= ueberschreibt.
  IFACE=$(ip route show default 2>/dev/null | awk '{print $5; exit}')
  NETZ="${KNOTEN_NETZ:-$(ip -o -4 route show dev "$IFACE" scope link proto kernel 2>/dev/null | awk '{print $1; exit}')}"
  [ -n "$NETZ" ] || NETZ=127.0.0.1
  # Reverse-Proxy: FED_PROXY_IP aus der Umgebung oder aus .env; ohne Angabe nur das interne Netz (Hinweis unten).
  PROXY="${FED_PROXY_IP:-$(sed -n 's/^FED_PROXY_IP=//p' $ENVF | tail -1)}"
  [ -n "$PROXY" ] || echo "!! FED_PROXY_IP nicht gesetzt — Port 8090 nur aus $NETZ; liegt der Proxy woanders, FED_PROXY_IP setzen."
  ERLAUBT="${PROXY:+$PROXY, }$NETZ"
  # Rueckmeldung erster Fremdbetreiber (27.11.2026): die Regeln unten beginnen mit `flush ruleset` und ersetzen
  # /etc/nftables.conf — auf einem Server mit anderen Diensten (Docker, eigene Firewall) waere das fatal. Deshalb nur,
  # wenn die Firewall erkennbar uns gehoert: keine fremden Tabellen geladen UND nftables.conf ist die Debian-Vorgabe
  # (dpkg meldet sie unveraendert) oder schon unsere Fassung. Sonst nichts anfassen, nur Hinweis.
  FREMD=$(nft list tables 2>/dev/null | grep -vx -e 'table inet filter' || true)
  if [ -s /etc/nftables.conf ] && ! grep -q 'tcp dport 8090' /etc/nftables.conf \
     && dpkg --verify nftables 2>/dev/null | grep -q ' /etc/nftables.conf$'; then
    FREMD="$FREMD /etc/nftables.conf (selbst angepasst)"
  fi
  if [ -n "$(echo $FREMD)" ] && [ "${FIREWALL_ERSETZEN:-0}" != 1 ]; then
    echo "!! Firewall NICHT angefasst: es gibt schon eigene Regeln ($(echo $FREMD | tr '\n' ' '))."
    echo "!! Bitte von Hand: Port 8090 nur fuer Proxy + internes Netz, s. deploy/federation/KNOTEN-HAERTEN.md."
    echo "!! (Ersetzen erzwingen: FIREWALL_ERSETZEN=1 — loescht ALLE vorhandenen Regeln.)"
  else
  printf '%s\n' '#!/usr/sbin/nft -f' 'flush ruleset' 'table inet filter {' '  chain input {' \
    '    type filter hook input priority 0; policy drop;' '    iif lo accept' '    ct state established,related accept' \
    '    ip protocol icmp accept' '    ip6 nexthdr icmpv6 accept' '    tcp dport 22 accept' \
    "    tcp dport 8090 ip saddr { $ERLAUBT } accept" '  }' \
    '  chain forward { type filter hook forward priority 0; policy drop; }' \
    '  chain output { type filter hook output priority 0; policy accept; }' '}' > /etc/nftables.conf
  nft -c -f /etc/nftables.conf && systemctl enable --now nftables >/dev/null && nft -f /etc/nftables.conf
  fi
  grep -q '^FED_PROXY_IP=' $ENVF || echo "# FED_PROXY_IP=<Adresse des Reverse-Proxys>   (R2-N1, sonst nur 127.0.0.1)" >> $ENVF
fi

echo "== systemd"
cp $BASIS/deploy/federation/foil-node.service $BASIS/deploy/federation/foil-fed-abgleich.service \
   $BASIS/deploy/federation/foil-fed-abgleich.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now foil-node.service foil-fed-abgleich.timer >/dev/null
# Zeitgeber wie auf dem Hauptserver (Events einfrieren, Haenger + Spot-Namen, Live-Nachrechnen, Rekorde, Heatmap,
# Speicher). NICHT: Backups (eigenes Thema je Betreiber), Konto-Sync (braucht eigene API-Zugaenge).
# (Health laeuft mit; Dienstliste/Backup-Pfad in app/api/health.py sind die des Hauptservers -> nur die Anzeige im Admin-Reiter System ist dort schief, gepusht wird nichts davon.)
cp $BASIS/deploy/federation/zeitgeber/foil-*.service $BASIS/deploy/federation/zeitgeber/foil-*.timer /etc/systemd/system/
systemctl daemon-reload
for t in $BASIS/deploy/federation/zeitgeber/foil-*.timer; do systemctl enable --now "$(basename "$t")" >/dev/null; done
systemctl restart foil-node.service

echo "== warten auf den Server"
for i in $(seq 1 60); do curl -sf http://127.0.0.1:8090/fed/v1/info >/dev/null && break; sleep 1; done
curl -s http://127.0.0.1:8090/fed/v1/info; echo

echo "== offizielles Team (globale Events)"
(cd $BASIS/server && runuser -u foil -- bash -c 'set -a; . ./.env; set +a; .venv/bin/python ../scripts/federation/offizielles-team.py') || true
echo "fertig: $INSTANZ"

# Lauf 10 (19.11.2026): haengende offene Transaktionen nach 60 s beenden — sonst legt ein Leck den Pool dauerhaft lahm.
sudo -u postgres psql -qc "ALTER ROLE foil SET idle_in_transaction_session_timeout = '60s'" || true
