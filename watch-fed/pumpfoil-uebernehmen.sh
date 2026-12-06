#!/usr/bin/env bash
# Pumpfoil-Aenderungen (watch/) in die Federation-Uhren-App (watch-fed/) uebernehmen — NUR in diese Richtung.
#
# HARTE REGEL (wie bei der Tanz-App, Jan 21.10.2026): Code fliesst nur Pumpfoil -> Fed, NIE umgekehrt. Dieses Skript
# schreibt ausschliesslich unter watch-fed/ und bricht ab, wenn danach irgendetwas unter watch/
# veraendert ist.
#
# Ablauf: PUMPFOIL_STAND = letzter uebernommener Commit von watch/. Alle Aenderungen an watch/ seit
# dort werden per 3-Wege-Merge auf watch-fed/ gespielt. Konflikte entstehen nur an den FED-Stellen
# (App-ID, Name, Kopplung, Heimat-Adresse, Startbild) — dort gilt immer die Fed-Seite. Danach von Hand
# pruefen, bauen (-r), committen; der neue Stand steht dann in PUMPFOIL_STAND.
#
#   watch-fed/pumpfoil-uebernehmen.sh          # zeigt, was kaeme (Trockenlauf)
#   watch-fed/pumpfoil-uebernehmen.sh --los    # spielt es ein
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
STAND_DATEI=watch-fed/PUMPFOIL_STAND
STAND=$(tr -d '[:space:]' < "$STAND_DATEI")
ZIEL=$(git rev-parse --short HEAD)

if ! git diff --quiet -- watch/ || ! git diff --cached --quiet -- watch/; then
  echo "ABBRUCH: watch/ hat lokale Aenderungen — die gehoeren nicht zu einer Fed-Uebernahme." >&2; exit 1
fi
echo "Pumpfoil-Commits seit $STAND:"
git log --oneline "$STAND..HEAD" -- watch/ | sed 's/^/  /'
if [ -z "$(git log --oneline "$STAND..HEAD" -- watch/)" ]; then echo "  (keine) — nichts zu tun."; exit 0; fi
[ "${1:-}" = "--los" ] || { echo; echo "Trockenlauf. Mit --los einspielen."; exit 0; }

# Ausgeschlossen: Dateien, die die Federation-Uhren-App bewusst NICHT hat bzw. eigene Fassung fuehrt.
git diff --binary "$STAND" HEAD --relative=watch -- watch/ \
  ':(exclude)watch/bin' ':(exclude)watch/manifest.xml' ':(exclude)watch/README.md' ':(exclude)watch/build-all.sh' \
  | git apply -3 --directory=watch-fed --whitespace=nowarn || true

if ! git diff --quiet -- watch/ || ! git diff --cached --quiet -- watch/; then
  echo "ABBRUCH: watch/ wurde veraendert — das darf nie passieren. Bitte 'git checkout -- watch/'." >&2; exit 1
fi
echo "$ZIEL" > "$STAND_DATEI"
echo
echo "Eingespielt bis $ZIEL. Konflikte (<<<<<<<) jetzt aufloesen — an FED-Stellen gilt die Fed-Seite:"
git diff --name-only --diff-filter=U -- watch-fed/ | sed 's/^/  KONFLIKT /' || true
grep -rln '^<<<<<<< ' watch-fed/ 2>/dev/null | sed 's/^/  KONFLIKT /' || true
