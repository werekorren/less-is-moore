# Degree-10 six-worker completed search (L6)

Provided by the author as a completed run archive. The supplied executable's
SHA-256 was checked against the L6 configuration and the previously recorded
L12 hash; the executable is not redistributed. The complete raw L6 durable
exhaustion ledger, ordered frontier, run log, profile, history and depth
profile are retained. The `active/` directory is empty. The old L12 archive
contains the per-job profile, not the raw completion files; its manifest was
independently regenerated and selected jobs replayed at validation level 2.

Run `python3 scripts/verify_k10_parallel.py` from the artifact root. This
checks manifest identity and SHA-256, path uniqueness and literal prefix
freedom, every L6 durable record against both profiles (including all node and
assignment counts), per-job histograms against the depth CSV, the L6 final
worker totals and the two run histories. It is an accounting and reproduction
audit, not a proof certificate for every pruning decision. With an original
L6 executable available, `--binary /path/to/solver` also verifies its SHA-256.
`parallel_summary.csv` is generated with the script's `--summary` option.
The reported worker durations are recorded job wall durations, not CPU time.
