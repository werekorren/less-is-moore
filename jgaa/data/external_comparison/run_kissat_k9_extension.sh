#!/bin/bash
# Three additional K=9 Kissat screening trials, one solver per pinned CPU.
# Defaults reproduce the archived CPU assignments; pass alternatives if needed.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
cpus=("${1:-4}" "${2:-6}" "${3:-8}")
[[ "${cpus[0]}" != "${cpus[1]}" && "${cpus[0]}" != "${cpus[2]}" && "${cpus[1]}" != "${cpus[2]}" ]]
for r in 3 4 5; do
    if [[ -e "logs/kissat_k9_r${r}.jsonl" ]]; then
        echo "Refusing to overwrite archived trial r$r. Run in a fresh copy." >&2
        exit 1
    fi
done
pids=()
for r in 3 4 5; do
    taskset -c "${cpus[r-3]}" python3 run_trial_k9.py 9 kissat "r$r" 600 >"logs/kissat_k9_r${r}.wrapper" 2>&1 &
    pids+=("$!")
done
for pid in "${pids[@]}"; do wait "$pid"; done
