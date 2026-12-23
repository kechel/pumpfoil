#!/bin/sh
# Alle Bedien-Szenarien (skripte/) auf vier Displays mit dem gebauten Lite-Buendel; vor jeder Einreichung, nach ../build-all.sh.
#   ./pruefen.sh [ausgabeordner]     Rueckgabe 1 = etwas ist durchgefallen. Bilder und Protokolle liegen im Ausgabeordner.
cd "$(dirname "$0")"; HIER=$(pwd)
EMU="${LITE_ENGINE:-$HOME/huawei-lite-engine}/bau32/lite-emu"
B="$HIER/../lite/entry/build/default/intermediates/loader_out_lite/default/js/MainAbility"
AUS="${1:-$(mktemp -d)}"; mkdir -p "$AUS"; cd "$AUS" || exit 1; rm -f ./*.ergebnis
lauf() { # name schirm form skript…  (mehrere Skripte = Neustarts mit denselben Dateien)
  n="$1-$2-$3"; s=$2; f=$3; w=${s%x*}; h=${s#*x}; shift 3; d=$(mktemp -d); ok=ok
  for x in "$@"; do
    sed "s/%N/$n/g; s/%MX/$((w/2))/g; s/%KY/$((h/2))/g; s/%KK/$((h/2-50))/g; s/%OY/$((h/2-190))/g" "$HIER/skripte/$x.txt" > "$d.$x"
    timeout 100 "$EMU" "$B" --bc --schirm "$s" --"$f" --daten "$d" --skript "$d.$x" > "$n.$x.log" 2>&1 || ok="DURCHGEFALLEN ($x): $(grep -E 'FEHLER|LIMIT|HEAP' "$n.$x.log" | head -2 | cut -c1-120 | tr '\n' ' ')"
  done
  echo "$n: $ok" | tee "$n.ergebnis"
}
for s in "466x466 rund" "390x390 rund" "408x480 eckig" "280x456 eckig"; do
  set -- $s
  lauf krone "$1" "$2" krone & lauf stopp "$1" "$2" stopp & lauf konfig "$1" "$2" konfig-1 konfig-2 & lauf wechsel "$1" "$2" wechsel &
done
lauf signatur 466x466 rund signatur &
wait
grep -q DURCHGEFALLEN ./*.ergebnis && { echo "FEHLGESCHLAGEN, Protokolle: $AUS"; exit 1; }
echo "alle $(ls ./*.ergebnis | wc -l) Szenarien bestanden — $AUS"
