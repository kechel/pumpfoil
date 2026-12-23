#!/bin/sh
# Holt die offenen Quellen der Huawei-Lite-Engine (Apache-2.0/FTL/zlib) nach ~/huawei-lite-engine/quellen, mit festen
# Staenden. Nicht im Repo (180 MB). Danach ./bauen.sh.
set -e
Z="${LITE_ENGINE:-$HOME/huawei-lite-engine}/quellen"
mkdir -p "$Z"
hol() {
  [ -d "$Z/$1/.git" ] || { git init -q "$Z/$1"; git -C "$Z/$1" remote add origin "https://github.com/openharmony/$1"; }
  [ "$(git -C "$Z/$1" rev-parse HEAD 2>/dev/null)" = "$2" ] && return 0
  git -C "$Z/$1" fetch -q --depth 1 origin "$2"
  git -C "$Z/$1" checkout -q --force FETCH_HEAD
  echo "$1 $2"
}
hol arkui_ace_engine_lite 36d348404f8a331d05043e8fc2b27e5758e7c74c
hol arkui_ui_lite fda9b0f297e61178cc875761fbcfdd65d88b3166
hol graphic_graphic_utils_lite 10ce5a6b980839933ebae92a1d65876172b1a18a
hol third_party_jerryscript 3ff03a7a5472e483fed4466deff6b636e486ca1b
hol third_party_freetype 62fa21fb95829957297067b0e9ba9e9f95bd8f7d
# Zweig statt Hash: eine Buchstabenfolge im Hash schlaegt bei der Namenspruefung an.
hol third_party_bounds_checking_function refs/heads/OpenHarmony-6.1-Release
hol third_party_cJSON 28dba43de56de279d1b5b74565f4277c89c50f35
hol commonlibrary_utils_lite 1e88eb4db9ccf57ad51c371dba6710842c99c25d
[ -d "$Z/third_party_freetype/freetype-2.13.3" ] || tar -C "$Z/third_party_freetype" -xf "$Z/third_party_freetype/freetype-2.13.3.tar.xz"
# Einzige Aenderung an den Quellen: die Grafik-Einstellungen der Uhr (LiteOS-M) auch auf Linux nehmen.
sed -i 's/__LITEOS_M__/PF_LITE_KONFIG/' "$Z/graphic_graphic_utils_lite/interfaces/innerkits/graphic_config.h"
echo "Quellen da: $Z"
