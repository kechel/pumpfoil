#!/bin/sh
# Baut alle drei Huawei-Linien (unsigniert) mit den HarmonyOS Command Line Tools fuer Linux —
# ohne DevEco. Vorher: Kern-Kopien abgleichen und die Node-Tests (inkl. ArkTS-Kern gegen JS-Kern).
#   CLT_HOME=/pfad/zu/command-line-tools ./build-all.sh      (Standard: ~/harmonyos/command-line-tools)
# Ergebnis: <linie>/entry/build/default/outputs/default/entry-default-unsigned.hap
# Signieren und Einreichen bleiben in DevEco bzw. AppGallery Connect (Zertifikate nicht im Repo).
set -e
cd "$(dirname "$0")"
CLT="${CLT_HOME:-$HOME/harmonyos/command-line-tools}"
[ -x "$CLT/bin/hvigorw" ] || { echo "hvigorw fehlt unter $CLT (CLT_HOME setzen)"; exit 1; }
export PATH="$CLT/bin:$CLT/tool/node/bin:$PATH"
export DEVECO_SDK_HOME="$CLT/sdk"
./sync-common.sh
node --test test/
for p in lite wearable arkts; do
  echo "=== $p"
  # Fehlt das Wear-Engine-SDK (nicht im Repo, README „SDK holen"), scheitert nur die JS-Linie.
  (cd "$p" && hvigorw assembleHap --mode module -p product=default --no-daemon) | grep -E "ERROR|Error Message|At File|BUILD" 
  ls -la "$p/entry/build/default/outputs/default/"*.hap
done
# Lite: die JerryScript-Engine uebersetzt JEDES Buendel (app.js, pages/index) in 48 KB Heap (gemessen
# am 08.10.2026: jerry --mem-stats meldet „Heap size = 49144"). Nicht die Dateigroesse zaehlt, sondern
# der Heap beim Uebersetzen — darueber scheitert der Snapshot und die Seite bleibt schwarz. Deshalb
# Recorder im app.js-Buendel, Zeichnen im Seiten-Buendel, und hier je Buendel die Heap-Spitze pruefen.
# Die Uhr laedt die Seite als JerryScript-Snapshot (.bc). Scheitert der Snapshot, warnt hvigor nur
# („Failed to convert … to a snapshot") und baut trotzdem — die Seite bleibt dann SCHWARZ (08.10.2026:
# ein Regex-Literal; JerryScript der Lite-Uhren kennt keine). Deshalb hier hart pruefen, Release und
# Debug. Nur lite/: die Watch-3/4-Linie (wearable/) laeuft auf einer vollen JS-Engine ohne Snapshot.
JB="$CLT/sdk/default/openharmony/js/build-tools/ace-loader/bin"
BC=$(mktemp)
# Nur RELEASE (13.11.2026, Jan: „warum ueberhaupt debug build?"): Simulator laeuft im Build-Modus release, damit er
# zeigt, was auf die Uhr geht. Der unminifizierte Debug-Bau sprengte die 48-KB-Grenzen schon bei ~100 Byte mehr.
for m in release; do
  (cd lite && hvigorw assembleHap --mode module -p product=default -p buildMode=$m --no-daemon) | grep -E "ERROR" || true
  # app.js und JEDE Seite (jede Seite ist ein eigenes Buendel mit eigenen Grenzen)
  for f in lite/entry/build/default/intermediates/loader_out_lite/default/js/MainAbility/app.js \
           lite/entry/build/default/intermediates/loader_out_lite/default/js/MainAbility/pages/*/*.js; do
    "$JB/jerry-snapshot" generate -o "$BC" "$f" >/dev/null 2>&1 \
      || { echo "FEHLER: lite ($m) $f laesst sich nicht als Snapshot bauen (Syntax wie Regex-Literal, oder Heap)"; rm -f "$BC"; exit 1; }
    H=$("$JB/jerry" --mem-stats --parse-only "$f" 2>&1 | sed -n 's/^  Peak allocated = \([0-9]*\) bytes/\1/p' | head -1)
    G=$(wc -c < "$f")
    echo "  lite $m $(basename "$f"): $G Byte (Grenze 49152), Heap-Spitze $H von 49144"
    # Zweite Grenze, vom Simulator gemeldet („app.js is bigger than 48 KB" = 49152): die Datei selbst.
    # Release (geht auf die Uhr) mit Luft bei 46000; Debug (nur Simulator, unminifiziert) bei 48800 (04.11.2026 von 48500
    # angehoben fuer das Gleiten der Datenseiten; die harte Grenze bleibt 49152).
    # Heap: der Snapshot scheiterte am 04.11. schon bei ~39900 Heap-Spitze (app.js debug), nicht erst bei 44000 — die
    # 44000 unten faengt also nicht alles; die eigentliche Pruefung ist jerry-snapshot oben.
    GR=46000; [ "$m" = debug ] && GR=48800
    [ "$G" -le "$GR" ] || { echo "FEHLER: $f ($m) ist $G Byte — ueber 49152 laedt die Uhr die Datei nicht (Grenze hier $GR)"; rm -f "$BC"; exit 1; }
    # 13.11.2026: Jans DevEco (Mac) ist STRENGER als jerry-snapshot hier: app.js mit Heap-Spitze 39216 (Text-Kuerzung)
    # lief hier durch, dort „Failed to convert the app.js file to a snapshot"; ohne die Kuerzung (39088) keine Warnung.
    # Darum harte Grenze 39100 je Buendel — mehr Code fuer Lite nur nach Zuschneiden (docs/TODO.md) + Jans Mac-Bau.
    [ "${H:-99999}" -le 39100 ] || { echo "FEHLER: $f Heap-Spitze $H > 39100 — auf Jans DevEco (Mac) scheiterte 39216 am Snapshot"; rm -f "$BC"; exit 1; }
    # 01.12.2026: index.js mit 39024 scheiterte auf dem Mac („Failed to convert the index.js file to a snapshot"), 38752
    # (26.11.) ging durch — die Grenze haengt also nicht nur an der Heap-Spitze. Fuer jede Seite darum 38760.
    case "$f" in */pages/*) [ "${H:-99999}" -le 38760 ] || { echo "FEHLER: $f Heap-Spitze $H > 38760 — eine Seite mit 39024 scheiterte auf Jans Mac"; rm -f "$BC"; exit 1; };; esac
  done
done
rm -f "$BC"
echo "Snapshot-Pruefung ok (lite, release)"
