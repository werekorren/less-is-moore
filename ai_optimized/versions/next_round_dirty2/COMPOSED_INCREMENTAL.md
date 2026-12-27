# Incremental composed-permutation constraints — 21 December 2026

## Decision

Do **not** enable any of the new experimental variants by default. The prior Sum-to-J kernel remains the production choice, with validation, checkpointing and profiling unchanged. All new code paths are compile-time experiments; they are inactive in a normal build. This is a negative time-performance result, not a claim that incremental propagation is intrinsically ineffective. Test on your own hardware before changing this decision.

The conditions are structural, not degree-specific nonexistence shortcuts. See `SUM_TO_J.md` for the normalized block-row/column sum, the exception for group 1, the composed identity, and previous direct propagation. For the incremental experiments, the filtered object is a source vertex and a different target group, in each of two coordinate systems. Its endpoint masks are the direct domain and unions of second-factor rows selected by first-factor domain bits. Removing a first-factor choice affects all target groups; removing a second-factor choice affects source rows able to reach it. Inverse-support restrictions can also read the inverse incidence even when the endpoint union did not change. On backtracking, widening domains must invalidate any cached filtering information affected by the widening.

## Sequential experiments

All measurements in this report were on V, the virtual CPU host, not the laptop or 16-core workstation. CHECK=1, same 768 requested frontier paths, four workers for K9, five alternating full-run repetitions per batch. For K10, a test-only probe replays job IDs 17, 89 and 233 and appends five deterministic decisions; we check actual printed paths. The table gives sums of search-only wall times for the three exact subtrees (not a complete K10 run). The reference has 125,026 worker nodes across those subtrees. Each candidate compares to a contemporaneous reference; timings across batches are not directly interchangeable.

| Candidate | K9 ref (s) | K9 new (s) | K10 ref (s) | K10 new (s) | Decision |
|---|---:|---:|---:|---:|---|
| Coarse source/target epochs | .880921 | .884986 | 4.002251 | 4.267837 | reject |
| Precisely batched dependencies | .875452 | 1.125138 | 4.522725 | 5.703637 | reject |
| Inverse watches | .875452 | 1.093246 | 4.522725 | 5.868820 | reject |
| Exact no-op vector cache | .866219 | .877044 | 3.752958 | 3.926328 | reject |
| Product-row version cache | .866219 | .962228 | 3.752958 | 4.368625 | reject |
| Node-local epochs | .884972 | .912777 | 4.120839 | 4.398785 | reject |
| Packed no-op vector cache | .908913 | .876761 | 3.813957 | 4.084217 | reject |
| Fused coverage summary | .908913 | .933002 | 3.813957 | 3.850159 | reject |
| Empty incidence counter | .892011 | .888038 | 3.895161 | 3.968354 | optional prerequisite |
| Reversible singleton certificate | .892011 | .892287 | 3.895161 | 3.620773 | retest, leave optional |

Three certificate repeats (reference/new sums): 3.815999/3.917957, 3.827675/3.753407, 3.920603/3.830741 seconds. On a larger matched K10 subtree, job 89 plus four decisions, the times are 9.244848/9.248050 s. The first apparent improvement did not generalize. The empty-incidence counter can detect contradictions earlier, so the exact count of unsuccessful assignments need not be the same; it is not valid to demand identical search trees for every optimization based on different propagation order. On the larger probe, nodes changed from 292388 to 292396 and assignments from 1354741 to 1352870. All runs returned exhaustion of their own exact tested subproblem.

## Why the scheduler did not win

On K10 job 89 plus five decisions, an instrumented reference considered 8,152,873 eligible source/target pairs. Coarse epochs skipped 644,476, batched dependencies 3,209,212, inverse watches 3,504,099, and the no-op vector cache 3,806,260. Product row cache hits were 21,934,044 out of 57,067,335 requests. These reductions are real but invalidation, version checks, cache loads and stores, and associated memory traffic are more expensive than the saved small-word operations on this host.

A no-op vector is reusable only when the previous scan did not narrow **any** raw endpoint masks; if the support filter narrowed one, unchanged endpoint unions alone are not sufficient to skip the inverse restrictions. The packed cache compares the entire vector, not a probabilistic digest. The certificate uses a stronger sufficient condition: all q-1 endpoint slots are distinct singletons covering the coordinates other than the source coordinate, and every input incidence is nonempty. As domains shrink, a nonempty union contained in a singleton is unchanged. Maintain a count of empty incidences in both orientations, reject any empty incidence, and store the assignment and deletion trail marks at certification. Undo invalidates certificates made after either restored mark. This requires neither per-change invalidation nor a hash collision assumption. CHECK=2 samples skipped filters against the original full pass and independently recomputes the empty-incidence count.

## Compile flags

One variant at a time (the header exposes the options for reproduction; combinations not included in the test matrix are unsupported):

| Variant | EXTRA |
|---|---|
| Epochs | `-DCOMPOSED_INCREMENTAL=1` |
| Precise batched | `-DCOMPOSED_INCREMENTAL=2` |
| Inverse watches | `-DCOMPOSED_INCREMENTAL=3` |
| Node-local | `-DCOMPOSED_INCREMENTAL=4` |
| No-op | `-DCOMPOSED_NOOP_CACHE=1` |
| Product cache | `-DCOMPOSED_SLOT_CACHE=1` |
| Packed no-op | `-DCOMPOSED_NOOP_CACHE=1 -DCOMPOSED_PACKED=1` |
| Fused | `-DCOMPOSED_FUSED=1` |
| Empty count | `-DCOMPOSED_NONEMPTY=1` |
| Certificate | `-DCOMPOSED_NONEMPTY=1 -DCOMPOSED_CERTIFICATE=1` |

Example: `make K=9 CHECK=2 EXTRA='-DCOMPOSED_NONEMPTY=1 -DCOMPOSED_CERTIFICATE=1' OUT=moore_k9_cert`.

For normal use: `make K=10 CHECK=1` or `make run K=10`. Existing interrupted runs must continue with their pinned executable; no binary mixing in an existing persistent directory. Use a separate directory for experiments.

Regression: `python3 composed_regression.py --output composed_check --probe10`; the intensive CHECK=2 probe may take longer than a release build. Benchmark: `python3 composed_benchmark.py --output composed_bench` and `python3 timing_table.py --output timing_table`. Run benchmarks with no other workload if practical. The raw logs for this work are in `evidence/composed/`. No claims are made about K10 total runtime, speedup on other hardware, or K57 exhaustion.

## Final regression results

- 12 configurations (the reference, ten experiments, and normal default), each with CHECK=2: verified K7 graph; K8 and K9 exhaustive. The first eight experimental variants and normal default retain K9 125,935 nodes/465,299 assignments. Empty count and certificate: 125,935 nodes/465,158 assignments; K8 all variants 588/1,557.
- Intensive CHECK=2 on matched K10 probes: default differs in neither exact prefixes, nodes, assignments nor depth histograms from reference; certificate retains prefixes, nodes, depth histograms with 637 fewer assignments in total (543,506 rather than 544,143). Larger probe tested separately as above.
- Independent matching checks: 24,000 instances in total at K9 and K10.
- Real signals with the certificate enabled: multiple SIGINT/SIGTERM pauses and resumes with changed worker counts reproduced all 117 job paths, node counts, assignment counts and depth bins of the uninterrupted reference. The first two pauses acknowledged in about 66 and 64 ms, respectively.
- Production default reproduces exact K8/K9 reference counts under CHECK=0, 1 and 2. All final regressions passed.

The additional full timing table is `evidence/composed/timing_summary.csv`, with raw measurements in `evidence/composed/timing_new/`. The `sum_to_j` and `final` entries use the same effective algorithm; their combined median is reported in the manuscript. This avoids presenting random measurement variation as an algorithmic improvement. No additional completed K10 run was obtained.
