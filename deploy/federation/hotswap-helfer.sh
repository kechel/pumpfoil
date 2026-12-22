#!/bin/bash
# Stufe 5 Hot Swap (01.12.2026): die wenigen Schritte, die root brauchen. Aufgerufen von der App (Nutzer foil)
# per sudo (Regel /etc/sudoers.d/pumpfoil-hotswap, legt node-deploy.sh an) — nur diese festen Befehle, keine freien
# Argumente ausser geprueften Dateinamen. Siehe server/app/federation/hotswap.py.
#
# Jan, 01.12.2026: „Bei Stufe 5 muss aber alles gespiegelt werden, inklusive der Accounts. Das soll ja ein Hot Swap
# sein." — Postgres-WAL ueber HTTPS (keine direkte Netzverbindung zwischen den Hosts), zweiter ruhender Postgres
# (Cluster 17/ersatz, Port 5433) auf dem Ersatz; Uebernahme = befoerdern + .env/Schluessel des Originals.
#
#   original-vorbereiten   archive_mode an (WAL nach /var/lib/postgresql/hotswap/wal, nur solange Flag `aktiv`,
#                          hoechstens FED_HOTSWAP_SPOOL_MAX_MB bzw. min(20 GB, 20 % der Platte) — darueber Flag `voll`)
#   original-aktiv an|aus  Flag setzen/entfernen (aus: Spool leeren, `voll` weg)
#   basis-erstellen        pg_basebackup -> /var/lib/postgresql/hotswap/basis/base.tar.gz (+ .sha256)
#   wal-weg <name>         WAL-Dateien im Spool bis einschliesslich <name> loeschen (alle Ersatz-Server haben quittiert)
#   basis-weg              Grundkopie loeschen
#   ersatz-einrichten      Ordner + Cluster 17/ersatz (Port 5433) anlegen, nicht starten
#   ersatz-basis-einspielen  Grundkopie aus <ERSATZ>/basis/base.tar.gz einspielen, als Standby starten
#   ersatz-status          JSON: laeuft, im Recovery, letzte eingespielte Transaktion
#   nurlesen-an            lesende Kopie (foil-nurlesen, 127.0.0.1:8091) auf dem Standby einrichten/auffrischen
#   nurlesen-aus           lesende Kopie anhalten und entfernen
#   modus                  reiner Ersatzserver (22.12.2026): HOTSWAP_MODUS aus der .env anwenden — kopie (nur lesend) oder
#                          original (uebernehmen). Laeuft als ExecStartPre von foil-node, also: Zeile aendern, neu starten
#   modus-auffrischen      Umgebung der Kopie neu schreiben, foil-node nur bei Aenderung neu starten
#   modus-einrichten       foil-node auf diesen Betrieb umstellen (einmalig)
#   ersatz-befoerdern      Standby befoerdern, Knoten auf DB/Dateien/Schluessel/.env des Originals umstellen, neu starten
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "bitte als root"; exit 1; }
PGV=17
SPOOL=/var/lib/postgresql/hotswap
# Basis aus dem Ort dieses Skripts (07.12.2026, pumpfoil.org als Original): auf Knoten /srv/pumpfoil (Nutzer foil), auf
# pumpfoil.org /home/jan/garmin-connect-iq (Nutzer jan). Besitzer/Gruppe der Dateien = die der .env (App-Nutzer).
BASIS=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
ENVF=$BASIS/server/.env
APPU=$(stat -c %U "$ENVF" 2>/dev/null || echo foil); APPG=$(stat -c %G "$ENVF" 2>/dev/null || echo foil)
# Cluster des Originals (07.12.2026): am Port aus DATABASE_URL erkannt — pumpfoil.org hat einen eigenen Cluster 17/pumpfoil
# (Port 5434), damit der Hot Swap nur dessen Datenbank spiegelt und nicht die anderer Projekte auf derselben Maschine.
OPORT=$(sed -n 's#^DATABASE_URL=.*@[^:/]*:\([0-9][0-9]*\)/.*#\1#p' "$ENVF" 2>/dev/null | tail -1); OPORT=${OPORT:-5432}
OCL=$(pg_lsclusters -h 2>/dev/null | awk -v v="$PGV" -v p="$OPORT" '$1==v && $3==p {print $2}' | head -1); OCL=${OCL:-main}
ERSATZ=$(sed -n 's/^FED_ERSATZ_DIR=//p' "$ENVF" 2>/dev/null | tail -1)
if [ -z "$ERSATZ" ]; then [ -d /srv/pfdaten ] && ERSATZ=/srv/pfdaten/ersatz || ERSATZ=$BASIS/ersatz; fi
# Alles unter $ERSATZ gehoert dem App-Nutzer, dieses Skript laeuft als root (Security-Review 22.12.2026): keine Verweise statt
# Ordnern hinnehmen (sonst schriebe root woanders hin) und Werte von dort pruefen, bevor sie in einen Befehl kommen.
[[ "$ERSATZ" =~ ^/[A-Za-z0-9._/-]+$ && "$ERSATZ" != *..* ]] || { echo "FED_ERSATZ_DIR ungueltig"; exit 1; }
for x in "$ERSATZ" "$ERSATZ"/{basis,data,media,identitaet,wal,pg,identitaet/dateien}; do [ ! -L "$x" ] || { echo "$x ist ein Verweis"; exit 1; }; done
schreib() { install -m 644 /dev/stdin "$1"; }          # legt neu an, folgt keinem Verweis
exec 9>/run/pumpfoil-hotswap.lock
flock -w 600 9 || { echo "gesperrt"; exit 1; }

# .env des Originals fuer diesen Knoten umschreiben (07.12.2026): Basispfad des Originals -> $BASIS (z. B. WEB_DIST unter
# /home/jan/garmin-connect-iq -> /srv/pumpfoil) und *_FILE-Dateien aus dem Identitaetspaket ($ERSATZ/identitaet/dateien).
env_umschreiben() {   # $1 = original.env -> stdout
  local ob dat v
  ob=$(head -c 300 "$ERSATZ/identitaet/basis" 2>/dev/null || true)
  [[ -z "$ob" || "$ob" =~ ^/[A-Za-z0-9._/-]+$ ]] || { echo "identitaet/basis ungueltig" >&2; exit 1; }
  if [ -n "$ob" ] && [ "$ob" != "$BASIS" ]; then sed "s#${ob}#${BASIS}#g" "$1"; else cat "$1"; fi | {
    dat="$ERSATZ/identitaet/dateien"
    if [ -d "$dat" ]; then
      local wl; wl=$(ls "$dat" 2>/dev/null | grep -E '^[A-Z0-9_]+_FILE$' | tr '\n' '|' | sed 's/|$//')
      if [ -n "$wl" ]; then grep -vE "^(${wl})="; for v in $(ls "$dat" | grep -E '^[A-Z0-9_]+_FILE$'); do echo "$v=$dat/$v"; done; else cat; fi
    else cat; fi
  }
}

# ------------------------------------------------------------------ reiner Ersatzserver (22.12.2026)
# Jan: „eine db-ebene gesyncte live-kopie … einfach umschalten ohne irgendwas aendern zu muessen ausser einen einzelnen
# env-schalter". foil-node laeuft mit der Umgebung des Originals auf dem Standby; HOTSWAP_MODUS entscheidet, ob nur lesend.
WENV=/etc/pumpfoil-ersatz.env
TIMER_ORIGINAL="foil-fed-abgleich foil-events-einfrieren foil-haenger foil-health foil-heatmap foil-live-analyse foil-records foil-speicher foil-account-sync"
wirk_env() {   # $1 = kopie|original -> stdout
  local oenv="$ERSATZ/identitaet/original.env" herk weg
  herk=$(sed -n 's/^BASE_URL=//p' "$oenv" | tail -1 | tr -d "\"'")
  # Kopie: ohne Zugaenge nach aussen (Mail, Push, Uhren-Anbieter) — sie darf nichts verschicken und keine Zugriffs-Schluessel
  # der Fahrer erneuern, sonst verliert das Original seine Verknuepfungen
  [ "$1" = kopie ] && weg='^(SMTP_|VAPID_|BOT_|OAUTH_|GARMIN_CLIENT|DB_POOL_SIZE=|DB_MAX_OVERFLOW=)' || weg='^$'
  env_umschreiben "$oenv" | sed -e 's#^\(DATABASE_URL=.*@[^:/]*\):[0-9][0-9]*/#\1:5433/#' -e 's#^\(DATABASE_URL=.*@localhost\)/#\1:5433/#' \
    | grep -vE '^(DATA_DIR|MEDIA_DIR|FED_SCHLUESSEL|FED_ERSATZ_DIR|FED_HOTSWAP_[A-Z_]*|ERSATZ_SSH|HOTSWAP_MODUS|FOIL_NUR_LESEN[A-Z_]*|TEST_DATABASE_URL)=' | grep -vE "$weg"
  printf "DATA_DIR=%s\nMEDIA_DIR=%s\nFED_SCHLUESSEL=%s\n" "$ERSATZ/data" "$ERSATZ/media" "$ERSATZ/identitaet/fed-schluessel.pem"
  [ "$1" = kopie ] && printf "DB_POOL_SIZE=5\nDB_MAX_OVERFLOW=5\nFOIL_NUR_LESEN=1\nFOIL_NUR_LESEN_HERKUNFT=%s\n" "$herk"
  return 0
}
wirk_env_schreiben() {   # $1 = Modus; Rueckgabe 0 = geaendert
  local neu; neu=$(wirk_env "$1")
  echo "$neu" | grep -q '^DATABASE_URL=.*:5433/' || { echo "Umgebung unvollstaendig, nichts geaendert"; exit 1; }
  [ "$(cat "$WENV" 2>/dev/null)" = "$neu" ] && return 1
  install -m 600 /dev/null "$WENV"; echo "$neu" > "$WENV"
}
standby() { runuser -u postgres -- psql -p 5433 -Atc "select pg_is_in_recovery()" 2>/dev/null || true; }
original_lebt() {   # antwortet das Original noch selbst (nicht als lesende Kopie)?
  local url i k
  url=$(sed -n 's/^BASE_URL=//p' "$ERSATZ/identitaet/original.env" | tail -1 | tr -d "\"'")
  for i in 1 2 3; do
    k=$(curl -s -m 8 -o /dev/null -D - "$url/api/health" 2>/dev/null | tr -d '\r' || true)
    if echo "$k" | head -1 | grep -q ' 200' && ! echo "$k" | grep -qi '^x-nur-lesen:'; then return 0; fi
    sleep 2
  done
  return 1
}

case "${1:-}" in
modus)
  [ -f "$ERSATZ/identitaet/original.env" ] && [ -f "$ERSATZ/identitaet/fed-schluessel.pem" ] || { echo "Identitaet des Originals fehlt"; exit 1; }
  M=$(sed -n 's/^HOTSWAP_MODUS=//p' "$ENVF" | tail -1 | tr -d "\"' "); M=${M:-kopie}
  case "$M" in kopie|original|original-erzwingen) ;; *) echo "HOTSWAP_MODUS=$M unbekannt — bleibe Kopie"; M=kopie ;; esac
  if [ "$M" != kopie ] && [ ! -f "$ERSATZ/befoerdert" ]; then
    if [ "$M" = original ] && original_lebt; then
      # zwei Originale mit derselben Identitaet waeren schlimmer als eins, das fehlt
      echo "UEBERNAHME VERWEIGERT: das Original antwortet noch. Erst dort foil-server anhalten, dann foil-node neu starten. Bleibe Kopie."
      M=kopie
    elif [ "$(standby)" != t ]; then
      echo "UEBERNAHME VERWEIGERT: die Datenbank-Kopie laeuft nicht als Standby. Bleibe Kopie."; M=kopie
    else
      echo "UEBERNAHME: Datenbank wird befoerdert"
      systemctl disable -q --now foil-hotswap.timer; systemctl stop foil-hotswap.service || true
      runuser -u postgres -- psql -p 5433 -Atc "select pg_promote(true, 120)" | grep -qx t || { echo "Befoerdern fehlgeschlagen"; exit 1; }
      date -Is | schreib "$ERSATZ/befoerdert"
    fi
  fi
  [ "$M" = kopie ] || M=original
  wirk_env_schreiben "$M" || true
  if [ "$M" = original ]; then
    systemctl disable -q --now foil-hotswap.timer || true
    for u in $TIMER_ORIGINAL; do
      [ -f "/etc/systemd/system/$u.timer" ] || { echo "Zeitgeber $u fehlt"; continue; }
      install -d "/etc/systemd/system/$u.service.d"
      printf "[Service]\nEnvironmentFile=\nEnvironmentFile=%s\n" "$WENV" > "/etc/systemd/system/$u.service.d/zz-hotswap.conf"
    done
    systemctl daemon-reload
    for u in $TIMER_ORIGINAL; do [ -f "/etc/systemd/system/$u.timer" ] && systemctl enable -q --now --no-block "$u.timer" || true; done
  else
    for u in $TIMER_ORIGINAL; do systemctl disable -q --now "$u.timer" 2>/dev/null || true; done
    [ -f "$ERSATZ/befoerdert" ] || systemctl enable -q --now --no-block foil-hotswap.timer
  fi
  echo "$M" | schreib "$ERSATZ/modus"
  echo "Modus: $M" ;;
modus-auffrischen)
  if [ "$(cat "$ERSATZ/modus" 2>/dev/null)" = kopie ] && wirk_env_schreiben kopie; then systemctl restart --no-block foil-node; echo "neu gestartet"; fi
  echo ok ;;
modus-einrichten)
  install -d /etc/systemd/system/foil-node.service.d
  printf "%s\n" "# Reiner Ersatzserver (hotswap-helfer.sh modus-einrichten): Kopie bzw. Original laut HOTSWAP_MODUS in server/.env" \
    "[Unit]" "RequiresMountsFor=$ERSATZ" "After=postgresql@$PGV-ersatz.service" \
    "[Service]" "EnvironmentFile=" "EnvironmentFile=-$WENV" "TimeoutStartSec=15min" \
    "ExecStartPre=+$BASIS/deploy/federation/hotswap-helfer.sh modus" "ExecStart=" \
    "ExecStart=$BASIS/server/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8090 --workers 4 --proxy-headers --forwarded-allow-ips=\${FED_PROXY_IP}" \
    "ReadWritePaths=$ERSATZ/data $ERSATZ/media" > /etc/systemd/system/foil-node.service.d/zz-hotswap.conf
  systemctl disable -q --now foil-nurlesen 2>/dev/null || true
  rm -f /etc/systemd/system/foil-nurlesen.service /etc/pumpfoil-nurlesen.env
  systemctl daemon-reload
  echo ok ;;
original-vorbereiten)
  install -d -o postgres -g "$APPG" -m 2750 "$SPOOL" "$SPOOL/wal" "$SPOOL/basis"
  K=/etc/postgresql/$PGV/$OCL/conf.d/pumpfoil-hotswap.conf
  # Spool-Obergrenze (Review A11 c, 01.12.2026): FED_HOTSWAP_SPOOL_MAX_MB aus der .env, sonst min(20 GB, 20 % der
  # Platte). Darueber kopiert archive_command nichts mehr und meldet `voll` (Erfolg an Postgres, damit pg_wal nie
  # volllaeuft und das Original nie steht); die App pausiert dann die Rolle (hotswap.py original_lauf). Gilt auch,
  # wenn der App-Takt gerade nicht laeuft.
  MAXMB=$(sed -n 's/^FED_HOTSWAP_SPOOL_MAX_MB=//p' "$ENVF" 2>/dev/null | tail -1 | tr -dc 0-9)
  if [ -z "$MAXMB" ] || [ "$MAXMB" -le 0 ]; then
    GES=$(df -Pm "$SPOOL" | awk 'NR==2 {print $2}')
    MAXMB=$(( ${GES:-0} / 5 )); [ "$MAXMB" -gt 20480 ] && MAXMB=20480
    [ "$MAXMB" -gt 0 ] || MAXMB=20480
  fi
  NEU=$(printf "%s\n" "# Pumpfoil Stufe 5 Hot Swap (hotswap-helfer.sh): WAL nur archivieren, solange $SPOOL/aktiv existiert, hoechstens $MAXMB MB" \
    "wal_level = replica" "archive_mode = on" "archive_timeout = 60" \
    "archive_command = 'test ! -f $SPOOL/aktiv || test -f $SPOOL/wal/%f || test -f $SPOOL/voll || { test \$(du -sm $SPOOL/wal | cut -f1) -ge $MAXMB && touch $SPOOL/voll; } || (cp --sparse=always %p $SPOOL/wal/%f.tmp && chmod 640 $SPOOL/wal/%f.tmp && mv $SPOOL/wal/%f.tmp $SPOOL/wal/%f)'")
  ALT=$(cat "$K" 2>/dev/null || true)
  if [ "$ALT" != "$NEU" ]; then
    echo "$NEU" > "$K"
    if printf "%s\n" "$ALT" | grep -qx "archive_mode = on" && printf "%s\n" "$ALT" | grep -qx "wal_level = replica"; then
      # nur archive_command/archive_timeout geaendert: neu laden genuegt, kein Neustart des Originals
      systemctl reload postgresql@$PGV-$OCL
      echo "postgres neu geladen"
    else
      # archive_mode braucht einen Neustart; der Knoten verliert dafuer ein paar Sekunden die DB
      systemctl restart postgresql@$PGV-$OCL
      echo "postgres neu gestartet"
    fi
  fi
  echo ok ;;
original-aktiv)
  case "${2:-}" in
    an) rm -f "$SPOOL/voll"; install -o postgres -g "$APPG" -m 640 /dev/null "$SPOOL/aktiv" ;;
    aus) rm -f "$SPOOL/aktiv" "$SPOOL/voll" "$SPOOL"/wal/* "$SPOOL"/basis/* ;;
    *) echo "an|aus"; exit 2 ;;
  esac
  echo ok ;;
basis-erstellen)
  [ -f "$SPOOL/aktiv" ] || { echo "erst original-aktiv an"; exit 1; }
  rm -rf "$SPOOL/basis/tmp"; install -d -o postgres -g "$APPG" -m 2750 "$SPOOL/basis/tmp"
  runuser -u postgres -- pg_basebackup -p "$OPORT" -D "$SPOOL/basis/tmp" -Ft -z -X none -c fast --no-manifest
  # erst fertig machen, dann sichtbar (22.12.2026): sonst fragt der Ersatz sie an, bevor die Rechte stimmen (HTTP 500)
  sha256sum "$SPOOL/basis/tmp/base.tar.gz" | cut -d' ' -f1 > "$SPOOL/basis/tmp/base.tar.gz.sha256"
  chown postgres:"$APPG" "$SPOOL"/basis/tmp/base.tar.gz*; chmod 640 "$SPOOL"/basis/tmp/base.tar.gz*
  mv "$SPOOL/basis/tmp/base.tar.gz" "$SPOOL/basis/base.tar.gz"
  mv "$SPOOL/basis/tmp/base.tar.gz.sha256" "$SPOOL/basis/base.tar.gz.sha256"
  rm -rf "$SPOOL/basis/tmp"
  echo ok ;;
wal-weg)
  N="${2:-}"; [[ "$N" =~ ^[0-9A-F]{24}$ ]] || { echo "WAL-Name"; exit 2; }
  for f in "$SPOOL"/wal/*; do
    b=$(basename "$f"); [[ "$b" =~ ^[0-9A-F]{24}$ ]] || continue
    [[ "$b" < "$N" || "$b" == "$N" ]] && rm -f "$f"
  done
  echo ok ;;
env-lesen)
  # fuer das Identitaetspaket an den wirksamen Ersatz (versiegelt; die App liest die .env sonst nicht)
  cat "$ENVF" ;;
basis-weg)
  rm -f "$SPOOL"/basis/base.tar.gz "$SPOOL"/basis/base.tar.gz.sha256; echo ok ;;
ersatz-einrichten)
  install -d -o "$APPU" -g "$APPG" -m 711 "$ERSATZ"          # postgres muss nach pg/ und wal/ hinein, Inhalte einzeln geschuetzt
  install -d -o "$APPU" -g "$APPG" -m 750 "$ERSATZ/basis" "$ERSATZ/data" "$ERSATZ/media"
  install -d -o "$APPU" -g "$APPG" -m 700 "$ERSATZ/identitaet"
  install -d -o "$APPU" -g postgres -m 2770 "$ERSATZ/wal"
  if ! pg_lsclusters -h | awk '$2=="ersatz"' | grep -q .; then
    rm -rf /etc/postgresql/$PGV/ersatz              # halb angelegt (z. B. abgebrochener Versuch)
    find "$ERSATZ/pg" -mindepth 1 -delete 2>/dev/null || true
    install -d -o postgres -g postgres -m 700 "$ERSATZ/pg"
    pg_createcluster $PGV ersatz --datadir "$ERSATZ/pg" -p 5433 --start-conf manual >/dev/null
    printf "%s\n" "# Ersatz (Hot Swap, hotswap-helfer.sh): Standby, holt WAL aus $ERSATZ/wal" \
      "port = 5433" "hot_standby = on" "archive_mode = off" "shared_buffers = 512MB" \
      "restore_command = 'cp $ERSATZ/wal/%f %p'" \
      "archive_cleanup_command = 'pg_archivecleanup $ERSATZ/wal %r'" \
      "recovery_target_timeline = 'latest'" > /etc/postgresql/$PGV/ersatz/conf.d/pumpfoil-ersatz.conf
  fi
  echo ok ;;
ersatz-basis-einspielen)
  T="$ERSATZ/basis/base.tar.gz"; [ -f "$T" ] || { echo "keine Grundkopie"; exit 1; }
  pg_ctlcluster $PGV ersatz stop 2>/dev/null || true
  find "$ERSATZ/pg" -mindepth 1 -delete
  tar -xzf "$T" -C "$ERSATZ/pg"
  # Konfiguration des Originals im Datenverzeichnis nicht uebernehmen (Port, Archivierung kommen aus conf.d)
  : > "$ERSATZ/pg/postgresql.auto.conf"
  touch "$ERSATZ/pg/standby.signal"
  chown -R postgres:postgres "$ERSATZ/pg"; chmod 700 "$ERSATZ/pg"
  echo auto > /etc/postgresql/$PGV/ersatz/start.conf     # nach einem Neustart des Knotens weiter einspielen
  pg_ctlcluster $PGV ersatz start
  echo ok ;;
ersatz-status)
  if pg_lsclusters -h 2>/dev/null | awk '$2=="ersatz" && $4 ~ /^online/' | grep -q .; then
    R=$(runuser -u postgres -- psql -p 5433 -Atc "select pg_is_in_recovery(), coalesce(extract(epoch from pg_last_xact_replay_timestamp())::bigint, 0)" 2>/dev/null || echo "f|0")
    echo "{\"laeuft\": true, \"recovery\": $( [ "${R%%|*}" = t ] && echo true || echo false ), \"eingespielt_bis\": ${R##*|}}"
  else
    echo '{"laeuft": false}'
  fi ;;
nurlesen-an)
  # Lesende Kopie (01.12.2026): zweite App-Instanz im Nur-Lese-Modus auf dem
  # Standby (5433) und den Ersatz-Dateien, mit .env/Schluessel des Originals (Anmeldungen gelten weiter). Nur lokal
  # (127.0.0.1:8091) — foil-node reicht /ersatz-lesen/... durch. Wiederholbar; startet nur bei Aenderung neu.
  OENV="$ERSATZ/identitaet/original.env"
  [ -f "$OENV" ] || { echo "Identitaet des Originals fehlt"; exit 1; }
  pg_lsclusters -h 2>/dev/null | awk '$2=="ersatz" && $4 ~ /^online/' | grep -q . || { echo "Standby laeuft nicht"; exit 1; }
  HERK=$(sed -n 's/^BASE_URL=//p' "$OENV" | tail -1 | tr -d '"'"'"'')
  NEU=$(sed -e 's#^\(DATABASE_URL=.*@[^:/]*\):[0-9][0-9]*/#\1:5433/#' -e 's#^\(DATABASE_URL=.*@localhost\)/#\1:5433/#' \
      -e '/^DATA_DIR=/d' -e '/^MEDIA_DIR=/d' -e '/^FED_SCHLUESSEL=/d' -e '/^FED_ERSATZ_DIR=/d' \
      -e '/^DB_POOL_SIZE=/d' -e '/^DB_MAX_OVERFLOW=/d' -e '/^FOIL_NUR_LESEN/d' <(env_umschreiben "$OENV")
    printf "DATA_DIR=%s\nMEDIA_DIR=%s\nFED_SCHLUESSEL=%s\nDB_POOL_SIZE=4\nDB_MAX_OVERFLOW=4\nFOIL_NUR_LESEN=1\nFOIL_NUR_LESEN_HERKUNFT=%s\n" \
      "$ERSATZ/data" "$ERSATZ/media" "$ERSATZ/identitaet/fed-schluessel.pem" "$HERK")
  U=/etc/systemd/system/foil-nurlesen.service; EF=/etc/pumpfoil-nurlesen.env
  UNEU=$(printf "%s\n" "# Lesende Kopie des Originals (hotswap-helfer.sh nurlesen-an) — Nur-Lese-Modus auf dem Standby" \
    "[Unit]" "Description=Pumpfoil lesende Kopie (Hot-Swap-Ersatz)" "After=network.target postgresql@$PGV-ersatz.service" "" \
    "[Service]" "Type=simple" "User=foil" "WorkingDirectory=$BASIS/server" "EnvironmentFile=$EF" \
    "Environment=PYTHONPATH=$BASIS/server" \
    "ExecStart=$BASIS/server/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8091 --workers 1 --proxy-headers --forwarded-allow-ips=127.0.0.1" \
    "Restart=on-failure" "RestartSec=10" "ProtectSystem=strict" "ProtectHome=yes" "PrivateTmp=yes" "NoNewPrivileges=yes" \
    "ProtectKernelTunables=yes" "ProtectKernelModules=yes" "ProtectControlGroups=yes" "RestrictSUIDSGID=yes" "" \
    "[Install]" "WantedBy=multi-user.target")
  GEAENDERT=0
  [ "$(cat "$EF" 2>/dev/null)" = "$NEU" ] || { install -m 600 /dev/null "$EF"; echo "$NEU" > "$EF"; GEAENDERT=1; }
  [ "$(cat "$U" 2>/dev/null)" = "$UNEU" ] || { echo "$UNEU" > "$U"; systemctl daemon-reload; GEAENDERT=1; }
  systemctl enable -q foil-nurlesen
  if [ $GEAENDERT = 1 ] || ! systemctl is-active -q foil-nurlesen; then systemctl restart foil-nurlesen; echo "neu gestartet"; fi
  echo ok ;;
nurlesen-aus)
  systemctl disable -q --now foil-nurlesen 2>/dev/null || true
  rm -f /etc/systemd/system/foil-nurlesen.service /etc/pumpfoil-nurlesen.env; systemctl daemon-reload
  echo ok ;;
ersatz-befoerdern)
  # Abgekoppelt: der Schritt startet foil-node neu — der Aufrufer (die App) wuerde sonst mitbeendet
  [ -f "$ERSATZ/identitaet/original.env" ] && [ -f "$ERSATZ/identitaet/fed-schluessel.pem" ] || { echo "Identitaet des Originals fehlt"; exit 1; }
  flock -u 9
  systemd-run --unit="pumpfoil-uebernahme-$(date +%s)" --collect "$0" ersatz-befoerdern-jetzt >/dev/null
  echo gestartet ;;
ersatz-befoerdern-jetzt)
  OENV="$ERSATZ/identitaet/original.env"; OKEY="$ERSATZ/identitaet/fed-schluessel.pem"
  [ -f "$OENV" ] && [ -f "$OKEY" ] || { echo "Identitaet des Originals fehlt"; exit 1; }
  systemctl disable -q --now foil-nurlesen 2>/dev/null || true      # lesende Kopie endet, der Knoten wird das Original
  rm -f /etc/systemd/system/foil-nurlesen.service /etc/pumpfoil-nurlesen.env
  pg_ctlcluster $PGV ersatz promote
  sed -i 's/^start_conf.*/start_conf = '"'"'auto'"'"'/' /etc/postgresql/$PGV/ersatz/start.conf 2>/dev/null || echo auto > /etc/postgresql/$PGV/ersatz/start.conf
  T=$(date +%Y%m%d-%H%M%S)
  cp -a "$ENVF" "$ENVF.vor-uebernahme-$T"
  for k in fed-schluessel.pem fed-schluessel.pem.x25519; do [ -f "$BASIS/$k" ] && cp -a "$BASIS/$k" "$BASIS/$k.vor-uebernahme-$T"; done
  # .env des Originals, nur Port und Pfade auf diesen Knoten umgeschrieben
  sed -e 's#^\(DATABASE_URL=.*@[^:/]*\):[0-9][0-9]*/#\1:5433/#' -e 's#^\(DATABASE_URL=.*@localhost\)/#\1:5433/#' \
      -e '/^DATA_DIR=/d' -e '/^MEDIA_DIR=/d' -e '/^FED_SCHLUESSEL=/d' -e '/^FED_ERSATZ_DIR=/d' <(env_umschreiben "$OENV") > "$ENVF.neu"
  printf "DATA_DIR=%s\nMEDIA_DIR=%s\nFED_SCHLUESSEL=%s\n" "$ERSATZ/data" "$ERSATZ/media" "$BASIS/fed-schluessel.pem" >> "$ENVF.neu"
  cat "$ENVF.neu" > "$ENVF"; rm -f "$ENVF.neu"      # Besitzer/Rechte der bisherigen .env bleiben
  # Einrichtung aus dem Webinterface liegt im DATA_DIR (node-deploy.sh) — Drop-ins auf den neuen Ort zeigen lassen
  for u in foil-node foil-fed-abgleich; do
    install -d /etc/systemd/system/$u.service.d
    printf "[Service]\nEnvironmentFile=-%s/einrichtung.env\n" "$ERSATZ/data" > /etc/systemd/system/$u.service.d/einrichtung.conf
  done
  systemctl daemon-reload
  install -o "$APPU" -g "$APPG" -m 600 "$OKEY" "$BASIS/fed-schluessel.pem"
  [ -f "$ERSATZ/identitaet/fed-schluessel.pem.x25519" ] && install -o "$APPU" -g "$APPG" -m 600 "$ERSATZ/identitaet/fed-schluessel.pem.x25519" "$BASIS/fed-schluessel.pem.x25519"
  systemctl restart foil-node
  echo ok ;;
*)
  echo "Befehle: original-vorbereiten | original-aktiv an|aus | basis-erstellen | wal-weg <name> | basis-weg | ersatz-einrichten | ersatz-basis-einspielen | ersatz-status | nurlesen-an | nurlesen-aus | modus | modus-auffrischen | modus-einrichten | ersatz-befoerdern"; exit 2 ;;
esac
