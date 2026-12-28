#!/usr/bin/env bash
# Run in a freshly prepared directory with no archived JSON records in logs/.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
if compgen -G 'logs/*.json' >/dev/null; then
    echo 'Move archived logs aside before rerun; refusing to overwrite evidence.' >&2; exit 2
fi
read -r -a CPUS <<< "$(python3 -c 'import os; print(*sorted(os.sched_getaffinity(0)))')"
if [ "${#CPUS[@]}" -lt 2 ]; then echo 'At least two allowed logical CPUs are needed.' >&2; exit 2; fi
if [ "${1:-}" = --full ] && [ "${#CPUS[@]}" -lt 5 ]; then
    echo 'The full concurrent reproduction requires at least five allowed logical CPUs.' >&2; exit 2
fi
trial(){ python3 run_trial.py "$@"; }
for k in 7 8; do
  for r in 1 2 3 4 5; do
    if ((r%2)); then order=(MooreSearch girthDiamGen); else order=(girthDiamGen MooreSearch); fi
    for s in "${order[@]}"; do trial "$s" "$k" "matched60_r$r" --seconds 60 --cpu "${CPUS[0]}" --protocol isolated; done
  done
done
# Degree 9: concurrent single-core decision screens, five repeats.
# On --full, degree 10 also starts alongside the initial screen, as in the archive.
if [ "${1:-}" = --full ]; then
  trial MooreSearch 10 screen600_r1 --seconds 600 --cpu "${CPUS[2]}" --protocol concurrent-screen & mpid=$!
  (
    trial girthDiamGen 10 screen600_r1 --seconds 600 --cpu "${CPUS[3]}" --protocol concurrent-screen
    trial girthDiamGen 10 boundedP20_screen600_r1 --seconds 600 --cpu "${CPUS[4]}" --protocol concurrent-sensitivity --partial 20
  ) & gpid=$!
fi
for r in 1 2 3 4 5; do
  trial MooreSearch 9 "screen600_r$r" --seconds 600 --cpu "${CPUS[0]}" --protocol concurrent-screen & p1=$!
  trial girthDiamGen 9 "screen600_r$r" --seconds 600 --cpu "${CPUS[1]}" --protocol concurrent-screen & p2=$!
  wait "$p1"; wait "$p2"
done
if [ "${1:-}" = --full ]; then
  wait "$mpid"; wait "$gpid"
  # Deliberately separate sensitivity run: requires at least 6 GiB free memory.
  # Do not run --full on a machine without adequate RAM.
  trial girthDiamGen 10 fullP_highmem600_r1 --seconds 600 --cpu "${CPUS[4]}" --protocol memory-sensitivity --memory-mib 6144
fi
# Additional paired isolated degree-9 trials (after long screens have ended).
for r in 1 2 3 4 5; do
  if ((r%2)); then order=(MooreSearch girthDiamGen); else order=(girthDiamGen MooreSearch); fi
  for s in "${order[@]}"; do trial "$s" 9 "matched600_r$r" --seconds 600 --cpu "${CPUS[0]}" --protocol isolated; done
done
if [ "${1:-}" = --full ]; then python3 verify_results.py; else python3 verify_results.py --allow-incomplete; fi
