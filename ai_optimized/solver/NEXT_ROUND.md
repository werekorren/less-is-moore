# Next search-engineering evaluation (21 December 2026)

**Historical source:** reproduce these measurements with `../versions/next_round_dirty2`, which retains the original dirty-check default. The current solver has a degree-dependent default; see DIRTY_ABLATION.md.

## Decision protocol

The reference is the preceding optimized, dirty Sum-to-J solver with full
composed-path scans. No algebraic degree rejection is enabled. Every new
optimization is independently selectable; keep the default unless a gain is
reproducible at the benchmark degrees. The experimental flags do not disable
validation. Comparisons are on V (virtual AMD EPYC 9V45), not the laptop or the
16-core workstation.

For each measured batch, K=9 is a complete exhaustive search, 4 workers,
768 requested / 555 actual jobs (unless explicitly testing the frontier).
Reference and candidate alternate run order over five repeats, with CHECK=1.
K=10 uses three exact worker subtrees of jobs 17, 89 and 233 of the 768-requested
frontier, each extended by five deterministic decisions. The driver asserts
identity of the paths. These are exhaustive subproblems, not evidence for the
total runtime of K=10. K=7 checks a graph using an independent Python verifier;
K=8 and K=9 require complete frontier exhaustion. Representation-only changes
must also preserve exact counts and histograms.

## Experimental options

| EXTRA flag | Purpose |
|---|---|
| -DCONFLICT_MODE=1 | Certified nonchronological backtracking |
| -DCONFLICT_MODE=2 | Above plus bounded cache of complete nogoods |
| -DCONFLICT_MODE=3 | Above plus unit propagation |
| -DBRANCH_HEURISTIC=1 | Endpoint-pressure MRV tie-break |
| -DBRANCH_HEURISTIC=2 | Endpoint-discrimination MRV tie-break |
| -DBRANCH_HEURISTIC=3 | Failure-weighted MRV tie-break |
| -DDEEP_FRONTIER_ISO=1 | Exact unrooted partial-graph equivalence |
| -DCPU_PACK_MASKS=1 | Compact 16-bit masks, Q <= 16 |
| -DCPU_PACK_MASKS=1 -DCPU_COLUMN_LAYOUT=1 | Target-block group layout |
| -DCPU_PACK_MASKS=1 -DCPU_COLUMN_LAYOUT=1 -DCPU_SIMD_COMPOSE=1 | SSE2/AVX2 composition, scalar fallback |

All are off by default. Compile-time range restrictions are in moore_matrix.h.
Do not interchange pinned binaries within a checkpoint run. Use a fresh run
directory for each variant.

### Correctness argument

A matching contradiction has a Hall witness: a set of slots with too few
endpoints. A forbidden physical edge can be justified by an existing row/column
assignment, triangle or quadrangle. To prove absence of a composed endpoint,
every intermediate coordinate must have an independently witnessed blocked
edge. Logical-only deletions without such a structural explanation are not used
as premises. If the certificate cannot be reconstructed, ordinary backtracking
is used. The newest witness assignment determines the safe DFS cut. Each
learned clause excludes only conjunctions of physical assigned edges plus the
fixed job prefix. Cache eviction can only weaken pruning. Unit deductions are
trailed. CHECK=2 samples certificates against a separately rebuilt adjacency
matrix and subset-DP Hall test.

Pressure, discrimination and failure weights only affect branch order/ties;
all candidates remain available. Deeper symmetry compares the entire assigned
partial graph after static normalization, ignoring the original root labels.
Four rounds of hashed degree/neighborhood refinement only select potential
isomorphisms; an explicit adjacency-preserving bijection is required.
Unproved comparisons are kept. Remaining worker constraints are necessary
conditions on completions of the assigned graph. The optional search cap
can miss equivalences but never justifies removing a job.

Packed masks retain all Q bits. Contiguous 16-bit rows are padded to allow a
safe unaligned vector load; unselected lanes are zeroed, and the OR reduction
equals the scalar union. CHECK=2 recomputes every SIMD union independently.

## Reproduction

```bash
make K=9 CHECK=2 EXTRA='-DCONFLICT_MODE=3'
./moore_k9 4 768
python3 next_round_benchmark.py --output ablation --candidate='-DCONFLICT_MODE=1' --small
make test-next-round
```

All prior persistent-run, Ctrl+C and audit commands are unchanged. The
test-only K=10 probes are not whole-frontier searches and should never be
used to certify exhaustion of degree 10.

## Measured timings

K=9 median seconds; K=10 sum of three single-worker search-only subtree seconds. All experiments except layout and SIMD compare to the unmodified reference. Layout compares against pack; SIMD against pack+layout.

| Candidate | K9 ref | K9 new | K10 ref | K10 new | K9 new nodes | K10 new nodes |
|---|---:|---:|---:|---:|---:|---:|
| Backjumping | 0.842 | 0.861 | 3.631 | 3.868 | 125,935 | 125,009 |
| Nogood cache | 0.800 | 0.843 | 3.929 | 4.086 | 125,935 | 124,991 |
| Unit nogoods | 0.918 | 0.883 | 4.266 | 4.489 | 122,245 | 121,013 |
| Endpoint pressure | 0.832 | 1.144 | 4.348 | 13.068 | 171,463 | 355,019 |
| Endpoint discrimination | 0.795 | 1.325 | 3.738 | 8.618 | 200,342 | 246,006 |
| Failure weights | 0.915 | 1.037 | 4.109 | 4.780 | 128,643 | 139,049 |
| Unrooted symmetry | 0.925 | 3.115 | — | — | 119,830 | — |
| Packed masks | 0.909 | 0.898 | 3.659 | 3.761 | 125,935 | 125,026 |
| Column layout vs. pack | 0.895 | 0.899 | 3.752 | 4.001 | 125,935 | 125,026 |
| SIMD vs. layout | 0.869 | 0.876 | 3.875 | 4.008 | 125,935 | 125,026 |

Reference nodes: 125,935 at K=9; 125,026 across the three K=10 probes. Unrooted symmetry is tested only on complete frontiers: at K=9, 24 additional jobs are removed; at K=10, 0 of 487 and 0 of 1,634 jobs (requested 768 and 3,072). Manifest generation times were .225/.352 s and 1.409/31.407 s, respectively, before/after.

## Strong validation and persistence

All 36 CHECK=2 K=7/8/9 variant runs passed; K=7 independently verified all
12 graphs, K=8 and K=9 completed the entire represented frontier.
24 intensive K=10 subtree tests also passed. The reference/compact/layout/SIMD
variants produced identical per-probe node, assignment and histogram digests.
The independent filter test examined 24,000 matching instances (12,000 at
each of K=9 and K=10) against exhaustive subset DP. A K=57 CHECK=1 build
succeeded; no K=57 runtime is inferred.

For the strongest conflict mode, real SIGINT/SIGTERM pauses and rescheduling
from 4 to 2 to 1 to 4 workers yielded all 117 durable records with the same
165,304 nodes, 619,761 assignments and depth bins as uninterrupted search.
Forced saves with active jobs acknowledged at 65.8 and 63.7 ms in this
correctness test; these latencies were not isolated overhead benchmarks.

See evidence/next_round/validation_driver.log and graceful_unit_driver.log.
The experiments have not been tested on either of the user's machines or
on GPUs. No complete degree-10 exhaustion or full-search time estimate is
claimed.

## Profile-guided optimization (PGO)

This is the only additional technique with a positive median on both tested
degrees. GCC 14.2 trained on the actual driver, with CHECK=1 unchanged.
K=9 training exhausted the entire frontier using one worker, then tested five
alternating four-worker runs; K=10 training used other deterministic subtrees
(jobs 25, 144, 377 with seven additional decisions and different seeds).
K=10 testing used held-out jobs 17, 89, 233 plus five decisions.

| End-to-end wall seconds | Normal | PGO | Median gain |
|---|---:|---:|---:|
| K9 median of five exhaustive runs | 0.887906 | 0.853491 | 3.9% |
| K10 median of three summed sets of three held-out subtree runs | 4.828346 | 4.667099 | 3.3% |

Every paired test had identical prefix, nodes and assignments. Including setup
makes these timings different from the search-only timings above. The three
K10 reference/PGO totals were 4.853/4.572, 4.822/4.667 and 4.828/4.898 s.
Thus there is a small promising gain, not a guarantee. Compile and measure on
the target hardware; do not copy profiling counters or binaries from V.

```bash
make pgo-local K=10
# If your local tests justify using the trained executable:
python3 run.py --binary pgo_k10/moore_pgo_k10 --directory run_k10_pgo --threads 32 --target 3072
```

The existing normal `make K=10` remains unchanged. PGO has its own output
directory (override PGO_DIR), separate binary and raw logs. PGO_REPEATS and
PGO_THREADS are available; threads apply to K9 testing, K10 probes use one
worker. New output directories are required for new training runs. PGO always
uses CHECK=1 and STATUS_PRINTOUT=30sec. Profile generation uses atomic counters
and the profile-use build rejects missing or mismatched profile data.
