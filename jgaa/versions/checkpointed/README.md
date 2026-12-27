# Less is Moore — CPU solver with intra-job checkpoints (December 2026)

This is the complete CPU implementation derived from the status-v3 solver and the crash-safe K=10 recovery package. It performs an exact constructive search for a diameter-two Moore graph. **It does not reject degrees 8, 9 or 10 using the Hoffman–Singleton degree theorem**, or use a purported nonexistence proof for degree 57. K=57 retains the previous search kernel by default; the new dense path propagation was evaluated for small benchmark degrees, not validated at K=57.

## Build and run

Linux/WSL, C11, GCC/OpenMP, Python 3 for recovery and tuning:

```bash
make K=9 CHECK=1 STATUS_PRINTOUT=5sec
export OMP_DYNAMIC=false
export OMP_PLACES=cores
export OMP_PROC_BIND=close
./moore_k9 12 768

make K=10 CHECK=1 STATUS_PRINTOUT=30sec
./moore_k10 32 3072
```

The executable is named `moore_k<K>`. Arguments are threads, requested frontier jobs. The actual canonical frontier may be smaller. No arguments uses the OpenMP thread limit and threads × 128 requested jobs. All compile-time options cause a rebuild, even if source timestamps did not change. Do not rebuild a binary belonging to an incomplete persistent run. Copy or give distinct names with `OUT=...`.

- `CHECK=0`: fastest; algorithmic pruning is unchanged, and SAT solutions are independently verified in C.
- `CHECK=1` (default): also verifies local short-cycle and permutation/inverse consistency at assignments.
- `CHECK=2`: sampled full-state audits (buckets, domains, inverse and dual masks, exact counts of simple 2/3-path witnesses at small K, and independent matching witnesses for logical deletions). For intensive tests: `make K=9 paranoid`. Audit stride and witness sample masks are adjustable through `EXTRA`.
- `STATUS_PRINTOUT=5sec|10min|1h|1d`, default 1d. The print interval is approximate, checked at worker publication points.
- `STATUS_DETAIL=1`: show stable frontier job ID and individual worker state.
- `DEPTH_BIN=0`: choose bin size automatically; `DEPTH_SAMPLE_STRIDE=1` (default K<=11) gives an exact node-entry depth histogram. For larger K the default is 65,536. Bin time is **estimated** by attributing worker time proportionally to nodes, not by timing every node. The CSV, standalone TikZ and PNG are emitted at normal termination.
- `ALGO=legacy`: old search propagation and old block matching, without the new optimizations, for direct A/B comparison using the same driver, validation, and instrumentation.
- `EXTRA='-DPATH_MIN_DEGREE=3 -DPATH_FULL_HALL=1'`: experimental tuning. Default minimum physical degree of a source for the path scan is 4. Full path Hall filtering is off by default; inexpensive singleton, unique endpoint, Hall-pair and reference-branch Hall filtering remain on. See the report before changing these.

For a quick independent verification of a found graph:

```bash
make K=7 CHECK=2
./moore_k7 4 128 > found7.txt 2>&1
python3 verify_moore_output.py found7.txt
```

## **Use durable recovery for K=10**

The persistent OpenMP engine writes one record per completely exhausted frontier job and periodically commits an exact intra-job DFS continuation. The default snapshot interval is **120 seconds per active worker**. Both kinds of record use atomic rename and fsync. Unlike the earlier recovery program, it does not start a new process or rebuild the frontier for each job. Run directory must be on a filesystem that supports POSIX locking, rename and fsync; prefer the native Linux filesystem in WSL. Copy the run directory and exact executable to a second disk periodically.

Laptop (6 physical cores, 12 logical threads):
```bash
make K=10 CHECK=1 STATUS_PRINTOUT=30sec OUT=moore_k10
python3 run.py --binary ./moore_k10 --directory run10_laptop --threads 12 --target 3072 --shuffle 57
```

16-core machine (32 logical threads):
```bash
make K=10 CHECK=1 STATUS_PRINTOUT=30sec OUT=moore_k10
python3 run.py --binary ./moore_k10 --directory run10_desktop --threads 32 --target 4096 --shuffle 57
```

These are sensible starting settings, **not measured optima for your hardware**. Individual jobs may take hours or days, but each active worker periodically saves its continuation; a larger frontier is no longer needed merely to limit crash rework. Use the same binary and target on restart; threads, checkpoint interval and job shuffle seed may change without changing job identities. The shuffle is deterministic and only changes execution order; it can reduce ordering bias in progress measurements. Without shuffle, job IDs are visited in the original order.

Audit an interrupted or finished run:
```bash
python3 run.py --binary ./moore_k10 --directory run10_desktop --threads 32 --target 4096 --audit
```

The wrapper regenerates the entire frontier, verifies the binary SHA256, compares the full manifest byte-for-byte, and checks every record against its exact replay path. A record is written **only after normal exhaustion** (including a contradiction established during replay), never on a SAT-driven cancellation. An unfinished job resumes from its last committed native DFS snapshot, if present, or from the beginning otherwise. The snapshot includes all pending DFS choices, reversible solver state, partial counts, and depth bins. Temporary records left by crashes do not count as completion. A completed record takes precedence over any stale snapshot. A corrupted committed snapshot fails closed, not by skipping work. On normal finish, historical and new node counts and depth histograms are aggregated. `Wall time` is this invocation, not the cumulative wall time across restarts; `worker_seconds` in the audit sums recorded job durations. Use `run.py --audit` for the durable exact completion count. It exits 1 for an incomplete frontier, 0 for complete; the runner exits nonzero when interrupted or when not exhausted (e.g. a graph is found).

To change the default 120-second interval, append `--checkpoint-seconds 60` (or any positive number of seconds). Use `--checkpoint-seconds 0` to disable new intra-job writes while still restoring existing checkpoints and writing completion records. Ordinary `./moore_k10` commands do **not** write persistent checkpoints; use `run.py`. The time bound is approximate: a worker polls at most every 1,024 DFS node entries, and durable storage must finish the commit. There is no hard real-time guarantee if the OS is suspended, a node takes unusually long, or storage stalls. Use a native Linux filesystem (e.g. `~/moore_runs` in WSL) rather than `/mnt/c` for the persistent run directory.

**Important:** this is a coverage audit conditional on the mathematical correctness of the partition, the solver, and genuine records generated by that binary. It is not a formally checkable UNSAT certificate or protection against deliberate record forgery. Do not merge records from different binaries or different target job counts. The old 412/487 aggregate printout cannot identify completed IDs. The new target-768 K=10 manifest happens to be byte-identical to the archived recovery manifest (SHA256 in the report); that alone does not recover the lost IDs. Do not mark the first 412 jobs done.

For pure benchmark comparison without durable I/O use the binary directly. In the logs, `task_done` refers only to jobs, not fraction of remaining computation. The live snapshot can have small asynchronous inconsistencies. ETA scenarios use observed job durations, not formal confidence bounds; `unknown` is deliberately printed in a heavy/censored regime. On restart, the node rate excludes both prior completed and restored partial nodes; total counts include them. The progress line includes checkpoint write count, the number of active jobs with a saved continuation, saved active nodes, and the maximum time since a current active job started or committed a snapshot. RSS is process resident memory. `STATUS_DETAIL=1` prints job IDs if you need deeper diagnostics.

## Tune the two machines

K=9 is short enough for repeated full runs. Build the actual CHECK level you intend to use and run:

```bash
make K=9 CHECK=1
python3 tune.py --cores 6 --output laptop_tuning.csv
python3 tune.py --cores 16 --output desktop_tuning.csv
```

For a smaller sweep:
```bash
python3 tune.py --cores 6 --threads 4,6,8,12 --jobs-per-thread 16,32,64,96 --repeats 3
python3 tune.py --cores 16 --threads 8,16,24,32 --jobs-per-thread 16,32,64,96 --repeats 3
```

The tuner writes raw logs, median/min/max wall time, actual job count, nodes, assignments and median frontier time. Do not run both sweeps simultaneously on the same machine. For K=10 tune with short time-limited trials using different run directories; compare both throughput and completed job costs, not just nodes/s. Unlike K=9, the K=10 workload can tolerate substantially more frontier construction and benefit from more fine-grained persistent jobs.

## Mathematical basis

Let q=k−1. Rooted Moore branches give one permutation block between each pair of distinct branches. Normalize the reference matchings P_0j=I. For source u=(i,a) with i>0 and target branch j>0, j≠i, a length-1 path or a length-2 path through each other branch must hit a distinct coordinate in the target branch. The path through branch zero hits a. Thus the direct path and the q−2 paths through the remaining branches must cover precisely the q−1 other coordinates. At a partial state the masks of possible endpoints overapproximate actual paths. A missing endpoint or violation of Hall's condition is a valid contradiction. Unique support forces the intermediate branch and can eliminate candidates in both incident blocks. The relaxed all-different is filtered to a fixed point with the original singleton and block matching propagation. Deletions use the existing reversible trail.

For target branch zero the paths correspond to coordinates of the source's neighbors, so they too form an all-different constraint. Conversely, in the nonzero-branch q×q grid, neighbors have distinct branch *and coordinate* labels; equal-coordinate neighbors would create a quadrangle via the reference branch. The coordinate-transposed constraints therefore hold by exactly the same argument. In either orientation, each appropriate edge incidence must select exactly one candidate. MRV can branch on any of these incidences, not just rows of the original permutation block. Degree-based impact chooses among ties. All these conditions follow from the Moore tree, girth five and diameter two, with no restriction on the permitted degree.

The new paper's depth-two matching system motivated composition support propagation. This implementation uses only the elementary necessary constraints derived above; it does not rely on the paper's claimed results about existence/nonexistence, group theoretic exclusions or spectral degree feasibility.

The parallel frontier still uses the original deterministic rooted MRV partition and residual orbit symmetry, with exact comparisons (not hash-only pruning). The stronger propagation is used inside worker subtrees. This separation is useful for controlled comparisons and checkpoint stability. The small-block matching kernel replaces Tarjan SCC computation with bitset transitive closure on the matched-column graph; it is mathematically equivalent to the original alternating-cycle filter. The original filter is retained for larger degrees.

## Files

- `main.c`, `moore_matrix.c`, `moore_matrix.h`, `checkpoint.inc`, `snapshot.inc`, `Makefile`: complete solver.
- `run.py`: persistent runner and independent record/manifest/snapshot audit.
- `CHECKPOINTS.md`: exact continuation design, usage, limitations and overhead results.
- `checkpoint_tests.py`, `checkpoint_probe.c`, `checkpoint_bench10.py`, `checkpoint_compare_previous.py`: crash tests and fixed-work benchmarks.
- `migrate_completed.py`: optional migration of genuine completed records from the immediately previous CPU release (see CHECKPOINTS.md).
- `tune.py`: repeated hardware tuning.
- `verify_moore_output.py`: independent graph verifier.
- `regression.py`: automated small-degree and K=9 reference checks.
- `test_filters.c`: randomized matching-kernel cross-check against independent subset DP (`make test-filters`).
- `BENCHMARKS.md`, `benchmarks/`, `experiments/`: measurements, raw excerpts, and staged source configurations.

GPU code is not included. GPU kernels for the dense path masks or batched subtree search would need separate implementation and A/B validation on the actual cards. The present code focuses on the CPU machines you have now.
