# The Sum-to-J Condition — December 2026 follow-up

**Historical experiment record.** The default referred to below was mode 2. The subsequent paired laptop experiment changed the latest solver default to mode 0 for K=7,8,9 only; K=10 retains mode 2. See [DIRTY_ABLATION.md](DIRTY_ABLATION.md). To reproduce the historical results, use the archived source revisions with their original defaults or explicitly select the relevant mode.

For q = k-1, write the normalized level-2 adjacency blocks as P_ij, with
P_ii = 0, P_ji = transpose(P_ij), P_1j = P_j1 = I for j != 1. Then
for every nonreference block row i, sum_j P_ij = J; the corresponding
block columns also sum to J. The **reference** block row and column
instead sum to qI. Each row of the nonreference grid blocks therefore
covers the q-1 coordinates different from its own exactly once (J-I).
The full off-diagonal identity is P_ij + sum_{h != i,j} P_ih P_hj = J
for i != j. Setting j=1 yields the linear condition. The identity
formalizes a human observation; the direct filter was already present
as the j=0 case (zero-based code) of path propagation. The baseline
short-cycle prohibition and first-row symmetry normalization already
imply it as well. This work changes how cheaply and explicitly we enforce
the condition, not what a Moore graph is.

## Stages and decisions

1. **A: Independent dirty reference-group matching** (`SUMJ_DIRTY=1`).
   Match each dirty vertex's q-1 nonreference group domains to q-1
   non-own coordinates, using exact bit-parallel matching support. The
   original composed-path scan skips target zero in this mode. Mark
   both directed domains on change and rollback. Initial tests used
   conservative marks even for singleton-preserving assignments; the
   current implementation marks only actual changes to grid masks.
   The same logic applies since below-gate flags remain set until
   eligible. Initial A changed the tree slightly and gave only a small
   speed advantage. A at threshold zero was slower. Both optional.
2. **Dirty full transposed-block matching** (`DUAL_BLOCK_MATCH=1`).
   For fixed distinct grid coordinates a,b, the q vertices of coordinate
   a must match the q vertices of coordinate b bijectively. Construct
   their row-domain masks from dual_reach; apply exact support, trail all
   deletions. The filter is sound; it makes the tested cases slower.
   Off by default.
3. **Grid-transpose frontier equivalence** (`TRANSPOSE_CANON=1`).
   Swapping the root and its level-1 reference neighbor interchanges
   nonreference branch labels and reference coordinates. The grid
   transpose preserves the fixed identity/anchor normalization.
   The extra static prefix is not invariant in general; only compare
   transposed assigned-edge keys between jobs whose entire prefix
   is assigned. Both ordinary and transposed keys are computed by exact
   relabeling and checked byte-for-byte, never by hash alone. If the
   canonicalization cap is reached, retain the job. The 768-target
   K9 and K10 frontiers had zero additional drops. Off by default;
   not a claim that no other transposition symmetry exists.
4. **B: Preserve original scan order** (`SUMJ_DIRTY=2`, default).
   This retains the original reference-group matching and all its
   singleton/unique/Hall-pair logic, at the same ordinal position in
   each scan. A clean mask system may be skipped because it has not
   changed. Initial dirty flags are set; any grid edge-domain
   change (including undo) dirties both endpoints. A source below
   the degree threshold retains its flag until eligible. A bit is
   cleared before filtering, so deletions during the pass can mark
   it again. The skip changes no pruning rule. This version reproduces
   the earlier search tree and is the only new default. The other
   experiments are compile-time off; K=57 still uses the previous
   production kernel.

## Benchmark evidence

Virtual AMD EPYC 9V45 host, GCC C11 -O3 -march=native -flto -fopenmp,
CHECK=1, exact depth bins, 4 workers, 768 requested jobs. The host
reports an OpenMP topology warning, so no claim of physical-core pinning
or timings on either of the user's machines is made. Each K9 row is a
**separate contemporaneous paired batch** (medians of five runs except
transpose, three). All had 555 canonical jobs.

| Candidate against its immediate reference | Reference s | Candidate s | Candidate nodes | Candidate assignments |
|---|---:|---:|---:|---:|
| A vs previous solver | .896425 | .879431 | 125933 | 485347 |
| A threshold zero vs A | .937376 | 1.106891 | 111759 | 449343 |
| Dual block + A vs A | .937376 | 1.073506 | 125754 | 483532 |
| Transpose + A vs A | .905984 | .952029 | 125933 | 485347 |
| B vs previous solver | .951151 | .920298 | 125935 | 465299 |

The last comparison is a 3.2% median reduction in wall time, with
overlapping observed ranges (reference .931-.955 s, B .895-.964 s).
This is a modest effect, not a 10-fold improvement.

K10: deterministic original target-768 frontier, 487 jobs. For each
of job IDs 17, 89, 233, 305, 377 and 449, extend the same path by eight
additional decisions using seed id+1. Compare exact printed prefixes.
All six subtrees finish, in search-only time (excludes frontier/replay).

| Variant | Worker nodes | Assignments | Sum seconds |
|---|---:|---:|---:|
| Previous | 10668 | 46290 | .366949 |
| A | 10661 | 46877 | .337665 |
| A threshold zero | 9079 | 41750 | .485430 |
| Dual block + A | 10643 | 46598 | .461990 |

Three larger subtrees (IDs 17, 89, 233, six extra decisions) were compared
for B over four repeated paired batches. All individual paths, node and
assignment counts, and depth-bin hashes agree (62765 nodes, 268754
assignments per batch). Median sum 1.981820 s vs 1.961411 s, a 1.0%
reduction; aggregate 8.040617 vs 7.978423 s. Some batches are slower
with B. This is not a representative sample of the full K10 tree, so
do not extrapolate a completion time. There is no full K10 exhaustion
and no new runtime estimate. Tested K=8,9,10 are deliberately not
excluded by the degree theorem.

Validation: all six configurations independently verify a K7 graph,
and exhaust K8 and K9 under CHECK=2 (18 runs); final default gives
K8 588 nodes/1557 assignments and K9 125935/465299 at CHECK 0, 1, 2.
The matching tests check 24,000 instances including full q-row dual
matching vs independent subset DP. Coordinated SIGINT/SIGTERM pauses
with worker-count/schedule changes reproduce all 117 K9 job paths,
170707 nodes, 631790 assignments, and depth bins. No additional
checkpoint I/O was introduced.

## Use and reproduce

```bash
make K=9
./moore_k9 12 768
make run K=10 THREADS=32 JOBS=4096 RUN_DIR=~/moore_runs/k10_sumj
make resume K=10 RUN_DIR=~/moore_runs/k10_sumj
make audit K=10 RUN_DIR=~/moore_runs/k10_sumj
make test
make test-filters
make test-sumj
make test-graceful
```

For experiments:
```bash
make K=9 OUT=ref9 EXTRA='-DSUMJ_DIRTY=0'
make K=9 OUT=dirty9 EXTRA='-DSUMJ_DIRTY=1'
make K=9 OUT=early9 EXTRA='-DSUMJ_DIRTY=1 -DSUMJ_MIN_DEGREE=0'
make K=9 OUT=dual9 EXTRA='-DSUMJ_DIRTY=1 -DDUAL_BLOCK_MATCH=1'
make K=9 OUT=transpose9 EXTRA='-DSUMJ_DIRTY=1 -DTRANSPOSE_CANON=1'
make K=9 OUT=ordered9 EXTRA='-DSUMJ_DIRTY=2'
```

`SUMJ_MIN_DEGREE` is only used by mode 1; mode 2 uses PATH_MIN_DEGREE
to preserve the original scan. `sumj_probe.c` is a test-only fixed-prefix
driver. Run `python3 sumj_benchmark.py --output sumj_new_bench` for fresh
alternating runs and exact path comparisons. Raw logs and benchmark CSV
from our experiments are included in evidence/. All times are specific
to the tested host and not predicted laptop/desktop times.

Persistent runs from previous releases retain their original executable
and state format. Resume with that pinned executable; do not overwrite
its binary or try to read old active native snapshots into the new
binary. Use a new run directory to test the new kernel. A complete
coverage audit remains conditional on correct mathematical pruning and
authentic exhaustion records; no formal UNSAT certificate is claimed.

Final K10 CHECK=2 checks on the three six-decision subtrees also
reproduced the exact prefixes, counts and histogram hashes; the final
K10 frontier manifest was byte-identical with transpose mode off and
on. K=57 compiles successfully; no full K57 run or performance claim.
