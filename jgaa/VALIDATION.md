# Packaging validation

All tests below were executed from the assembled repository sources.
They are functional smoke tests, not new performance benchmarks;
some executions shared the test machine with other tests. The
historical manuscript measurements are kept separately.

| Test | Result |
|---|---|
| Original baseline sources | main.c, moore_matrix.c, moore_matrix.h byte-identical to the recovered original. |
| Latest and measured solver | Search C source byte-identical to the archived source revisions. |
| Archived data checks | 90 laptop logs, 30 verified K=7 graphs and 60 K=8/9 complete searches; five historical V baseline graphs independently verified; both V timing tables, controlled paired results, 16 exploratory K=9 stage rows, degree-10 accounting. |
| New original baseline build | Ten K=7 invocations; ten graphs independently verified. |
| Both measured and latest default builds, CHECK=2 | K=7 verified graph, K=8 588 nodes / 1,557 assignments (88 jobs), K=9 125,935 nodes / 465,299 assignments (555 jobs). |
| Measured version, CHECK=1 | All nine L1/L6/L12 laptop parameter configurations re-executed once; exact job/node/assignment totals matched the published laptop data. |
| Earlier matched K=9 A/B | 555 jobs in each variant, legacy 2,920,685 / 11,252,982 and optimized 125,935 / 465,299 worker nodes / assignments. |
| Matching oracles | 8,000 path and 4,000 block matching instances per K=9,10 versus exhaustive subset dynamic programming (24,000 total); passed. |
| Degree-10 manifest | Byte-for-byte match of 932 paths at target 1,536. |
| Degree-10 CHECK=2 subtree replays | Job 0: 0/0; 345: 160,787/604,513; 346: 161,310/602,230 nodes/assignments; all paths identical. |
| Coordinated interruption/recovery | Two SIGINT and one SIGTERM; all 117 K=9 job paths, node and assignment totals and exact depth bins matched uninterrupted reference. |
| Figures | Data coordinates regenerated from archived K=9 stage data and 932 degree-10 job profiles. |

Fresh smoke-test transcripts are in validation/. They are not timing
evidence for the manuscript. Matching oracle output was:
PASS K=9: 8000 path matching and 4000 block matching instances vs exhaustive subset DP.
PASS K=10: 8000 path matching and 4000 block matching instances vs exhaustive subset DP.

The archived experimental results also include earlier real SIGKILL,
corruption, stale-state, and wider ablation tests, which were not all
rerun during packaging. The original degree-10 full search was not
rerun, and its original pinned binary and original per-job durable
records were not provided. The data audit and selective replay do
not independently prove every search decision.

## Final controlled dirty-check decision

The new archive contains 20 alternating pairs in each of nine degree/worker
configurations (360 runs). The independent analyzer verified all 120 degree-7
adjacency matrices and 240 degree-8/9 exhaustion reports. All actual frontier
sizes, pruned-branch counts, worker nodes and assignments agree per configuration.
Both modes enforce the same exact mathematical constraints. Only the default
flag in the solver header changes (mode 0 for degrees 7--9); the archived mode-2
revision remains available. The fresh local functional checks are:

- Full archived data re-analysis, including the new ablation: passed.
- Both measured and latest builds with CHECK=2: verified K=7 graph; K=8 588
  nodes / 1,557 assignments (88 jobs); K=9 125,935 nodes / 465,299 assignments
  (555 jobs), plus earlier-version regression cases.
- Matching oracles: all 24,000 path/block matching instances passed.
- Mode-0 checkpoint regression: SIGINT (four workers), SIGTERM (two workers),
  SIGINT (one worker); all 117 paths, node and assignment counts and exact
  depth bins equal the uninterrupted run.
- K=10 default: the generated 932-path frontier at 1,536 requested jobs
  matches the archived manifest byte-for-byte, SHA-256
  3e72cf3017bb240824c59e778170e893bf12f145526a27e4bb6c2afdd75a94a9.

These are functional tests, not timing measurements. The complete K=10 mode-2
run is unchanged and no complete mode-0 K=10 run is claimed. The exact working
source hash of the supplied laptop dirty-check experiment was not recorded;
its logged switches and measured counters were checked. The reproduction
script records source hashes for future runs.
- Reproduction script: two alternating pairs per configuration (36 fresh
  invocations, all nine configurations): passed independent K=7 graph checks,
  K=8/9 exhaustion and per-pair work checks. This is a functional smoke test
  only; it is not substituted for the 20-pair laptop timing data.

## Independent software comparison

Reverified all 30 degree-7 graphs from the archived C, SAT, CP-SAT and GenReg
runs, and recomputed the timing medians from 56 trial records. Checked 25
degree-8 decision outcomes (UNSAT/exhausted); the GenReg degree-8 timeout is
kept separate. The two independent encodings deliberately omit spectral
degree exclusions. No UNSAT proof certificate was generated; the solvers'
return statuses and our own exact search agree. The solver source itself
is unchanged.

## Degree-9 external extension

All repeated C trials exhaust exactly 117 jobs, 170,707 worker nodes and
631,790 assignments, correctness level 1. The source checksums match the
previous external-comparison artifact. An additional CHECK=2 run reproduces
the same exact 117 jobs, nodes and assignments. Both CP-SAT encodings and both SAT
backends independently return UNSAT at degree 9. With the new runs, the
summary and graph verifier check 84 timed trials, including the 30 positive
degree-7 graph outputs. No external UNSAT certificate was generated.
GenReg timeout records are not treated as UNSAT.

## Extended GenReg degree-8 result

The 85 timed records now include both degree-8 GenReg timeout trials.
The 600-second run ended at 600.001922 s with wrapper status 124, without
a graph or completed enumeration summary. Both observations are censored.
The analysis script reports observed durations and caps, not medians of
timeouts. All prior decision outcomes and graph verifications are unchanged.

## Additional Kissat K=9 checks

All five Kissat degree-9 trials complete with UNSAT using the same
10976-variable, 149639-clause formulation, and software version.
There are 20 completed external SAT/CP-SAT trials at degree 9.
The verification script reconstructs 88 timed records and independently
checks the 30 positive degree-7 adjacency matrices.
GenReg timeouts remain censored; no external UNSAT certificate is claimed.

## Unrooted-symmetry degree-9 extension

At 3,072 requested jobs, all five reference runs exhaust 2,304 jobs, 112,006 worker nodes and 408,840 assignments. All five variant runs exhaust 2,254 jobs, 105,234 nodes and 385,634 assignments, at CHECK=1. The raw logs and elapsed-time medians were rechecked. The earlier CHECK=2 variant tests remain archived; no new level-2 timing is claimed.

### Revision cycle 2

- 60/60 historical worker-kernel repetitions reproduced exact counters and exhaustion.
- All 12 ordered frontier manifests are byte-identical.
- CHECK=2 independent symmetry audit: all 304 accepted deletion witnesses verified; cap=1 checks at degrees 7 and 8 exercised 932 unknown cases without discards.
- Independent prefix normalization tested all 46,200 permutations at k=7--10.
- Production core source SHA-256 values unchanged; temporary audit copies only.
- Both repeat statistics and symmetry traces can be verified offline using `scripts/verify_cycle2.py` and `scripts/verify_symmetry_witnesses.py`.

### Reproduced degree-8 baseline

Both complete single-worker searches (L1 and V1) exhausted normally. The two logs and historical log have identical 74 maximum-depth milestones; the final iteration count was not logged. The supplied L1 and V1 sources coincide byte-for-byte, with only the degree macro changed relative to the archived human source. The data verifier recomputes the L1 and V1 wall-time ratios and checks the V single-CPU final solver data against its original CSV. Historical timing is kept only for provenance.

## Completed L6/L12 comparison

The degree-10 L6 ledger contains all 932 durable records. The verifier checks
all paths and per-job node/assignment pairs against L12, the independently
regenerated manifest, L6 histograms, cumulative run history, and L6 worker
log. Total work is 4,064,117,862 nodes and 15,549,832,006 assignments in both.
The supplied L6 executable matched the recorded L12 SHA-256 before excluding
the binary from distribution. The full runs were performed by the author, not
repeated during packaging.

## Partial-structure reference benchmark

The independent standard-library Python enumerator establishes 49
coordinate-conjugacy orbits of locally admissible degree-7 two-block prefixes.
The two archived verified graph matrices give identical reference answers, one
extendible and 48 nonextendible, by graph uniqueness and exhaustive root/role
enumeration. The completed pinned-instance experiment adds 882 L1 and 1,176 V1
trials (2,058 total), including the V1 Boolean comparison. All reference
labels and graph witnesses verified; C work is identical per case
across machines, validation levels and repetitions. The offline verifier
also checks the production-source hash, exact generated instrumentation,
and recorded build flags. Summary time comparisons tolerate only
floating-point representation differences across Python versions.
