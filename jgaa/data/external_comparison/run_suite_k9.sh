#!/bin/bash
# The archived K=9 screen runs on six logical cores; each solver uses one.
# Usage: ./run_suite_k9.sh   (from a fresh copy; requires CPUs 0..8)
set -euo pipefail
cd "$(dirname "$0")"
for row in '1 cp-int' '2 cp-bool' '3 cadical195' '4 kissat'; do
    set -- $row
    (for r in $(if [[ "$2" = cp-* || "$2" = cadical195 ]]; then seq 1 5; elif [ "$2" = kissat ]; then seq 1 2; else echo 1; fi); do
      taskset -c "$1" python3 run_trial_k9.py 9 "$2" "r$r" 600 > "logs/${2}_k9_r${r}.wrapper" 2>&1
    done) &
done
taskset -c 5 python3 run_genreg.py 9 r1 600 > logs/genreg_k9_r1.wrapper 2>&1 &
# First run the specialized solver five times during the screening runs.
(for r in 1 2 3 4 5; do taskset -c 0 python3 run_specialized.py 9 "parallel$r"; done) &
wait
# Then collect the principal isolated specialized timing.
for r in 1 2 3 4 5; do taskset -c 0 python3 run_specialized.py 9 "r$r"; done
./run_kissat_k9_extension.sh
python3 verify_all.py
