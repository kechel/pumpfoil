#!/bin/bash
# Auftritt eines Testknotens (Design/Logo/Farben/Layout, Name, Schalter, Seiten) aus einer alten DB uebernehmen
# (Jan 19.11.2026: „wir hatten auch unterschiedliche logos und layout einstellungen je node zur unterscheidung").
# Nur inst_einstellung-Schluessel des Auftritts (design, name, schalter, auftritt_aus_*) und inst_seite — keine
# Federation-Zustaende (Cursor, Relay-Schalter, Register-Marken). Logo-Dateien liegen im Medienordner (bleibt).
#   deploy/federation/auftritt-uebernehmen.sh <ssh-ziel> <ssh-port> <quell-db>
# Wiederholbar: vorhandene Eintraege werden ersetzt.
# ACHTUNG Zwillinge: war der Knoten in einem frueheren Test Zwilling (Stufe 5), hat er den Auftritt des anderen gespiegelt
# bekommen (19.11.2026: node3 hiess „node4"). Dann stattdessen den Ursprungs-Auftritt
# neu setzen (Admin › Auftritt).
set -euo pipefail
ZIEL="$1"; PORT="$2"; QUELLE="$3"
ssh -o ConnectTimeout=10 -p "$PORT" "$ZIEL" "QUELLE='$QUELLE' bash -s" <<'SKRIPT'
set -euo pipefail
PSQL="sudo -u postgres psql -v ON_ERROR_STOP=1 -q"
AUSWAHL="schluessel in ('design','name','schalter') or schluessel like 'auftritt_aus_%'"
$PSQL -d foil -c "delete from inst_einstellung where $AUSWAHL"
$PSQL -d "$QUELLE" -c "\copy (select * from inst_einstellung where $AUSWAHL) to stdout" | $PSQL -d foil -c "\copy inst_einstellung from stdin"
$PSQL -d foil -c "delete from inst_seite"
$PSQL -d "$QUELLE" -c "\copy inst_seite to stdout" | $PSQL -d foil -c "\copy inst_seite from stdin"
$PSQL -d foil -c "select setval(pg_get_serial_sequence('inst_seite','id'), greatest(coalesce((select max(id) from inst_seite),0),1))" >/dev/null
echo "$(hostname): Auftritt uebernommen — $(sudo -u postgres psql -d foil -Atc "select string_agg(schluessel, ',') from inst_einstellung where $AUSWAHL"), Seiten $(sudo -u postgres psql -d foil -Atc 'select count(*) from inst_seite')"
SKRIPT
