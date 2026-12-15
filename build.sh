#!/usr/bin/env bash
# Builds every map of regions.json, the light world map and catalogue.json into OUTPUT_DIR.
#
# With each region map come its names file (places, streets, house numbers) for the offline search
# and its relief file (elevation) for the hillshade and the terrain tools.
#
# Requires `pmtiles` (https://github.com/protomaps/go-pmtiles/releases), `jq`, `curl`,
# and `python3` with `pip install -r requirements.txt`.
# A region whose "base" is "bdtopo" (IGN BD TOPO, France) also needs what sources/bdtopo.sh lists.
# Data: OpenStreetMap via the Protomaps daily build and the Geofabrik extracts,
# © OpenStreetMap contributors, ODbL; elevation from Terrain Tiles on AWS Open Data.
#
# Usage: build.sh OUTPUT_DIR BASE_URL [YYYYMMDD]
#   BASE_URL = where the files will be downloadable, e.g. https://github.com/OWNER/REPO/releases/download/TAG
#   YYYYMMDD = the Protomaps daily build to cut the maps from (the latest one without it)
#   REGIONS=fixtures.json      builds the regions of another file than regions.json
#   GEOFABRIK_DATE=YYMMDD      reads the OpenStreetMap extracts of that day instead of the latest ones
#   BDTOPO_EDITION=YYYY-MM-DD  reads that edition of BD TOPO instead of the latest one
#   KEEP_INPUTS=1              leaves the downloaded extracts and BD TOPO files in OUTPUT_DIR
#   BASE_ONLY=1                writes only each region's base map (OUTPUT_DIR/<id>.pmtiles): no names, relief, contours,
#                              world map or catalogue. Give the Protomaps date too (build-region.sh does) so nothing is looked up.
# The same inputs and the same tools give the same files, byte for byte: see "Reproducing a build" in the README.
set -euo pipefail

OUT="$1"
BASE_URL="$2"
BUILD="${3:-}"
WORLD_MAXZOOM=5
# The regions to build: regions.json beside this script, or the file named by REGIONS (the fixtures).
export REGIONS="${REGIONS:-$(dirname "$0")/regions.json}"
mkdir -p "$OUT"

# Without a date, take the most recent daily build: today's may not be published yet.
if [ -z "$BUILD" ]; then
  for days_ago in 0 1 2 3 4 5 6 7; do
    candidate="$(date -u -d "-${days_ago} day" +%Y%m%d)"
    if curl -sfI "https://build.protomaps.com/${candidate}.pmtiles" > /dev/null; then
      BUILD="$candidate"
      break
    fi
  done
  [ -n "$BUILD" ] || { echo "No Protomaps build found in the last 8 days" >&2; exit 1; }
fi
SOURCE="https://build.protomaps.com/${BUILD}.pmtiles"
echo "Protomaps build: $BUILD"

# The tools of this build, for the log and the release notes: another version of one of them
# (a compression library is enough) can give other bytes from the same inputs.
{
  pmtiles version | head -1
  jq --version
  python3 - << 'PYTHON'
import importlib.metadata, platform, sqlite3, zlib
print(f"python {platform.python_version()}, sqlite {sqlite3.sqlite_version}, zlib {zlib.ZLIB_RUNTIME_VERSION}")
for package in ("osmium", "pmtiles", "pillow", "numpy"):
    print(package, importlib.metadata.version(package))
PYTHON
  if command -v gdalinfo > /dev/null; then gdalinfo --version; fi
  if command -v tippecanoe > /dev/null; then tippecanoe --version 2>&1; fi
  if command -v "${JAVA:-java}" > /dev/null; then "${JAVA:-java}" -version 2>&1 | grep -i 'runtime environment' || true; fi
} > "$OUT/TOOLS"
cat "$OUT/TOOLS"

# One catalogue entry for a built file: id, name, file, size, checksum, bounding box, max zoom.
# A map that is not made from OpenStreetMap also carries its own credit line ("attribution").
entry() {
  local id="$1" name="$2" file="$3" maxzoom="$4" bbox="$5"
  jq -n --arg id "$id" --arg name "$name" --arg file "$file" --arg url "$BASE_URL/$file" \
    --argjson bytes "$(stat -c %s "$OUT/$file")" --arg sha256 "$(sha256sum "$OUT/$file" | cut -d' ' -f1)" \
    --argjson maxzoom "$maxzoom" --argjson bbox "$bbox" --arg credit "${CREDIT:-}" \
    '{id: $id, name: $name, file: $file, url: $url, bytes: $bytes, sha256: $sha256, bbox: $bbox, maxzoom: $maxzoom}
      + (if $credit != "" then {attribution: $credit} else {} end)'
}

: > "$OUT/regions.jsonl"
count=$(jq '.regions | length' "$REGIONS")
for i in $(seq 0 $((count - 1))); do
  region=$(jq ".regions[$i]" "$REGIONS")
  id=$(jq -r .id <<< "$region")
  name=$(jq -r .name <<< "$region")
  maxzoom=$(jq -r .maxzoom <<< "$region")
  jq '{type: "Polygon", coordinates: [.polygon]}' <<< "$region" > "$OUT/$id.geojson"
  bbox=$(jq -c '[(.polygon | map(.[0]) | min), (.polygon | map(.[1]) | min), (.polygon | map(.[0]) | max), (.polygon | map(.[1]) | max)]' <<< "$region")
  # The base map, from the source the region names in "base" (OpenStreetMap by default).
  case "$(jq -r '.base // "osm"' <<< "$region")" in
    osm)
      CREDIT=""
      pmtiles extract "$SOURCE" "$OUT/$id.pmtiles" --region="$OUT/$id.geojson" --maxzoom="$maxzoom"
      ;;
    bdtopo)
      CREDIT=$("$(dirname "$0")/sources/bdtopo.sh" "$OUT/$id.pmtiles" "$maxzoom" \
        "$(jq -r 'join(",")' <<< "$bbox")" "$(jq -r '.bdtopo' <<< "$region")")
      ;;
    *)
      echo "Region $id: unknown base \"$(jq -r .base <<< "$region")\"" >&2
      exit 1
      ;;
  esac
  rm "$OUT/$id.geojson"
  [ -z "${BASE_ONLY:-}" ] || continue

  # Names of the region, from the OpenStreetMap extracts listed in "osm" (shared between regions).
  names='null'
  if [ "$(jq '.osm // [] | length' <<< "$region")" -gt 0 ]; then
    mkdir -p "$OUT/pbf"
    pbf=()
    for extract in $(jq -r '.osm[]' <<< "$region"); do
      file="$OUT/pbf/$(basename "$extract").osm.pbf"
      # Geofabrik refused the GitHub runners for hours on 11/12/2026: the extracts of the French regions
      # (europe/france/<name>) are also on the OpenStreetMap France mirror, one file a day, names with "_".
      [ -f "$file" ] || curl -sSfL --retry 3 --retry-delay 10 --retry-all-errors -o "$file" "https://download.geofabrik.de/${extract}-${GEOFABRIK_DATE:-latest}.osm.pbf" \
        || curl -sSfL --retry 3 --retry-delay 10 --retry-all-errors -o "$file" "https://download.openstreetmap.fr/extracts/${extract//-/_}.osm.pbf"
      pbf+=("$file")
    done
    python3 "$(dirname "$0")/names.py" "$id" "$OUT/$id.names" "${pbf[@]}"
    names=$(jq -n --arg file "$id.names" --arg url "$BASE_URL/$id.names" \
      --argjson bytes "$(stat -c %s "$OUT/$id.names")" --arg sha256 "$(sha256sum "$OUT/$id.names" | cut -d' ' -f1)" \
      '{file: $file, url: $url, bytes: $bytes, sha256: $sha256}')
  fi

  # A region with an "elevation" key gets its relief from that source, and contour lines with it:
  # both are made from one grid (needs GDAL and tippecanoe). Without the key, nothing changes.
  contours='null'
  grid=()
  if [ "$(jq 'has("elevation")' <<< "$region")" = true ]; then
    grid=("$OUT/$id.grid.tif")
    python3 "$(dirname "$0")/elevation.py" "$id" "${grid[0]}"
    python3 "$(dirname "$0")/contours.py" "$id" "${grid[0]}" "$OUT/$id.contours.pmtiles"
    contours=$(jq -n --arg file "$id.contours.pmtiles" --arg url "$BASE_URL/$id.contours.pmtiles" \
      --argjson bytes "$(stat -c %s "$OUT/$id.contours.pmtiles")" \
      --arg sha256 "$(sha256sum "$OUT/$id.contours.pmtiles" | cut -d' ' -f1)" \
      '{file: $file, url: $url, bytes: $bytes, sha256: $sha256}')
  fi

  # Relief of the region: elevation tiles, about 25 m per pixel.
  python3 "$(dirname "$0")/relief.py" "$id" "$OUT/$id.relief.pmtiles" "${grid[@]}"
  rm -f "${grid[@]}"
  relief=$(jq -n --arg file "$id.relief.pmtiles" --arg url "$BASE_URL/$id.relief.pmtiles" \
    --argjson bytes "$(stat -c %s "$OUT/$id.relief.pmtiles")" \
    --arg sha256 "$(sha256sum "$OUT/$id.relief.pmtiles" | cut -d' ' -f1)" \
    '{file: $file, url: $url, bytes: $bytes, sha256: $sha256}')
  # "group", its place in the app's list of regions (countries or groups from the top), is copied as is.
  entry "$id" "$name" "$id.pmtiles" "$maxzoom" "$bbox" \
    | jq --argjson names "$names" --argjson relief "$relief" --argjson contours "$contours" \
      --argjson group "$(jq -c '.group // null' <<< "$region")" \
      '(if $names then . + {names: $names} else . end) + {relief: $relief}
        + (if $contours then {contours: $contours} else {} end)
        + (if $group then {group: $group} else {} end)' >> "$OUT/regions.jsonl"
done
[ -n "${KEEP_INPUTS:-}" ] || rm -rf "$OUT/pbf"
if [ -n "${BASE_ONLY:-}" ]; then rm "$OUT/regions.jsonl"; echo "base maps only"; exit 0; fi

CREDIT=""
pmtiles extract "$SOURCE" "$OUT/world.pmtiles" --bbox=-180,-85,180,85 --maxzoom="$WORLD_MAXZOOM"
world=$(entry world World world.pmtiles "$WORLD_MAXZOOM" '[-180,-85,180,85]')

jq -n --arg build "$BUILD" --slurpfile regions "$OUT/regions.jsonl" --argjson world "$world" \
  '{format: "ostie-map-catalogue", version: "1", build: $build,
    attribution: "© OpenStreetMap contributors, ODbL", regions: $regions, world: $world}' > "$OUT/catalogue.json"
rm "$OUT/regions.jsonl"
echo "$BUILD" > "$OUT/BUILD"
cat "$OUT/catalogue.json"
