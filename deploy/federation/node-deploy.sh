#!/bin/bash
# Code aus dem Arbeitsbaum auf einen Knoten spielen. Aufruf aus der Wurzel des Repos:
#   deploy/federation/node-deploy.sh admin@192.0.2.11            Code + Web (vorher: cd web && npm run build)
#   deploy/federation/node-deploy.sh admin@192.0.2.11 --setup node1.example.org   beim ersten Mal
# Der Nutzer braucht sudo ohne Passwort auf dem Knoten (root-ssh ist nicht noetig).
# Kopiert NUR Code und das gebaute Web — nie .env, Daten, Medien, venv, Schluessel. Kein --delete auf Datenordnern.
set -euo pipefail
ZIEL="${1:?Aufruf: node-deploy.sh <user@host[:port]> [--setup <instanz>]}"
# Port fuer Knoten hinter einem Host mit Port-Weiterleitung (z. B. admin@203.0.113.5:<ssh-port>)
PORT=22
if [[ "$ZIEL" == *:* ]]; then PORT="${ZIEL##*:}"; ZIEL="${ZIEL%:*}"; fi
ssh() { command ssh -p "$PORT" "$@"; }
export RSYNC_RSH="ssh -p $PORT"
cd "$(dirname "$0")/../.."
[ -f web/dist/index.html ] || { echo "web/dist fehlt — erst: cd web && npm run build"; exit 1; }
# 27.11.2026: einen Abend lang wurde nur der Server verteilt, das Web blieb auf dem Stand von 19:40 — neuere Quellen
# als web/dist/index.html = nicht gebaut -> abbrechen
NEUER=$(find web/src web/index.html web/public -newer web/dist/index.html -type f 2>/dev/null | head -3)
[ -z "$NEUER" ] || { echo "web/dist ist aelter als die Quellen ($(echo $NEUER | tr '\n' ' ')) — erst: cd web && npm run build"; exit 1; }
ssh "$ZIEL" "command -v rsync >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsync >/dev/null"
ssh "$ZIEL" "sudo mkdir -p /srv/pumpfoil/server /srv/pumpfoil/web /srv/pumpfoil/scripts /srv/pumpfoil/deploy"
if ssh "$ZIEL" "sudo test -f /srv/pfdaten/ersatz/modus -o -f /srv/pumpfoil/ersatz/modus"; then
  echo "Reiner Ersatzserver: bekommt seinen Stand selbst vom Original (deploy/ersatz-code-abgleich.sh)"; exit 1; fi
RS=(rsync -az --rsync-path="sudo rsync")
"${RS[@]}" --delete --exclude /.venv --exclude /.env --exclude /data --exclude /media --exclude /scratchpad \
      --exclude __pycache__ --exclude /tests --exclude '*.pem' server/ "$ZIEL":/srv/pumpfoil/server/
"${RS[@]}" --delete web/dist/ "$ZIEL":/srv/pumpfoil/web/dist/
"${RS[@]}" --delete scripts/federation/ "$ZIEL":/srv/pumpfoil/scripts/federation/
"${RS[@]}" --delete deploy/federation/ "$ZIEL":/srv/pumpfoil/deploy/federation/
# Stufe 5 Hot Swap (hotswap-helfer.sh, 01.12.2026): foil darf genau dieses root-Skript per sudo aufrufen (feste Befehle)
ssh "$ZIEL" 'sudo chown root:root /srv/pumpfoil/deploy/federation/hotswap-helfer.sh && sudo chmod 755 /srv/pumpfoil/deploy/federation/hotswap-helfer.sh && R="foil ALL=(root) NOPASSWD: /srv/pumpfoil/deploy/federation/hotswap-helfer.sh"; [ "$(sudo cat /etc/sudoers.d/pumpfoil-hotswap 2>/dev/null)" = "$R" ] || { echo "$R" | sudo tee /etc/sudoers.d/pumpfoil-hotswap.neu >/dev/null && sudo visudo -cf /etc/sudoers.d/pumpfoil-hotswap.neu >/dev/null && sudo chmod 440 /etc/sudoers.d/pumpfoil-hotswap.neu && sudo mv /etc/sudoers.d/pumpfoil-hotswap.neu /etc/sudoers.d/pumpfoil-hotswap; }'
# Skripte der Zeitgeber (deploy/federation/zeitgeber) — einzeln, ohne --delete
"${RS[@]}" scripts/haengende-sessions-abschliessen.py scripts/live-sessions-nachrechnen.py scripts/heatmap-rechnen.py \
      scripts/speicher-messen.py scripts/health-watch.py scripts/verknuepfte-konten-syncen.py "$ZIEL":/srv/pumpfoil/scripts/
# Offene Geodaten (GeoNames-Orte fuer Spot-Namen ohne Netz, Kueste fuer die Sportart-Regel); liegen nicht im Git,
# also vom Arbeitsrechner. Nur diese zwei Dateien, nie den Datenordner abgleichen.
# Frischer Knoten: den Nutzer foil legt erst node-setup.sh an (--setup), dann gleich die Ordner hier
ssh "$ZIEL" "id foil >/dev/null 2>&1 || sudo useradd --system --home /srv/pumpfoil --shell /usr/sbin/nologin foil; sudo install -d -o foil -g foil /srv/pumpfoil/server/data /srv/pumpfoil/server/data/geo"
# Geodaten aus dem Repo (deploy/federation/geodaten, 27.11.2026) — dieselben Dateien wie im Partner-Paket
"${RS[@]}" --chown=foil:foil deploy/federation/geodaten/kueste_xyz.npy deploy/federation/geodaten/orte.npz \
      "$ZIEL":/srv/pumpfoil/server/data/geo/
# Einrichtung aus dem Webinterface (20.11.2026): <DATA_DIR>/einrichtung.env NACH der .env laden (Werte dort gewinnen)
ssh "$ZIEL" 'D=$(sudo sed -n "s/^DATA_DIR=//p" /srv/pumpfoil/server/.env); D=${D:-/srv/pumpfoil/server/data}; for u in foil-node foil-fed-abgleich foil-hotswap; do sudo install -d /etc/systemd/system/$u.service.d; printf "[Service]\nEnvironmentFile=-%s/einrichtung.env\n" "$D" | sudo tee /etc/systemd/system/$u.service.d/einrichtung.conf >/dev/null; done; sudo systemctl daemon-reload'
# Zeitlimit des Abgleichs + eigener Hot-Swap-Takt (22.12.2026) — Letzterer nur, wo es einen Hot Swap gibt
ssh "$ZIEL" 'D=/srv/pumpfoil/deploy/federation; if [ -f /etc/systemd/system/foil-fed-abgleich.service ]; then sudo install -m 644 $D/foil-fed-abgleich.service /etc/systemd/system/; fi; if [ -d /etc/postgresql/17/ersatz ] || ls /etc/postgresql/17/*/conf.d/pumpfoil-hotswap.conf >/dev/null 2>&1; then sudo install -m 644 $D/foil-hotswap.service $D/foil-hotswap.timer /etc/systemd/system/; sudo install -m 644 $D/foil-account-sync.service $D/foil-account-sync.timer /etc/systemd/system/; sudo systemctl daemon-reload; [ "$(sudo cat /srv/pfdaten/ersatz/modus /srv/pumpfoil/ersatz/modus 2>/dev/null)" = original ] || sudo systemctl enable -q --now foil-hotswap.timer; else sudo systemctl daemon-reload; fi'
if [ "${2:-}" = "--setup" ]; then
  ssh "$ZIEL" "sudo bash /srv/pumpfoil/deploy/federation/node-setup.sh ${3:?Instanz fehlt}"
else
  ssh "$ZIEL" "sudo systemctl restart foil-node.service; sudo systemctl try-restart foil-nurlesen.service; sleep 2 && systemctl is-active foil-node.service"
fi
