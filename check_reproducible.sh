#!/usr/bin/env bash
# Builds the fixtures twice from the same inputs and fails if any file differs between the two builds.
#
# The fixtures (fixtures.json) go through every product of build.sh: a map cut from the Protomaps
# build, a map made from BD TOPO, a names file, a relief file from the Terrain Tiles, a relief file
# and a contours file from an elevation grid, the world map and the catalogue.
#
# The first build stays in OUTPUT_DIR, for the other checks. The second one is made later, in
# another folder, from another working directory and in another time zone, then removed.
# Needs what build.sh needs for these regions (README, "Build locally").
#
# Usage: check_reproducible.sh OUTPUT_DIR [YYYYMMDD]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(realpath -m "$1")"
SECOND="$OUT-built-again"
URL=https://example.org/fixture
export REGIONS="${REGIONS:-$HERE/fixtures.json}"

# Files that may differ between two builds, each for a reason written in the README
# ("Reproducing a build"). None today: add a name here only with its reason there.
# (The catalogue holds the checksum of every file: it then differs too and must be listed.)
ALLOWED=()

rm -rf "$SECOND"
mkdir -p "$SECOND"
# The log of the first build goes to standard error: standard output holds the report only.
KEEP_INPUTS=1 "$HERE/build.sh" "$OUT" "$URL" ${2:+"$2"} >&2

# The inputs whose address carries no date (OpenStreetMap extracts, BD TOPO) are handed over to
# the second build: "the same inputs" must not depend on what was published in between.
for inputs in "$OUT"/pbf "$OUT"/bdtopo-*; do
  [ ! -e "$inputs" ] || mv "$inputs" "$SECOND/"
done
(cd "$SECOND" && TZ=Pacific/Kiritimati "$HERE/build.sh" . "$URL" "$(cat "$OUT/BUILD")" > build.log 2>&1) \
  || { tail -50 "$SECOND/build.log" >&2; exit 1; }

echo
echo "| File | SHA-256, first build | Second build |"
echo "| --- | --- | --- |"
failed=0
for file in $( (cd "$OUT" && ls; cd "$SECOND" && ls) | grep -vx build.log | sort -u); do
  first=$(sha256sum "$OUT/$file" 2> /dev/null | cut -d' ' -f1 || true)
  second=$(sha256sum "$SECOND/$file" 2> /dev/null | cut -d' ' -f1 || true)
  if [ -n "$first" ] && [ "$first" = "$second" ]; then
    echo "| \`$file\` | \`$first\` | same |"
  elif printf '%s\n' "${ALLOWED[@]}" | grep -qxF "$file"; then
    echo "| \`$file\` | \`$first\` | \`$second\` (allowed to differ) |"
  else
    echo "| \`$file\` | \`${first:-missing}\` | \`${second:-missing}\` **differs** |"
    failed=1
  fi
done

if [ "$failed" = 1 ]; then
  echo
  echo "The two builds differ. The second one is kept in $SECOND; see where with:"
  echo "  cmp -l FIRST SECOND | head     (the bytes)"
  echo "  pmtiles show FILE --metadata   (the metadata of a map file)"
  exit 1
fi
rm -rf "$SECOND"
echo
echo "Two builds from the same inputs: the same files, byte for byte."
