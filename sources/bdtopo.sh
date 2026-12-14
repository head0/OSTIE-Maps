#!/usr/bin/env bash
# Builds the base map of one region from IGN BD TOPO (France), in the tile layers the app's
# style reads. Called by build.sh for the regions whose "base" is "bdtopo".
#
# Downloads the latest "tous thèmes" GeoPackage of the département from IGN's Géoplateforme
# (a few hundred MB, 2 to 3 GB once unpacked) and converts it with Planetiler and bdtopo.yml.
# BDTOPO_EDITION=YYYY-MM-DD takes that edition instead of the latest; KEEP_INPUTS=1 leaves the
# GeoPackage and Planetiler beside the output, in bdtopo-<ZONE>, where the next build finds them.
# IGN_CACHE=DIR (off by default) keeps the downloaded archive in DIR/bdtopo and takes it from there next time.
#
# The sea comes from OpenStreetMap's water polygons (900 MB for the world), downloaded beside the OSM
# extracts (pbf/) and kept there. WATER_ZIP=FILE uses that file instead.
# Requires `curl`, `7z` and Java 25 or later. Planetiler is downloaded if PLANETILER_JAR is not set.
# Data: © IGN, BD TOPO®, Licence Ouverte / Open Licence 2.0 (Etalab); sea © OpenStreetMap contributors, ODbL.
#
# Usage: sources/bdtopo.sh OUT.pmtiles MAXZOOM WEST,SOUTH,EAST,NORTH ZONE
#   ZONE = the département as IGN names it: D057 for Moselle, D013 for Bouches-du-Rhône.
# Prints the credit line of the data (with its date) on standard output; everything else on standard error.
set -euo pipefail

OUT="$(realpath -m "$1")"
MAXZOOM="$2"
BOUNDS="$3"
ZONE="$4"
HERE="$(cd "$(dirname "$0")" && pwd)"
PLANETILER_VERSION=0.11.2
PLANETILER_SHA256=ef972d7ce4688c182fe05399dbebc877cb23ea38467f91454f61c9d95fb32248
FEED="https://data.geopf.fr/telechargement/resource/BDTOPO"
WORK="$(dirname "$OUT")/bdtopo-$ZONE"
mkdir -p "$WORK"

{
  # The editions of the département, named ..._<ZONE>_<YYYY-MM-DD>: the last one is the latest.
  edition=$(curl -sSf "$FEED?zone=$ZONE&format=GPKG&pageSize=50" \
    | grep -o "BDTOPO_[0-9-]*_TOUSTHEMES_GPKG_LAMB93_${ZONE}_${BDTOPO_EDITION:-[0-9-]*}" | sort -t_ -k7 -u | tail -1 || true)
  [ -n "$edition" ] || { echo "No BD TOPO GeoPackage ${BDTOPO_EDITION:-} found for zone $ZONE at $FEED" >&2; exit 1; }
  date="${edition##*_}"
  archive=$(curl -sSf "$FEED/$edition" | grep -o 'https://[^"]*\.7z' | sort -u)
  [ "$(wc -l <<< "$archive")" -eq 1 ] || { echo "Expected one archive for $edition, found: $archive" >&2; exit 1; }
  echo "BD TOPO: $archive"

  gpkg="$WORK/$edition.gpkg"
  if [ ! -f "$gpkg" ]; then
    sevenzip="$WORK/$edition.7z"
    if [ -n "${IGN_CACHE:-}" ]; then
      mkdir -p "$IGN_CACHE/bdtopo"
      sevenzip="$IGN_CACHE/bdtopo/$edition.7z"
    fi
    # A kept archive is whole if it has the size the server announced when it was downloaded (.size).
    if [ -z "${IGN_CACHE:-}" ] || [ "$(stat -c %s "$sevenzip" 2> /dev/null || true)" != "$(cat "$sevenzip.size" 2> /dev/null || echo none)" ]; then
      # curl fails on a transfer shorter than announced; the archive takes its name only after that.
      curl -sSfL --retry 3 -D "$WORK/headers" -o "$sevenzip.part" "$archive"
      announced=$(grep -i '^content-length:' "$WORK/headers" | tail -1 | tr -dc '0-9')
      [ -z "$announced" ] || [ "$(stat -c %s "$sevenzip.part")" = "$announced" ] || { echo "Archive not whole: $sevenzip.part" >&2; exit 1; }
      stat -c %s "$sevenzip.part" > "$sevenzip.size"
      mv "$sevenzip.part" "$sevenzip"
      rm "$WORK/headers"
    fi
    7z e -y -bd -o"$WORK/unpacked" "$sevenzip" '*.gpkg' -r > /dev/null
    mv "$WORK"/unpacked/*.gpkg "$gpkg"
    rm -r "$WORK/unpacked"
    [ -n "${IGN_CACHE:-}" ] || rm "$sevenzip"
  fi

  jar="${PLANETILER_JAR:-$WORK/planetiler-$PLANETILER_VERSION.jar}"
  [ -f "$jar" ] || curl -sSfL -o "$jar" \
    "https://github.com/onthegomap/planetiler/releases/download/v$PLANETILER_VERSION/planetiler.jar"
  # The release file can be replaced under the same version number: the build takes this one only.
  echo "$PLANETILER_SHA256  $jar" | sha256sum -c --quiet

  # shortcut: never refreshed once downloaded; delete the file to take today's coastline.
  water="$(realpath -m "${WATER_ZIP:-$(dirname "$OUT")/pbf/water-polygons-split-4326.zip}")"
  if [ ! -f "$water" ]; then
    mkdir -p "$(dirname "$water")"
    # curl fails on a transfer shorter than announced; the file takes its name only after that.
    curl -sSfL --retry 3 -o "$water.part" https://osmdata.openstreetmap.de/download/water-polygons-split-4326.zip
    mv "$water.part" "$water"
  fi

  # The mapping is copied next to the data so Planetiler's working files stay out of the repository.
  cp "$HERE/bdtopo.yml" "$WORK/bdtopo.yml"
  (cd "$WORK" && "${JAVA:-java}" -Djava.util.logging.config.file="$HERE/logging.properties" -jar "$jar" bdtopo.yml \
    --bdtopo="$gpkg" --water="$water" --bounds="$BOUNDS" --minzoom=0 --maxzoom="$MAXZOOM" \
    --output="$OUT" --force --tmpdir="$WORK/tmp")
  [ -n "${KEEP_INPUTS:-}" ] || rm -rf "$WORK"
} >&2

echo "© IGN, BD TOPO® $date, Licence Ouverte 2.0; sea © OpenStreetMap contributors, ODbL"
