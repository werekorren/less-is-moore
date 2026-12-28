#!/usr/bin/env bash
# Archived material is not modified; optional argument writes the regenerated CSV to a caller-supplied path.
set -euo pipefail
cd "$(dirname "$0")"
sha256sum --quiet -c SHA256SUMS
echo "PASS archive file hashes"
if [ "$#" -gt 1 ]; then echo "Usage: $0 [summary-output.csv]" >&2; exit 2; fi
if [ "$#" -eq 1 ]; then
    out="$1"
    if [ -e "$out" ]; then echo "Refusing to overwrite an existing summary: $out" >&2; exit 2; fi
else
    out="$(mktemp .verify-summary.XXXXXXXX)"
    trap 'rm -f "$out"' EXIT
fi
python3 verify_results.py --summary "$out" --compare-archive
