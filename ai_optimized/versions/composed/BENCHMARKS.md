# Development report — exact CPU path propagation

2026-12-20. Test environment: AMD EPYC 9V45 virtual CPU, 9 logical CPUs visible; GCC with `-O3 -march=native -flto -fopenmp`. These are **not measurements on the laptop or desktop**. Most full K=9 stage tests used 4 threads and 768 requested jobs. Node counts are deterministic for the indicated configuration; wall-clock measurements can vary with VM scheduling. Some exploratory trials overlapped other tests; the controlled final A/B repeats used equivalent instrumentation and validation on the same host. A single background K=10 experiment may have shared the host during part of the trials.

## Staged decisions

| Change (cumulative except where rejected) | K=9 worker nodes | Wall s | Decision |
|---|---:|---:|---|
| Original status-v3 | 2,920,685 | 20.214 | reference |
| Coverage of composed endpoint masks | 1,282,669 | 9.123 | retain |
| Unique support, trail deletions | 383,171 | 3.533 | retain (CHECK=2) |
| Singleton/unique endpoint fixed point | 365,144 | 3.094 | retain |
| Cheap Hall pairs | 355,196 | 3.078 | retain |
| Full matching on all path constraints (alternative) | 349,077 | 3.457 | reject: fewer nodes, slower |
| Reference-branch coordinate Hall | 332,507 | 3.095 | retain |
| Coordinate-transposed constraints | 300,316 | 3.003 | retain (CHECK=2) |
| MRV across exact-one incidences | 242,750 | 2.603 | retain |
| Impact score across both endpoints | 125,935 | 1.463 | retain |
| Bitset matched-column transitive closure | 125,935 | 1.047 | retain |
| Only dirty changed matching graphs | 125,935 | 0.941 | retain |
| Skip short-path witnesses to occupied cells | 125,935 | 0.924 | reject: marginal noisily measured benefit, extra LIFO invariant |
| Last-conflict bonus 4/16/64 | 138,980 / 147,252 / 147,488 | 2.208 / 2.420 / 2.385 | reject: larger search tree |

The cheap Hall pairs stage and reference-row stage are both retained; full matching on the reference-row constraints is inexpensive and stronger. The expensive full Hall variant is available via `PATH_FULL_HALL=1` for further study. In one complete K10 whole-job A/B (job 17, original target 768), the pair-based optimized kernel took 37.805 s and the full-Hall variant did not finish within 45 s. This supports keeping full path Hall off, not a universal proof that it is slower.

Path minimum degree tuning, after the final kernel: K9 minimum-degree 2/3/4/5/6 gave 86,418 / 123,886 / 125,935 / 128,049 / 129,163 nodes. Median times of two nearby runs were 1.701 / 0.841 / 0.834 / 0.796 / 0.918 s. The threshold 5 was marginally faster for K9, but degree 4 pruned more on the matched K10 probes, so retained as a compromise. Degree 3 is a meaningful future tuning point; it reduced K10 probe nodes somewhat further, with mixed wall results. No degree-dependent nonexistence filter is used.

## Controlled final K9 A/B

Same final driver, CHECK=1, 4 workers, 768 requested jobs, 555 actual canonical jobs, identical reference partition count, exact depth-node profiling enabled.

| Algorithm | Nodes | Assignments | Wall repeat 1 | Repeat 2 | Repeat 3 | Median |
|---|---:|---:|---:|---:|---:|---:|
| Legacy | 2,920,685 | 11,252,982 | 19.851371 | 20.446935 | 20.925568 | 20.446935 |
| Optimized | 125,935 | 465,299 | 0.886374 | 0.869764 | 0.821183 | 0.869764 |

Median speedup **23.51×**; reduction in worker nodes **23.19×** and in assignments **24.18×**. Wall-clock times include frontier construction, verification/instrumentation as applicable, and profile output. The reference baseline here is the **previous AI-optimized status-v3 solver**, not the original human-developed starting point.

## K10 controlled smaller subtrees

A K10 full run is too large to benchmark repeatedly here. Instead compare exactly the same deterministic original frontier paths, extended by 8 or 10 additional decisions using fixed seed=original job ID+1. The raw `PROBE` lines agree byte-for-byte before comparing. The additional decisions are selected from the legacy frontier state (they do not sample the new solver's adaptive tree). This is a deliberately bounded experiment, *not an unbiased estimate of total search cost*. Cheap/dead branches can be very disproportionately accelerated.

Eight extra decisions (final small-block/dirty kernel):

| Job | Legacy nodes | Optimized nodes | Legacy wall s | Optimized wall s |
|---:|---:|---:|---:|---:|
| 17 | timeout | 1,891 | >45 | 0.280 |
| 89 | timeout | 5,367 | >45 | 0.419 |
| 233 | 306,726 | 3,025 | 9.327 | 0.311 |
| 305 | 218,154 | 1 | 6.758 | 0.235 |
| 377 | 98,536 | 9 | 3.635 | 0.269 |
| 449 | timeout | 375 | >45 | 0.230 |

The three jointly completed cases sum to **623,416 vs 3,035 nodes (205.4×)**; wall time including separate frontier setup sums to about 19.72 vs 0.815 s (24.2×). Timeout cases are omitted from this speedup calculation. The additional 10-decision experiments are in the CSV; e.g. job 17 goes from 256,974 to 480 nodes even before the optimized matching kernel. Do not equate any of these ratios to a full K10 speedup.

Whole-frontier job 17 on the final kernel (target 768, one worker) completed in 37.805 s, 1,170,317 nodes, 5,427,622 assignments. Several other whole-job trials exceeded the 45-second per-job cap. They are censored observations in the raw logs.

120-second K10 pilot (6 workers, 768 requested / 487 actual jobs, CHECK=1, durable records, original order): 25/487 jobs durably exhausted on interruption; 13,533,576 completed-job nodes and 62,745,370 assignments, 539.252 recorded worker-seconds. Last live sample reported 16,744,840 total nodes. Audit explicitly reports 462 jobs remaining. The first 12 jobs were cheap, so the 25/487 fraction is not a fraction of total work.

A second 90-second pilot used 6 workers, 3072 requested / 1634 actual jobs, and a deterministic shuffle (seed 57). It durably exhausted 14 jobs, 4,537,679 completed-job nodes, 18,661,627 assignments, and 158.767 recorded worker-seconds. Last live sample reported 15,023,439 nodes. Several active jobs had run for almost the entire pilot, demonstrating the heavy-tail/censoring problem even with a finer frontier. Audit reported 1,620 jobs remaining. This trial uses a different partition and order than the 768-job pilot; the two completion fractions are not speedup measurements.

The original lost run reported 412/487 completed after 61d22h04m and ~2.064e12 observed nodes. It was incomplete, so the true previous total runtime is unknown. A 60–90 day workload reduced to three days requires 20–30× end-to-end speedup. K9 measurements meet the size of that target, and paired K10 subtrees are encouraging, but neither proves K10 will complete in three days. On 32 workers with 487 jobs, a three-day budget permits roughly 4.7 worker-hours/job on average; on 12 workers, about 1.8 h/job. The pilot early jobs averaged seconds to minutes, but later jobs may have a very heavy tail. The practical recommendation is to launch a durable shuffled run with a finer frontier and observe actual completed-job durations, including long censored jobs. Do not offer a confident full-run ETA yet.

## Frontier size and checkpoint compatibility

| Requested jobs | Actual jobs | Pruned | Manifest generation time s |
|---:|---:|---:|---:|
| 768 | 487 | 364 | 0.227 |
| 1536 | 932 | 695 | 0.461 |
| 3072 | 1634 | 1533 | 1.670 |
| 4096 | 2284 | 1908 | 1.769 |
| 6144 | 2995 | 3258 | 3.019 |

These measurements are single-thread manifest generation. The original K10 target-768 archived manifest and new generated manifest are byte-identical:
`a727a7c437e99c8d11a89be147059c589cad8ec6aca449af2a441bc17a32ea55`.
This shows the exact 487-job replay paths are preserved, not just the count. It does not identify which 412 jobs were previously completed. The archive is included for independent comparison; it is not a list of completed jobs.

## Correctness evidence

- K7: found graph, independently validated by C and Python (n=50, degree 7, girth 5, unique paths of length at most 2).
- K8: exhaustive, 588 nodes and 1,557 assignments for target128; CHECK=0/1/2 identical. Also exhausted with residual symmetry and static prefix disabled (1,589 worker nodes); fixed reference-gauge normalization remains.
- K9: exhaustive, 125,935 nodes and 465,299 assignments for target768; CHECK=0/1/2 identical. Intensive audit interval 256 nodes and witness mask 127. Legacy reference 2,920,685 nodes reproduced.
- Matching kernels: for each K=9 and 10, 4,000 randomized endpoint matching instances and 4,000 randomized residual block instances compared with independent subset DP, including all supported edges (16,000 tests total).
- K8 AddressSanitizer/UndefinedBehaviorSanitizer run completed with no reported errors (leak detection disabled).
- K10: six matched 8-decision replay paths produce identical node and assignment counts in CHECK=1 and CHECK=2 (audit every 64 nodes, deletion witness sample mask 31). Matching kernels tested; not a completed full K10 enumeration.
- Checkpoint test: all 555 records in a K9 run; remove 15 and rerun with different thread count; all 540 retained records byte-identical and final nodes/assignments unchanged. Genuine interrupted K10 pilot kept 25 audited records.
- K57: compiled and short interrupted smoke test, no new path filter enabled, not exhausted. No claim about its existence.
- All new constraints are necessary conditions with a mathematical argument in the README. Checkpoint coverage is not a formal certificate; tests cannot replace correctness reasoning or an independently checked proof.

## Next priorities

1. Run the K10 persistent sweep on actual laptop/desktop hardware, including `PATH_MIN_DEGREE=3` vs 4 and alternative frontier sizes. Avoid changing the binary in a run directory. K9's runtime is now so short that frontier cost can dominate; the tuning script uses actual wall time.
2. Consider path-support dirty queues and more targeted propagation. Avoid blindly scanning all constraints at large degrees; validate every change against matched replay paths.
3. Explore conflict explanations/nogood learning only with a sound, auditable reason for every deletion. A simplistic last-conflict bonus was worse.
4. Consider intra-job checkpoints or dynamically split long-running jobs if the residual tail is substantial.
5. GPU exploration only after actual hardware is available. The current variable-length DFS and propagation are branch-heavy; GPU throughput claims would be speculative. The grid masks give a plausible batched-filter target, but CPU search and validation remain the baseline.

The raw stage logs and executable source snapshots are included so the results can be reproduced. Some historical experimental logs are deliberately marked incomplete by the absence of a terminal wall-time line. Never interpret a timeout or partial status as exhaustive.
