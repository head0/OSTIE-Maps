#!/usr/bin/env bash
# Builds one region whole on the workshop PC (inside WSL), with the same build.sh as the "Build one region"
# workflow, and measures it. Publishes nothing. Set up: OSTIE2 docs/WORKSHOP.md.
#
# Usage: build-region.sh REGION_ID          (FILE=regions-trial.json for a region being tried)
#   OSTIE_HOME  (~/ostie)                   venv/, work folders, logs
#   OSTIE_DATA  (/mnt/h/OSTIE-data)         downloads/ (OSM extracts, and IGN's files in downloads/ign, kept),
#                                           out/REGION_ID/ (results). IGN's files are kept while KEEP_MIN (300) GB
#                                           stay free there; below that nothing is added and nothing is deleted.
# Exit code 0 only if the build and its checks (pmtiles verify, check.py contours) passed; the work folder
# (OSTIE_HOME/work-REGION_ID) is deleted only then.
#
# BASE_ONLY=1 rebuilds only REGION_ID.pmtiles of a region already built in out/REGION_ID/ (to take a change of the
# mapping file, for example): names, relief and contours do not depend on the base map and stay byte for byte.
# It reads the BD TOPO edition the catalogue names, builds aside, runs the usual checks on the whole set (the new map
# and the old files), and only then puts the new map in place. The map, catalogue.json's line for it and the old logs
# it replaces are moved to out/_before-base-only/REGION_ID (nothing is deleted). Fails if the region is not built yet.
set -u
REGION=${1:?usage: build-region.sh REGION_ID}
case "$REGION" in *[!a-z0-9-]*) echo "bad region id: $REGION" >&2; exit 1 ;; esac
MAPS=$(dirname "$(readlink -f "$0")")
HOME_DIR=${OSTIE_HOME:-$HOME/ostie}
DATA=${OSTIE_DATA:-/mnt/h/OSTIE-data}
export PATH=$HOME_DIR/venv/bin:/usr/local/bin:/usr/bin:/bin
cd "$HOME_DIR" || exit 1
W=work-$REGION
OUT=$DATA/out/$REGION
export REGIONS=$HOME_DIR/one-$REGION.json KEEP_INPUTS=1
DATE=
if [ -n "${BASE_ONLY:-}" ]; then
  export BASE_ONLY
  for f in "$REGION.pmtiles" catalogue.json BUILD; do
    [ -f "$OUT/$f" ] || { echo "BASE_ONLY: $OUT/$f is missing: build $REGION whole first" >&2; exit 1; }
  done
  DATE=$(cat "$OUT/BUILD")
  # The data the published map was made from: the BD TOPO edition its credit line names.
  edition=$(jq -r --arg id "$REGION" '.regions[] | select(.id == $id) | .attribution // ""' "$OUT/catalogue.json" | grep -o '[0-9]\{4\}-[0-9]\{2\}-[0-9]\{2\}' || true)
  [ -z "$edition" ] || export BDTOPO_EDITION=$edition
  echo "BASE_ONLY: BD TOPO edition ${edition:-none (not a BD TOPO map)}, Protomaps build $DATE"
  # The sea file is never refreshed once downloaded: one newer than the map changes the coast.
  [ ! "$DATA/downloads/water-polygons-split-4326.zip" -nt "$OUT/$REGION.pmtiles" ] || echo "WARNING: the sea file is newer than the map it replaces: the coast may change"
fi
jq --arg id "$REGION" '{regions: [.regions[] | select(.id == $id)]}' "$MAPS/${FILE:-regions.json}" > "$REGIONS"
test "$(jq '.regions | length' "$REGIONS")" = 1 || { echo "no region $REGION in ${FILE:-regions.json}" >&2; exit 1; }
if [ "$(df --output=avail -BG "$DATA" | tail -1 | tr -dc 0-9)" -ge "${KEEP_MIN:-300}" ]; then
  export IGN_CACHE=$DATA/downloads/ign
else
  unset IGN_CACHE
  echo "less than ${KEEP_MIN:-300} GB free on $DATA: IGN's downloads are not kept this time"
fi
rm -rf "./work-${REGION:?}"
mkdir "$W" && mkdir -p "$DATA/downloads" "$OUT" && ln -s "$DATA/downloads" "$W/pbf" || exit 1
start_disk=$(df --output=used -BM / | tail -1 | tr -d ' M')
(while true; do
  step=$(pgrep -af 'planetiler|7z |elevation.py|contours.py|relief.py|names.py|pmtiles extract' | grep -v '^[0-9]* grep ' | grep -o 'planetiler\|7z\|elevation.py\|contours.py\|relief.py\|names.py\|pmtiles extract' | sort -u | paste -sd+ - | tr ' ' '_')
  echo "$(date +%s) $(df --output=used -BM / | tail -1 | tr -d ' M') 0 $(free -m | awk '/Mem:/ {print $3}') ${step:-other}"
  sleep 20
done) > "usage-$REGION.log" &
MON=$!
/usr/bin/time -v -o "time-$REGION.log" "$MAPS/build.sh" "$W" https://example.org/maps $DATE > "build-$REGION.log" 2>&1
rc=$?
kill $MON
{
  echo "exit code $rc, disk used at start ${start_disk} MB, maps $(git -C "$MAPS" log -1 --format=%h)"
  grep -E 'Elapsed|Maximum resident' "time-$REGION.log"
  awk '{ if (!($5 in first)) { first[$5]=$1; order[++n]=$5 } last[$5]=$1; if ($2>d[$5]) d[$5]=$2; if ($4>m[$5]) m[$5]=$4; if ($2>D) D=$2; if ($4>M) M=$4 }
    END { for (i=1;i<=n;i++) printf "%-24s %6.1f min  disk %d MB  mem %d MB\n", order[i], (last[order[i]]-first[order[i]])/60, d[order[i]], m[order[i]]; print "peak disk", D, "MB, peak mem", M, "MB" }' "usage-$REGION.log"
} > "figures-$REGION.txt"
cat "figures-$REGION.txt"
: > "checks-$REGION.txt"
SET=$OUT
if [ $rc = 0 ] && [ -n "${BASE_ONLY:-}" ]; then
  # The set the checks see: the files in place, and the new map instead of the old one. Links only.
  SET=$W/set
  mkdir "$SET" && for f in "$OUT"/*.pmtiles "$OUT"/*.names; do ln -s "$f" "$SET/"; done \
    && ln -sf "$(readlink -f "$W/$REGION.pmtiles")" "$SET/$REGION.pmtiles" || rc=1
elif [ $rc = 0 ]; then
  cp -L "$W"/*.pmtiles "$W"/*.names "$W"/catalogue.json "$W"/BUILD "$W"/TOOLS "$OUT/" || rc=1
fi
if [ $rc = 0 ]; then
  {
    for f in "$SET"/*.pmtiles; do pmtiles verify "$f" 2>&1 || echo "FAILED: verify $f"; done
    if [ -f "$SET/$REGION.contours.pmtiles" ]; then
      python3 "$MAPS/check.py" contours "$SET/$REGION.contours.pmtiles" 5 || echo "FAILED: check.py contours"
    fi
    # Reported, not blocking: a small region can lack a kind of place (places-region on Luxembourg).
    schema=$(python3 "$MAPS/check_schema.py" "$SET/$REGION.pmtiles" --may-be-empty water-names,highways,highways-casing,highway-links,highway-links-casing,places-country 2>&1); status=$?
    echo "$schema" | tail -5
    # Blocking when only the base map is replaced (a crash or a layer the style would draw nothing for): the old map stays.
    [ -z "${BASE_ONLY:-}" ] || [ $status = 0 ] || echo "FAILED: check_schema.py"
  } > "checks-$REGION.txt" 2>&1
  cat "checks-$REGION.txt"
  if grep -q '^FAILED: verify\|^FAILED: check.py\|^FAILED: check_schema.py' "checks-$REGION.txt"; then rc=1; fi
fi
if [ -n "${BASE_ONLY:-}" ]; then
  [ $rc = 0 ] || { echo "FAILED: $REGION (work folder $HOME_DIR/$W kept, $OUT untouched)"; exit "$rc"; }
  # Checks passed: the old map and its logs are moved aside, never deleted; the new files are copied beside the old
  # ones first, then renamed over them.
  PREV=$DATA/out/_before-base-only/$REGION
  [ ! -e "$PREV" ] || PREV=$PREV-$(date +%Y%m%d%H%M%S)
  mkdir -p "$PREV" || exit 1
  for f in checks figures usage build; do cp -p "$OUT/$f-$REGION".* "$PREV/" 2>/dev/null; done
  cp -p "$OUT/catalogue.json" "$PREV/"
  cp -L "$W/$REGION.pmtiles" "$OUT/.$REGION.pmtiles.new" && cp "$W/TOOLS" "$OUT/TOOLS-base-only" || exit 1
  mv "$OUT/$REGION.pmtiles" "$PREV/" && mv "$OUT/.$REGION.pmtiles.new" "$OUT/$REGION.pmtiles" || exit 1
  jq --arg id "$REGION" --argjson bytes "$(stat -c %s "$OUT/$REGION.pmtiles")" --arg sha "$(sha256sum "$OUT/$REGION.pmtiles" | cut -d' ' -f1)" \
    '(.regions[] | select(.id == $id)) |= (.bytes = $bytes | .sha256 = $sha)' "$PREV/catalogue.json" > "$OUT/.catalogue.json.new" \
    && mv "$OUT/.catalogue.json.new" "$OUT/catalogue.json" || exit 1
  echo "old map and logs moved to $PREV"
fi
cp "figures-$REGION.txt" "checks-$REGION.txt" "usage-$REGION.log" "build-$REGION.log" "$OUT/"
[ $rc = 0 ] || { echo "FAILED: $REGION (work folder $HOME_DIR/$W kept)"; exit "$rc"; }
rm -rf "./work-${REGION:?}"
echo "done: $OUT"
