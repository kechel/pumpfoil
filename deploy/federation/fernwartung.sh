#!/usr/bin/env bash
# Fernwartung OHNE Datenzugriff fuer einen Pumpfoil-Knoten (Jan, 11.11.2026).
#
# Legt einen Wartungsnutzer an, der per SSH-Schluessel Updates und Wartung machen darf (auch mit Claude Code), aber
# weder die Datenbank noch data/, media/, .env oder den Federation-Schluessel lesen kann. Alles laeuft ueber eine feste
# sudo-Befehlsliste; jeder Aufruf steht im sudo-Log (journalctl _COMM=sudo).
#
#   bash fernwartung.sh an  <ssh-public-key-datei> [nutzer]     (als root, auf dem Knoten)
#   bash fernwartung.sh aus [nutzer]                             (Zugang komplett entfernen)
#
# NIE AUSGEFUEHRT — erst auf einem Testknoten mit Jan durchgehen. Grenzen ehrlich: wer Code deployen darf, kann mit
# einem praeparierten Stand auch Daten lesen (der Dienst laeuft als foil). Deshalb deployt der Wartungsnutzer nur
# freigegebene Staende (`deploy-stand <git-hash>` aus dem Repo des Betreibers), nicht beliebige Dateien.
set -euo pipefail

AKTION="${1:?an|aus}"
NUTZER="${3:-pf-wartung}"
[ "$AKTION" = "aus" ] && NUTZER="${2:-pf-wartung}"
BASIS=/srv/pumpfoil
SUDOERS=/etc/sudoers.d/90-$NUTZER
HELFER=/usr/local/sbin/pf-wartung

if [ "$AKTION" = "aus" ]; then
  rm -f "$SUDOERS" "$HELFER"
  id "$NUTZER" >/dev/null 2>&1 && userdel -r "$NUTZER" 2>/dev/null || true
  echo "Fernwartung fuer $NUTZER entfernt."
  exit 0
fi

SCHLUESSEL="${2:?Pfad zur SSH-Public-Key-Datei}"
id "$NUTZER" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$NUTZER"
# ausdruecklich NICHT in foil/postgres/adm/sudo/systemd-journal
for g in foil postgres adm sudo systemd-journal; do gpasswd -d "$NUTZER" "$g" >/dev/null 2>&1 || true; done
install -d -m 700 -o "$NUTZER" -g "$NUTZER" "/home/$NUTZER/.ssh"
install -m 600 -o "$NUTZER" -g "$NUTZER" "$SCHLUESSEL" "/home/$NUTZER/.ssh/authorized_keys"

# Daten- und Geheimnis-Dateien nur fuer foil
chmod 700 "$BASIS/server/data" "$BASIS/server/media" 2>/dev/null || true
chmod 600 "$BASIS/server/.env" "$BASIS/fed-schluessel.pem" 2>/dev/null || true

# Helfer: die EINZIGEN Dinge, die der Wartungsnutzer als root darf
cat > "$HELFER" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
  status)   systemctl --no-pager status 'foil-*' | head -200 ;;
  neustart) systemctl restart "foil-${2:?dienst}" ;;
  logs)     # Journal der foil-Dienste, E-Mail-Adressen und IPs maskiert (Logs koennen Personenbezug enthalten)
            journalctl -u 'foil-*' --since "${2:--1h}" --no-pager \
              | sed -E 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<mail>/g; s/\b([0-9]{1,3}\.){3}[0-9]{1,3}\b/<ip>/g' ;;
  health)   systemctl start foil-health.service && journalctl -u foil-health --since -2min --no-pager | tail -50 ;;
  updates)  apt-get update -q && apt-get -y -q upgrade ;;
  deploy-stand)  # nur ein freigegebener Git-Stand aus dem Repo des Betreibers
            cd /srv/pumpfoil && sudo -u foil git fetch -q && sudo -u foil git checkout -q "${2:?git-hash}" \
              && systemctl restart foil-node ;;
  *) echo "erlaubt: status | neustart <dienst> | logs [seit] | health | updates | deploy-stand <hash>"; exit 2 ;;
esac
EOF
chmod 755 "$HELFER"
echo "$NUTZER ALL=(root) NOPASSWD: $HELFER" > "$SUDOERS"
chmod 440 "$SUDOERS"
visudo -cf "$SUDOERS"
echo "Fernwartung fuer $NUTZER eingerichtet: ssh $NUTZER@<knoten> sudo pf-wartung status"
