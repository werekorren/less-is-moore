# Less is Moore — Composed-permutation experiments and Sum-to-J CPU solver with coordinated pause and intra-job checkpoints (December 2026)

**New optimization round:** conflict certificates, bounded nogoods, three branching strategies, unrooted frontier equivalence, compact masks and SIMD are available as controlled experiments. See [NEXT_ROUND.md](NEXT_ROUND.md) for results, correctness arguments and flags. No new search heuristic is enabled by default.

**Previous evaluation (21 December):** ten incremental composed-permutation alternatives were tested, including exact dependency tracking, product caches and reversible singleton certificates. None gave a reproducible net wall-time gain on V across the tested degrees; they remain opt-in, not the production default. See [COMPOSED_INCREMENTAL.md](COMPOSED_INCREMENTAL.md) for proof, timings, flags, and reproduction commands.

**Final dirty-check decision (paired laptop ablation):** the ordinary reference-group scan (`SUMJ_DIRTY=0`) is now the default at K=7,8,9. Dirty skipping (`SUMJ_DIRTY=2`) is exact and remains available; it remains the default at K=10, preserving the configuration of the completed long computation. Defaults at other degrees are unchanged. The flags can override either choice. The measured effect is small and configuration-dependent; see [DIRTY_ABLATION.md](DIRTY_ABLATION.md). Historical timing and validation experiments used the earlier defaults, preserved in `../versions/next_round_dirty2`.

This is the complete CPU implementation derived from the status-v3 solver and the crash-safe K=10 recovery package. It performs an exact constructive search for a diameter-two Moore graph. **It does not reject degrees 8, 9 or 10 using the Hoffman–Singleton degree theorem**, or use a purported nonexistence proof for degree 57. K=57 retains the previous search kernel by default; the new dense path propagation was evaluated for small benchmark degrees, not validated at K=57.

## Build and run

Linux/WSL, C11, GCC/OpenMP, Python 3 for recovery and tuning. The simplest
persistent command is now:

```bash
make run K=10
```

This automatically builds the checked optimized binary (if needed), detects the
available logical CPUs, requests 128 frontier jobs per worker, sets OpenMP
core affinity unless overridden in the environment, and creates `run_k10/`.
The default status interval is 30 seconds; the default checkpoint interval
is 120 seconds. Ctrl+C or SIGTERM requests a coordinated durable pause.
Wait for the `PAUSED` acknowledgement. Repeat the command to resume.
The executable is pinned inside the run directory, so later builds do not
destroy the executable required for its recovery.

For hand-controlled nonpersistent benchmarks:

```bash
make K=9 CHECK=1 STATUS_PRINTOUT=5sec
export OMP_DYNAMIC=false
export OMP_PLACES=cores
export OMP_PROC_BIND=close
./moore_k9 12 768

make K=10 CHECK=1 STATUS_PRINTOUT=30sec
./moore_k10 32 3072
```

The executable is named `moore_k<K>`. Arguments are threads, requested frontier jobs. The actual canonical frontier may be smaller. No arguments uses the OpenMP thread limit and threads × 128 requested jobs. Changing compile options or source files causes a rebuild; repeating the same build reuses the executable. Persistent runs pin an independent copy. Use a new run directory to deliberately start with a different binary.

- `CHECK=0`: fastest; algorithmic pruning is unchanged, and SAT solutions are independently verified in C.
- `CHECK=1` (default): also verifies local short-cycle and permutation/inverse consistency at assignments.
- `CHECK=2`: sampled full-state audits (buckets, domains, inverse and dual masks, exact counts of simple 2/3-path witnesses at small K, and independent matching witnesses for logical deletions). For intensive tests: `make K=9 paranoid`. Audit stride and witness sample masks are adjustable through `EXTRA`.
- `STATUS_PRINTOUT=5sec|10min|1h|1d`, default 30sec. The print interval is approximate, checked at worker publication points.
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

The persistent OpenMP engine writes one record per completely exhausted frontier job and periodically commits an exact intra-job DFS continuation. The default snapshot interval is **120 seconds per active worker**. Ctrl+C also forces an immediate durable snapshot at each active worker's next safe DFS boundary, even when periodic saves are disabled. Both kinds of record use atomic rename and fsync. Unlike the earlier recovery program, it does not start a new process or rebuild the frontier for each job. Run directory must be on a filesystem that supports POSIX locking, rename and fsync; prefer the native Linux filesystem in WSL. Copy the run directory and exact executable to a second disk periodically.

Laptop (6 physical cores, 12 logical threads):
```bash
make run K=10 THREADS=12 JOBS=3072 RUN_DIR=~/moore_runs/k10_laptop
```

16-core machine (32 logical threads):
```bash
make run K=10 THREADS=32 JOBS=4096 RUN_DIR=~/moore_runs/k10_desktop
```

These are sensible starting settings, **not measured optima for your hardware**. Individual jobs may take hours or days, but each active worker periodically saves its continuation; a larger frontier is no longer needed merely to limit crash rework. Use the same binary and target on restart; threads, checkpoint interval and job shuffle seed may change without changing job identities. The shuffle is deterministic and only changes execution order; it can reduce ordering bias in progress measurements. Without shuffle, job IDs are visited in the original order.

Audit an interrupted or finished run:
```bash
make audit K=10 RUN_DIR=~/moore_runs/k10_desktop
```

The wrapper regenerates the entire frontier, verifies the binary SHA256, compares the full manifest byte-for-byte, and checks every record against its exact replay path. A record is written **only after normal exhaustion** (including a contradiction established during replay), never on a SAT-driven cancellation. An unfinished job resumes from its last committed native DFS snapshot, if present, or from the beginning otherwise. The snapshot includes all pending DFS choices, reversible solver state, partial counts, and depth bins. Temporary records left by crashes do not count as completion. A completed record takes precedence over any stale snapshot. A corrupted committed snapshot fails closed, not by skipping work. On normal finish, historical and new node counts and depth histograms are aggregated. `Wall time` is this invocation, not the cumulative wall time across restarts; `worker_seconds` in the audit sums recorded job durations. Use `run.py --audit` for the durable exact completion count. It exits 1 for an incomplete frontier, 0 for complete; the runner exits nonzero when interrupted or when not exhausted (e.g. a graph is found).

To change the default 120-second interval, append `--checkpoint-seconds 60` (or any positive number of seconds). Use `CHECKPOINT_SECONDS=0` with make or `--checkpoint-seconds 0` with run.py to disable *periodic* writes while still restoring existing checkpoints, writing completion records, and saving every active job on Ctrl+C. Ordinary `./moore_k10` commands do **not** write persistent checkpoints; use `run.py`. The time bound is approximate: a worker polls at most every 1,024 DFS node entries, and durable storage must finish the commit. There is no hard real-time guarantee if the OS is suspended, a node takes unusually long, or storage stalls. Use a native Linux filesystem (e.g. `~/moore_runs` in WSL) rather than `/mnt/c` for the persistent run directory.

**Important:** this is a coverage audit conditional on the mathematical correctness of the partition, the solver, and genuine records generated by that binary. It is not a formally checkable UNSAT certificate or protection against deliberate record forgery. Do not merge records from different binaries or different target job counts. The old 412/487 aggregate printout cannot identify completed IDs. The new target-768 K=10 manifest happens to be byte-identical to the archived recovery manifest (SHA256 in the report); that alone does not recover the lost IDs. Do not mark the first 412 jobs done.

For pure benchmark comparison without durable I/O use the binary directly. In the logs, `task_done` refers only to jobs, not fraction of remaining computation. The live snapshot can have small asynchronous inconsistencies. ETA scenarios use observed job durations, not formal confidence bounds; `unknown` is deliberately printed in a heavy/censored regime. On restart, the node rate excludes both prior completed and restored partial nodes; total counts include them. The progress line includes checkpoint write count, the number of active jobs with a saved continuation, saved active nodes, and the maximum time since a current active job started or committed a snapshot. RSS is process resident memory. `STATUS_DETAIL=1` prints job IDs if you need deeper diagnostics.

## Tune the two machines

K=9 is short enough for repeated full runs. The new simple workflow is:

```bash
make profile K=9 CORES=6
# On the desktop:
make profile K=9 CORES=16
```

The default file is `moore_k9_tuning.csv`, with raw logs in
`moore_k9_tuning/`. Set `TUNE_OUTPUT=laptop.csv` to keep different sweeps
separate. Omitting CORES estimates the available physical-core groups from
Linux topology. Use `TUNE_REPEATS=2` for a faster preliminary sweep.

For a real timed K=10 pilot (300 seconds by default):

```bash
make pilot K=10 THREADS=12 JOBS=3072 PILOT_SECONDS=300 RUN_DIR=~/moore_runs/pilot12
```

A timed pilot invokes the same persistent runner and requests a graceful
pause; it does not kill the search forcibly. The files `job_profile.csv`,
`run_history.csv`, and `run.log` are written automatically in the run
directory. Compare multiple pilot configurations in separate directories.
For identical-work trials use the same frontier size and shuffle order.
For actual completion estimates, distinguish finished jobs from censored
saved jobs. See GRACEFUL_PAUSE.md.

The original explicit tuner commands also work:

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
- `CHECKPOINTS.md`: exact continuation design and historical checkpoint benchmarks.
- `GRACEFUL_PAUSE.md`: coordinated pause, simplified workflow, new benchmark evidence and K=10 runtime estimates.
- `checkpoint_tests.py`, `checkpoint_probe.c`, `checkpoint_bench10.py`, `checkpoint_compare_previous.py`, `graceful_tests.py`, `graceful_probe10.py`: crash/pause tests and fixed-work benchmarks.
- `migrate_completed.py`: optional migration of genuine completed records from the immediately previous CPU release (see CHECKPOINTS.md).
- `tune.py`: repeated hardware tuning.
- `verify_moore_output.py`: independent graph verifier.
- `regression.py`: automated small-degree and K=9 reference checks.
- `test_filters.c`: randomized matching-kernel cross-check against independent subset DP (`make test-filters`).
- `BENCHMARKS.md`, `benchmarks/`, `experiments/`: measurements, raw excerpts, and staged source configurations.

GPU code is not included. GPU kernels for the dense path masks or batched subtree search would need separate implementation and A/B validation on the actual cards. The present code focuses on the CPU machines you have now.

## Optional machine-local PGO

The later search-engineering tests found no robust algorithmic improvement over
the existing default. Compiler PGO showed small positive medians on V with
unchanged CHECK=1 and identical work, but one degree-10 batch regressed.
Re-evaluate it on each target machine with `make pgo-local K=10`. For the
trained executable and evidence, see [NEXT_ROUND.md](NEXT_ROUND.md).
