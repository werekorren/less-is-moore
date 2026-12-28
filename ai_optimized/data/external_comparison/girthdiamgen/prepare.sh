#!/usr/bin/env bash
# Build the exact two source versions in a fresh copy without editing either source tree.
set -euo pipefail
cd "$(dirname "$0")"
if [ "$#" -ne 2 ]; then
    echo "Usage: $0 /path/to/girthDiamGen-checkout /path/to/less-is-moore/ai_optimized/solver" >&2
    exit 2
fi
GEN="$(realpath "$1")"
MOORE="$(realpath "$2")"
mkdir -p upstream specialized logs
while read -r hash path; do
    mkdir -p "upstream/$(dirname "$path")"
    cp "$GEN/$path" "upstream/$path"
    test "$(git hash-object "upstream/$path")" = "$hash"
done < upstream_git_blobs.txt
(cd upstream; sha256sum -c ../upstream_source_sha256.txt)
while read -r hash path; do cp "$MOORE/$path" "specialized/$path"; done < specialized_source_sha256.txt
(cd specialized; sha256sum -c ../specialized_source_sha256.txt)
make -C upstream girthDiamGen64 girthDiamGen128
for k in 7 8 9 10; do make -C specialized K="$k" CHECK=1; done
mkdir -p build_flags
cp specialized/*.build-flags build_flags/
echo "PASS: exact source hashes and both builds"
