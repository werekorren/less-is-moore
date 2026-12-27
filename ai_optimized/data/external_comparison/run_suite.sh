#!/bin/bash
set -e
cd "$(dirname "$0")"
for r in 1 2 3 4 5; do
  for k in 7 8; do
    if ((r%2)); then solvers=(specialized cp-int cadical195 cp-bool kissat); else solvers=(kissat cp-bool cadical195 cp-int specialized); fi
    for s in "${solvers[@]}"; do
        if [ "$s" = specialized ]; then python3 run_specialized.py "$k" "r$r"; else python3 run_trial.py "$k" "$s" "r$r" 60; fi
    done
  done
done
