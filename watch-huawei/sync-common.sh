#!/bin/sh
# common/ ist die Quelle (in Node getestet); DevEco baut nur, was im Projekt liegt.
# Die Watch-3/4-Fassung (wearable/) bekommt dazu Seite, Texte und app.js aus lite/ — beide
# Linien sind JS-FA mit derselben Oberflaeche, nur config.json und das SDK unterscheiden sich.
# Nach jeder Aenderung an common/ oder lite/.../pages|i18n: ./sync-common.sh
# test/kern.test.mjs prueft, dass die Kopien stimmen.
cd "$(dirname "$0")"
# Lite: build-profile.json5 ist nicht im Repo (Signatur, s. .gitignore) — aus der Vorlage anlegen, nie ueberschreiben
[ -f lite/build-profile.json5 ] || cp lite/build-profile.example.json5 lite/build-profile.json5
for p in lite wearable; do
  z="$p/entry/src/main/js/MainAbility"
  [ -d "$p/entry" ] || continue
  mkdir -p "$z/common"
  cp common/kern.js common/recorder.js common/konfig.js common/luecke.js common/maler.js common/autostart.js common/anzeige.js common/wahl.js "$z/common/"
  # lauf.js/seiten.js teilen wir mit Suunto: was die Lite-Buendel nicht brauchen, steht zwischen //[nicht-lite und
  # //nicht-lite] und bleibt hier weg (48-KB-Heap je Buendel, der Bau laesst selbst nichts weg)
  for f in lauf.js seiten.js; do sed '/^\/\/\[nicht-lite$/,/^\/\/nicht-lite\]$/d' "common/$f" > "$z/common/$f"; done
done
q=lite/entry/src/main/js/MainAbility; z=wearable/entry/src/main/js/MainAbility
mkdir -p "$z/pages/index" "$z/pages/aufnahme" "$z/i18n"
cp common/app-wearable.js "$z/app.js"; cp common/direkt.js "$z/common/"; cp $q/pages/index/* "$z/pages/index/"; cp $q/pages/aufnahme/* "$z/pages/aufnahme/"; cp $q/i18n/*.json "$z/i18n/"
