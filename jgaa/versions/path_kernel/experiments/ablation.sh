#!/usr/bin/env bash
# Historical snapshots for reproducibility. Use the complete root solver for production.
set -euo pipefail
cd "$(dirname "$0")"
K=${K:-9}
THREADS=${THREADS:-4}
TARGET=${TARGET:-768}
CHECK=${CHECK:-1}
mkdir -p results
common="-std=c11 -O3 -march=native -flto -fopenmp -DNDEBUG -DK=$K -DMOORE_CHECK_LEVEL=$CHECK"
run() {
  local stage=$1 name=$2
  shift 2
  "${CC:-cc}" $common -I. "$@" main.c "stages/$stage.c" -lm -o "results/$name"
  "results/$name" "$THREADS" "$TARGET" > "results/$name.log" 2>&1
  echo "$name"; grep -E '^nodes=|^Wall time|^No graph found' "results/$name.log"
}
p=(-DPATH_COVERAGE=1 -DPATH_MIN_DEGREE=4)
run 00_legacy legacy
run 01_coverage coverage "${p[@]}"
run 02_unique unique "${p[@]}"
run 03_hall_pairs singleton_hall "${p[@]}" -DPATH_PAIRS=0
run 03_hall_pairs pair_hall "${p[@]}" -DPATH_PAIRS=1
run 04_fullhall full_hall "${p[@]}" -DPATH_PAIRS=0 -DPATH_FULL_HALL=1
p+=(-DPATH_PAIRS=1 -DPATH_FULL_HALL=0 -DPATH_ROW_HALL=1)
run 05_rowhall rowhall "${p[@]}"
p+=(-DPATH_DUAL=1)
run 06_dual dual "${p[@]}"
p+=(-DPATH_BRANCHING=1)
run 07_incidence incidence "${p[@]}"
run 08_impact impact "${p[@]}"
p+=(-DFAST_BLOCK_MATCH=1)
run 09_fastmatch fastmatch "${p[@]}"
p+=(-DFAST_DIRTY=1)
run 10_dirty dirty "${p[@]}"
run 11_skip skip "${p[@]}" -DSKIP_DEAD_CELL=1
run 12_conflict last_conflict "${p[@]}" -DCONFLICT_BONUS=16
