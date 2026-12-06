#!/bin/bash
# Testknoten mit LEERER Datenbank neu starten (19.11.2026). Aufruf aus der Wurzel des Repos:
#   deploy/federation/knoten-frisch.sh <ssh-ziel> [ssh-port] <sicherungsname> [admin-email]
#   z. B. deploy/federation/knoten-frisch.sh admin@192.0.2.11 22 foil_alt_20261119 admin@example.org
# admin-email: dieses Admin-Konto danach aus der umbenannten alten DB uebernehmen (admin-konto.sh; Jan 19.11.2026:
# „erstelle mir auch immer ein admin konto").
#
# Umkehrbar: die bisherige DB wird nur UMBENANNT (foil -> <sicherungsname>), nichts geloescht. Zurueck:
#   systemctl stop foil-node; dropdb foil; psql -c 'ALTER DATABASE <sicherungsname> RENAME TO foil'; start.
# Schluessel, .env, Rohdaten-Ordner und Medien bleiben; die neue DB legt init_db beim Start an.
set -euo pipefail
ZIEL="$1"; PORT="${2:-22}"; ALT="${3:?Sicherungsname fehlt}"; ADMIN="${4:-}"
ssh -o ConnectTimeout=10 -p "$PORT" "$ZIEL" "ALT=$ALT bash -s" <<'EOF'
set -euo pipefail
EINHEITEN=$(systemctl list-unit-files --no-legend 'foil-*.timer' | awk '$2=="enabled"{print $1}')
sudo systemctl stop $EINHEITEN foil-node.service
if sudo -u postgres psql -Atc "select 1 from pg_database where datname='$ALT'" | grep -q 1; then
  echo "Sicherung $ALT gibt es schon — abgebrochen, nichts geaendert"; sudo systemctl start foil-node.service $EINHEITEN; exit 1
fi
for versuch in 1 2 3 4 5; do       # kurze Fremdverbindungen (Warteschleifen, psql) koennen dazwischenfunken
  sudo -u postgres psql -qc "select pg_terminate_backend(pid) from pg_stat_activity where datname='foil' and pid<>pg_backend_pid()" >/dev/null
  sudo -u postgres psql -qc "ALTER DATABASE foil RENAME TO $ALT" && break
  [ "$versuch" = 5 ] && { sudo systemctl start foil-node.service $EINHEITEN; echo "umbenennen gescheitert"; exit 1; }
  sleep 1
done
sudo -u postgres createdb -O foil foil
sudo systemctl start foil-node.service
for i in $(seq 1 60); do curl -fs -o /dev/null http://127.0.0.1:8090/api/health && break; sleep 2; done
sudo systemctl start $EINHEITEN
echo "$(hostname): frische DB, alte als $ALT, health $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/api/health)"
EOF
# Auftritt (Logo, Farben, Layout, Name, Seiten) je Knoten aus der alten DB — Jan 19.11.2026
"$(dirname "$0")/auftritt-uebernehmen.sh" "$ZIEL" "$PORT" "$ALT"
if [ -n "$ADMIN" ]; then "$(dirname "$0")/admin-konto.sh" "$ZIEL" "$PORT" "$ADMIN" "$ALT"; fi
