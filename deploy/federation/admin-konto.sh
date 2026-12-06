#!/bin/bash
# Admin-Konto auf einem Testknoten anlegen (Jan 19.11.2026: „erstelle mir auch immer ein admin konto"). Uebernimmt E-Mail, Passwort-Hash und Anzeigenamen aus einer alten DB
# desselben Knotens (Hash verlaesst den Knoten nie, wird nicht ausgegeben). Anmelden: https://<knoten>/login
#   deploy/federation/admin-konto.sh <ssh-ziel> <ssh-port> <email> <quell-db>
#   z. B. deploy/federation/admin-konto.sh admin@192.0.2.12 22 admin@example.org foil_alt_20261119
# Wiederholbar: gibt es das Konto schon, werden nur Hash und Admin-Recht gesetzt.
set -euo pipefail
ZIEL="$1"; PORT="$2"; MAIL="$3"; QUELLE="$4"
HIER="$(cd "$(dirname "$0")" && pwd)"
scp -q -P "$PORT" "$HIER/admin_konto.py" "$ZIEL:/tmp/admin_konto.py"
ssh -o ConnectTimeout=10 -p "$PORT" "$ZIEL" "MAIL='$MAIL' QUELLE='$QUELLE' bash -s" <<'SKRIPT'
set -euo pipefail
ZEILE=$(sudo -u postgres psql -d "$QUELLE" -At -F $'\t' -c "select password_hash, coalesce(display_name,'') from users where lower(email)=lower('$MAIL') limit 1")
[ -n "$ZEILE" ] || { echo "$MAIL nicht in $QUELLE"; exit 1; }
HASH=$(printf '%s' "$ZEILE" | cut -f1); NAME=$(printf '%s' "$ZEILE" | cut -f2)
chmod 644 /tmp/admin_konto.py
cd /srv/pumpfoil/server
sudo -u foil env MAIL="$MAIL" HASH="$HASH" NAME="$NAME" bash -c 'set -a; . ./.env; set +a; .venv/bin/python /tmp/admin_konto.py'
rm -f /tmp/admin_konto.py
SKRIPT
