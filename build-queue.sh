#!/usr/bin/env bash
# Builds several regions of regions-trial.json one after the other (build-region.sh), for days if need be.
# A region that fails is noted and the next one starts: nothing is retried. Stops before a region if a disk
# is too full. Results in $OSTIE_HOME/queue-status.txt, one line per event.
#
# Usage: [FILE=regions-trial.json] [BASE_ONLY=1] build-queue.sh REGION_ID...
#   BASE_ONLY=1 rebuilds only the base map of each region already built (see build-region.sh).
set -u
MAPS=$(dirname "$(readlink -f "$0")")
HOME_DIR=${OSTIE_HOME:-$HOME/ostie}
DATA=${OSTIE_DATA:-/mnt/h/OSTIE-data}
export FILE=${FILE:-regions-trial.json}
# GB that must be free before a region starts. /mnt/d holds WSL's disk file (the real limit: it grows);
# the largest region built so far used 76 GB of work space.
D_MIN=${D_MIN:-100}
H_MIN=${H_MIN:-20}
free_gb() { df --output=avail -BG "$1" | tail -1 | tr -dc 0-9; }
for id in "$@"; do
  for check in "/mnt/d $D_MIN" "$HOME_DIR $D_MIN" "$DATA $H_MIN"; do
    read -r path need <<< "$check"
    if [ "$(free_gb "$path")" -lt "$need" ]; then
      echo "$(date '+%F %T') STOPPED before $id: less than $need GB free on $path" | tee -a "$HOME_DIR/queue-status.txt"
      exit 1
    fi
  done
  echo "$(date '+%F %T') start $id${BASE_ONLY:+ (base map only)}" | tee -a "$HOME_DIR/queue-status.txt"
  if "$MAPS/build-region.sh" "$id"; then result=ok; else result=FAILED; fi
  echo "$(date '+%F %T') $result $id" | tee -a "$HOME_DIR/queue-status.txt"
done
echo "$(date '+%F %T') QUEUE END" | tee -a "$HOME_DIR/queue-status.txt"
