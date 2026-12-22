#!/bin/bash
# Programmstand von pumpfoil.org auf den Ersatzserver spiegeln (22.12.2026), Zeitgeber foil-ersatz-code (alle 5 min).
# Jan: „eine 100% 1:1 kopie von pumpfoil.org mit ausnahme eines env-schalters". Datenbank und Dateien bringt der Hot Swap,
# das hier den Rest: Server-Code, Web, Skripte, Garmin-Dateien, Python-Pakete in exakt denselben Versionen.
#
# Server-Code nur in dem Stand, mit dem foil-server gerade laeuft: liegt im Arbeitsbaum etwas Neueres als der letzte
# Neustart, wartet er bis zum naechsten Neustart. Web und Garmin-Dateien sind hier sofort live, also auch dort.
# Nach einer Uebernahme (Modus „original") fasst das Skript den anderen Server nicht mehr an.
#
# server/.env: ERSATZ_SSH=nutzer@host[:port]   (Nutzer mit sudo ohne Passwort)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
Z=$(sed -n 's/^ERSATZ_SSH=//p' server/.env | tail -1)
[ -n "$Z" ] || { echo "ERSATZ_SSH fehlt in server/.env"; exit 1; }
PORT=22; case "$Z" in *:*) PORT=${Z##*:}; Z=${Z%:*} ;; esac
SSH=(ssh -p "$PORT" -o BatchMode=yes -o ConnectTimeout=15 "$Z")
FERN=/srv/pumpfoil
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/ersatz-code-$(id -u).lock"; flock -n 9 || exit 0

MODUS=$("${SSH[@]}" 'cat /srv/pfdaten/ersatz/modus 2>/dev/null || sudo -n cat /srv/pfdaten/ersatz/modus')
[ "$MODUS" = kopie ] || { echo "Ersatz ist im Modus „$MODUS“ — nichts angefasst"; exit 0; }

RS=(rsync -rlptz --chown=root:root --chmod=D755,Fu+rw,Fgo+r,Fgo-w --delete-delay --delay-updates --out-format=%n --rsync-path="sudo -n rsync"
    -e "ssh -p $PORT -o BatchMode=yes -o ConnectTimeout=15" --exclude=__pycache__ --exclude=.pytest_cache --exclude='*.pem' --exclude='*.pem.x25519' --exclude='.env*')
"${SSH[@]}" "sudo -n mkdir -p $FERN/watch $FERN/screenshots $FERN/web/src"

# sofort live
"${RS[@]}" web/assets-archiv/ "$Z:$FERN/web/assets-archiv/" >/dev/null
"${RS[@]}" web/dist/ "$Z:$FERN/web/dist/" >/dev/null
"${RS[@]}" web/public/ "$Z:$FERN/web/public/" >/dev/null
"${RS[@]}" watch/bin/ "$Z:$FERN/watch/bin/" >/dev/null
"${RS[@]}" screenshots/watch/ "$Z:$FERN/screenshots/watch/" >/dev/null

# Server-Code: nur der laufende Stand
SEIT=$(systemctl show -p ExecMainStartTimestamp --value foil-server)
NEUER=$(find server/app server/pyproject.toml -newermt "$SEIT" -type f \( -name '*.py' -o -name '*.json' -o -name '*.toml' -o -name '*.md' \) -print -quit)
if [ -n "$NEUER" ]; then echo "Server-Code neuer als der laufende foil-server ($NEUER) — wartet auf den Neustart"; exit 0; fi

PAK=$(server/.venv/bin/python -m pip freeze --exclude-editable --exclude pip-audit | grep -v '^-e ' | sort)
SUMME=$(echo "$PAK" | sha256sum | cut -d' ' -f1)
NEUSTART=0
if [ "$("${SSH[@]}" "cat $FERN/server/.pakete 2>/dev/null || true")" != "$SUMME" ]; then
  echo "Python-Pakete angleichen"
  echo "$PAK" | "${SSH[@]}" "sudo -n tee $FERN/pakete.txt >/dev/null; sudo -n $FERN/server/.venv/bin/python -m pip install -q --no-deps --disable-pip-version-check -r $FERN/pakete.txt && echo $SUMME | sudo -n tee $FERN/server/.pakete >/dev/null"
  NEUSTART=1
fi
GEAENDERT=$("${RS[@]}" --exclude=/.venv --exclude=/.pakete --exclude=/.commit --exclude=/data --exclude=/media \
  --exclude=/scratchpad --exclude=/tests --exclude='*.egg-info' server/ "$Z:$FERN/server/" | grep -vE '/$|^$' || true)
[ -z "$GEAENDERT" ] || { NEUSTART=1; echo "Server-Code: $(echo "$GEAENDERT" | wc -l) Dateien"; }
"${RS[@]}" web/src/ "$Z:$FERN/web/src/" >/dev/null
"${RS[@]}" scripts/ "$Z:$FERN/scripts/" >/dev/null
"${RS[@]}" deploy/ "$Z:$FERN/deploy/" >/dev/null
git rev-parse --short=10 HEAD | "${SSH[@]}" "sudo -n tee $FERN/server/.commit >/dev/null; cd $FERN/deploy/federation && for u in foil-hotswap.service foil-hotswap.timer foil-fed-abgleich.service foil-account-sync.service foil-account-sync.timer; do sudo -n cmp -s \$u /etc/systemd/system/\$u || { sudo -n install -m 644 \$u /etc/systemd/system/; sudo -n systemctl daemon-reload; }; done"
if [ $NEUSTART = 1 ]; then
  "${SSH[@]}" 'sudo -n systemctl restart foil-node && for i in $(seq 30); do curl -sf -o /dev/null http://127.0.0.1:8090/api/health && { echo "Kopie neu gestartet"; exit 0; }; sleep 2; done; echo "Kopie antwortet nach dem Neustart nicht"; exit 1'
fi
