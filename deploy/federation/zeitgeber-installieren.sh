#!/bin/bash
# Zeitgeber (deploy/federation/zeitgeber) samt Skripten + Geodaten auf einen Knoten bringen und einschalten.
# Aufruf aus der Wurzel des Repos:  deploy/federation/zeitgeber-installieren.sh admin@192.0.2.11
# Fasst Code/Web NICHT an (dafuer node-deploy.sh), nur das hier.
set -euo pipefail
ZIEL="${1:?Aufruf: zeitgeber-installieren.sh <user@host>}"
cd "$(dirname "$0")/../.."
RS=(rsync -az --rsync-path="sudo rsync")
"${RS[@]}" scripts/haengende-sessions-abschliessen.py scripts/live-sessions-nachrechnen.py scripts/heatmap-rechnen.py \
      scripts/speicher-messen.py scripts/health-watch.py "$ZIEL":/srv/pumpfoil/scripts/
ssh "$ZIEL" "sudo install -d -o foil -g foil /srv/pumpfoil/server/data /srv/pumpfoil/server/data/geo"
"${RS[@]}" --chown=foil:foil deploy/federation/geodaten/orte.npz deploy/federation/geodaten/kueste_xyz.npy \
      "$ZIEL":/srv/pumpfoil/server/data/geo/
"${RS[@]}" --delete deploy/federation/ "$ZIEL":/srv/pumpfoil/deploy/federation/
ssh "$ZIEL" 'sudo cp /srv/pumpfoil/deploy/federation/zeitgeber/foil-* /etc/systemd/system/ && sudo systemctl daemon-reload &&
  for t in /srv/pumpfoil/deploy/federation/zeitgeber/foil-*.timer; do sudo systemctl enable --now "$(basename "$t")"; done &&
  systemctl list-timers --no-pager | grep foil-'
