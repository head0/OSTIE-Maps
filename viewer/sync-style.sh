#!/usr/bin/env bash
# Copies the app's map style, its night colours and fonts into viewer/style, so the viewer and check_schema.py use
# exactly what the phone uses. Run it after the style changes in the app repository.
#
# Usage: viewer/sync-style.sh PATH_TO_OSTIE_REPOSITORY
set -euo pipefail
APP="$1"
DEST="$(dirname "$0")/style"
rm -rf "$DEST"
mkdir -p "$DEST"
cp "$APP/app/src/main/assets/map/style.json" "$DEST/style.json"
cp "$APP/app/src/main/assets/map/contours-layers.json" "$DEST/contours-layers.json"
cp "$APP/app/src/main/assets/map/night.json" "$DEST/night.json"
cp -r "$APP/app/src/main/assets/fonts" "$DEST/fonts"
git -C "$APP" log -1 --format='Copied from the OSTIE repository, commit %H (%cs).' -- app/src/main/assets > "$DEST/SOURCE"
cat "$DEST/SOURCE"
