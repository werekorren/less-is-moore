# Intra-job checkpointing (December 2026)

**Update:** see GRACEFUL_PAUSE.md for coordinated Ctrl+C/SIGTERM handling,
new default build and profiling commands, and new measurements. Historical
benchmark tables below retain their original release configurations.

This is the same optimized CPU search as the previous Less is Moore release.
The search tree, pruning rules, normalization, frontier construction, symmetry
reduction and validation levels are unchanged. The new layer makes the
iterative depth-first traversal resumable *inside* a frontier job.

## Production use

Compile once and keep that exact executable until the run is complete:

```bash
make K=10 CHECK=1 STATUS_PRINTOUT=30sec STATUS_DETAIL=1
export OMP_DYNAMIC=false OMP_PLACES=cores OMP_PROC_BIND=close
python3 run.py --binary ./moore_k10 --directory ~/moore_runs/k10 --threads 32 --target 4096 --shuffle 57
```

The example targets a 16-core/32-logical-thread machine. For the laptop,
try `--threads 12 --target 3072` in a separate run directory. The numbers
are starting points, not established optima. These commands start NEW runs;
for an existing run, use the same target and directory as at its creation.
Repeat the exact runner command after restart. You may change threads,
shuffle seed, and runtime checkpoint interval (no rebuild). The default is
120 seconds; use `--checkpoint-seconds 60` for more frequent snapshots.
Use `--checkpoint-seconds 0` to benchmark without new snapshot writes.
Existing snapshots still restore in that mode, and a deliberate pause still
writes forced snapshots. Direct binary invocation
is deliberately nonpersistent.

The runner now pins an exact executable copy as `solver` in the run directory.
Keep the run directory, including that executable, backed up together on a
reliable local filesystem. In WSL use the native Linux filesystem for the
run directory, not /mnt/c, a network mount, or cloud-sync directory.
Do not copy an actively changing run directory as though it were a
transactionally consistent backup: stop the run first or use a filesystem
snapshot.

The runner obtains an exclusive lock; if it is killed but the C process
survives, the lock remains held by that process. Do not remove the lock
file to circumvent this protection.

## Checkpoint contract

For each root-to-job replay path, a DFS frame stores a decision variable,
an undo-trail mark, and the mask of choices not yet attempted. At the top
of the DFS loop (before incrementing the next node), the current state and
the stack together describe precisely the remaining traversal. Saving
only a depth or the latest assignment would not suffice.

The snapshot serializes:

* fixed-layout solver state: domains, graph/permutation and inverse arrays,
  MRV buckets, forbiddance counters, matching bookkeeping, reversible
  assignment trail, validation counters and statistics;
* used decision frames and the used portion of the logical-delete trail;
* exact or sampled per-job depth histogram, sampling cursor, and accumulated
  worker duration.

The one dynamically allocated pointer in the solver state is removed
before serialization. On restart, the job's original path is replayed,
its root prefix and counters are compared with the checkpoint, state and
stack are restored, and DFS continues at the same loop boundary. No
heuristic reconstructs already visited branches. CHECK=2 also audits the
restored state. The original periodic correctness checks remain in force.

A snapshot is written to `active/00000017.tmp`, flushed and fsynced, then
atomically renamed to `active/00000017.state`; the active directory is
fsynced. Header identity binds it to the SHA-256 of the executable and
the complete deterministic frontier manifest, as well as K and job ID.
The CRC32 covers the header and payload. The native format is not a
portable interchange format, nor is CRC32 a cryptographic signature.

Only normal exhaustion of that job (or a proved contradiction on replay)
writes a durable `done/00000017.done` record. The snapshot is removed
**after** that commit; an interruption between those operations is safe.
The completion record takes precedence over a stale snapshot. A partially
written .tmp file is never accepted. This permits exactly-once logical
counting even if recent work is physically recomputed after a crash.

Previously completed jobs are skipped; incomplete jobs with snapshots are
scheduled first. OpenMP thread counts and job scheduling can change, as
checkpoint IDs describe paths, not workers.

### Work-loss bound

The interval measures time between successful commits of one active job.
At K=10, the schedule is checked at the existing every-1,024-node poll.
Thus under healthy steady operation, expected maximum lost work per
active worker is roughly 120 seconds of wall time, plus a polling gap and
I/O/OS delay; expected average loss for a uniformly timed interruption is
about half the interval. This is **not a hard real-time bound**: a slow
individual node, sleep/suspension, disk stalls, or failed writes can extend
it. A job that finishes before its first snapshot has its durable .done
record anyway. On a 32-worker system, two minutes of lost wall time can
mean up to 64 worker-minutes of repeated computation, not 64 minutes of
wall time when resumed at the same parallelism.

On write failure the solver aborts rather than continuing indefinitely
without protection. In this updated release, planned Ctrl+C/SIGTERM forces a durable snapshot at
all active workers' next safe DFS boundary. Wait for the acknowledged pause;
see GRACEFUL_PAUSE.md.

## Reading output and audit

```bash
python3 run.py --binary ./moore_k10 --directory ~/moore_runs/k10 --threads 32 --target 4096 --audit
```

The independent Python preflight regenerates the canonical manifest,
checks executable and manifest identity, validates exact job paths and
histogram counts in completion records, validates snapshot headers,
lengths and CRCs. The C restore additionally checks native layout, replay
prefix, trail and frame bounds, counters and histogram sum. Audit exit
status 0 means every manifest job has a genuine recorded exhaustion;
1 means incomplete or rejected. A valid snapshot is never a completion.

Status fields:
* `task_done`: exact fraction of exhausted frontier jobs, NOT fraction of
  total computation.
* `restored_nodes`: nodes carried from active snapshots during this
  invocation; the rate excludes these and nodes from prior completions.
* `ckpt_writes`: successful snapshot commits this invocation.
* `active_saved`: active jobs with saved progress / active jobs.
* `ckpt_nodes`: saved nodes belonging to currently active jobs.
* `max_since_ckpt`: longest elapsed time since an active job's start,
  restore, or most recent commit, in seconds; useful for checking that
  storage commits are keeping up. The concurrent status read is approximate.
* `age`: cumulative active job worker time (including saved pre-restart time).
* `worker_write_seconds`: sum of time workers spent committing snapshots,
  including checksums and durable writes, in the final checkpoint summary.
* `worker_seconds` in the audit accumulates completed logical job times;
  excludes computation lost since the last checkpoint. The final wall
  time is only this invocation.

A failed checksum or identity check is an error, not permission to skip
a job. If it is a genuinely damaged **active** snapshot and no intact
backup exists, stop all processes, archive the damaged file elsewhere,
and deliberately rerun that entire job from its original root path.
Never substitute a .done record for a damaged active snapshot. If the
manifest/config or a .done record is damaged, restore a verified backup
or start a fresh run; do not guess which paths were searched.

No native snapshot may be used with a different executable (even if
recompiled from the same source). The wrapper deliberately pins the
binary SHA-256. For pre-update runs, either keep their original binary and finish them
using that version, begin a fresh new-version run, or migrate **completed**
records with the optional tool described below. The old aggregate 412/487
log does not establish which individual jobs were exhausted and cannot
reconstruct them.

### Migration from the immediately previous CPU release

The present search rules are unchanged from that release. If you have its
exact executable and durable .done records, compile the current version
separately (keep the same degree, CHECK, search and profiling options).
Stop the old run. This optional migration verifies both executable /
manifest identities, regenerates the full frontier with both binaries,
requires byte-for-byte equality, audits every old .done path and count,
and writes only those genuine completed records to a NEW directory.
It records provenance and record digests in migration.json. The old
directory remains unchanged apart from reading/locking its lock file.
It rejects any old native .state snapshots.

```bash
python3 migrate_completed.py --previous-binary ./moore_k10_old \
  --previous-directory ~/moore_runs/k10_old --new-binary ./moore_k10 \
  --new-directory ~/moore_runs/k10_new --target 4096 \
  --confirm-equivalent-search
python3 run.py --binary ./moore_k10 --directory ~/moore_runs/k10_new --threads 32 --target 4096
```

The confirmation matters: equal manifest bytes alone do not prove that
arbitrary binaries use sound search rules. Use this only for the
immediately previous exact CPU release and the present release, compiled
with compatible search and profiling options. It cannot certify or
recover a run that did not have genuine per-job exhaustion records.
An active job from the old version that had no completed record must be
searched from the start.

Coverage is conditional on the correctness of the mathematical frontier
partition and solver and on genuine records produced by that solver.
This is not a formal independently checkable UNSAT certificate or a
mechanism to detect maliciously forged files or all conceivable hardware
faults. Use reliable hardware, backups, and your desired CHECK level.

## Verification and performance measurements

Measurements on the virtual AMD EPYC 9V45 host (9 visible logical CPUs,
GCC -O3 -march=native -flto -fopenmp; native workspace filesystem).
These are not measurements on the 6-core laptop or 16-core desktop.
The OpenMP runtime reported that core/socket topology could not be read
for the fixed-job tests; the same environment was used in both variants.

### Correctness

* Original regression suite: K=7 independently verified n=50, degree 7,
  girth 5; K=8, all CHECK levels: 588 nodes / 1,557 assignments;
  K=9, all CHECK levels at target 768: 125,935 nodes / 465,299 assignments.
* Full K=9 at target 128, CHECK=2 with intensive audits: 117 actual paths,
  170,707 nodes and 631,790 assignments. Three real SIGKILLs, restarts
  from committed snapshots, changes from 1 to 4 workers and shuffle
  changes; every completed replay path, node count, assignment count and
  every depth bin exactly matched the uninterrupted reference. A
  separate restore with interval zero also matched. Both the Python and
  native C readers refused corrupted/truncated snapshots. Incomplete
  temporaries were ignored, genuine completions took precedence over
  stale active snapshots, and incompatible target was rejected.
* K=10, complete fixed subtree job 17 (target 768): 1,170,317 nodes,
  5,427,622 assignments and the full exact depth histogram were identical
  for all four timed trials and the interrupted run. Two actual SIGKILLs
  at saved node totals 16,384 and 32,768; resumed from 32,768 and reached
  exactly the same exhaustion result. This tests a substantial K=10
  search, **not the exhaustion of the full K=10 frontier**.

### Measured wall-clock overhead

All timed runs use CHECK=1. K=9 runs each use the entire 117-job frontier
at target 128 and 4 workers; same counts for every run. Five repetitions
per configuration. Median and observed min/max in seconds; old vs new
comparison conducted separately from interval comparison.

| Configuration | Median | Min–max | Snapshot writes across trials |
|---|---:|---:|---:|
| Previous release, durable job completions only | 1.120671 | 1.085267–1.189607 | 0 |
| New release, default 120 seconds | 1.090517 | 1.062183–1.139344 | 0 |
| New, intra-job writes disabled | 1.091894 | 1.052462–1.123672 | 0 |
| New, default 120 seconds | 1.077232 | 1.051879–1.181720 | 0 |
| New, stress interval 0.05 seconds | 1.176064 | 1.058623–1.217065 | 132 |

Default checkpoints do not fire on these short K=9 jobs. This comparison
measures scheduling/polling overhead, not commit latency: no measurable
slowdown versus the original runner or the same binary with writes
disabled. The 50-ms stress test wrote 3,627,812 bytes; aggregate commit
time 0.419811 worker-seconds (mean 3.18 ms/commit) and median wall time
7.7% above the paired disabled median.

K=10 identical complete subtree, 1 worker, two repetitions per mode in
opposite order. Timed section excludes identical frontier setup and root
replay. Counts/histogram identical across all runs. The test-only driver
uses the production DFS, status-independent snapshot and profiling code.

| Snapshot interval | Median wall (s) | Observed range (s) | Writes | Total worker write time (s) |
|---|---:|---:|---:|---:|
| Disabled | 38.929694 | 38.179476–39.679912 | 0 | 0 |
| 1 second (120× default frequency) | 41.253326 | 40.978908–41.527744 | 80 | 0.234153 |

This intentionally severe one-second workload has a measured median
wall penalty of 6.0%; not all of this is explained by measured write
latency, and only two trials per arm were feasible. The actual commit
cost averaged 2.93 ms, including checksum and fsync. At the default 120
seconds this direct cost would be approximately 0.0024% of a continuously
busy worker's time if the filesystem behaved similarly. This is a
cost projection, not a measured default-interval K=10 total slowdown.
Even a simple extrapolation of the one-second wall penalty would be
small, but wall-clock noise and disk contention need measurement on the
target machines. No full K=10 timing is claimed.

The writes total 3,121,824 bytes for 80 K=10 snapshots (mean 39,023 bytes).
At 32 simultaneous long jobs, the last committed snapshots occupy
approximately 1.2 MiB plus at most one temporary generation per worker.
Average aggregate traffic at 120 seconds is about 10.4 kB/s (~0.90
GB/day); filesystem metadata and fsync costs are additional. Actual
snapshot sizes depend on the state and depth profile. The default polling
adds one cheap conditional at the pre-existing 1,024-node poll point.

### Reproduce

```bash
make test
make test-checkpoints
python3 checkpoint_tests.py --benchmark --output ckbench9
python3 checkpoint_bench10.py --output ckbench10
# Optional: compare with the exact previous source release:
python3 checkpoint_compare_previous.py --previous-source ../previous_solver --output ckbench_old
# On the laptop/desktop, select desired thread count and the same frontier
# across all arms (new output directories on every run):
python3 checkpoint_tests.py --benchmark --threads 12 --target 768 --output laptop_ckbench
python3 checkpoint_tests.py --benchmark --threads 32 --target 1536 --output desktop_ckbench
```

All test directories must be new. `benchmarks/checkpoints/` contains
the raw measurements, output logs and exact-reference comparison
evidence. The previous benchmark corpus is separately retained in
`benchmarks/`. The tests use deliberately short checkpoint intervals to
make the commit/restore path observable in seconds rather than hours.

Additional integration results:
* The full crash/restart suite passed again with a 65,536-node depth
  sampling stride, including preservation of the partially accumulated
  final sample.
* K=10 production wrapper (target 768, 487 actual jobs, matching archived
  frontier SHA256 a727a7c437e99c8d11a89be147059c589cad8ec6aca449af2a441bc17a32ea55)
  ran a short real parallel interruption test. Four workers committed
  648,192 nodes in four native snapshots; two workers resumed the
  snapshots and advanced durable saved nodes to 1,028,096, with the
  other two continuations retained. The final audit correctly reported
  0/487 completed jobs; no full-search conclusion is implied.
* Migration test: 78 genuine completed records from the previous release
  were transferred to a new directory. The new solver searched the
  remaining 39 paths; all 117 paths, counts and node histograms matched
  the fresh new-version run exactly. Old records remained untouched.

Final status-publication adjustment: a durable snapshot now immediately
publishes current live search counters, so that a coarse normal publication
stride does not mask the work already saved. The full crash suite passed
again after this adjustment. Five additional K=9 timing repeats on this
final source gave the following medians and ranges:

| Interval | Median (s) | Observed range (s) |
|---|---:|---:|
| Disabled | 1.085645 | 1.067991–1.132687 |
| 120 seconds | 1.115385 | 1.097562–1.155126 |
| 0.05 seconds | 1.071197 | 1.047554–1.132061 |

The apparent default penalty (2.7%) in this second short timing series,
versus an apparent 1.3% improvement in the first, and reversal of the
stress-test ordering indicate the wall-clock variation on this VM.
The evidence does not establish zero overhead, only that the default
overhead is not distinguishable at the precision of these K=9 timings.
The older/newer comparison may have overlapped the separate single-worker
K=10 test on this host. The fixed K=10 probe does not use progress slots;
the final status publication adjustment does not affect its measured
search, snapshot contents, or write latency.

Final four-worker K=10 status pilot after the publication change:
the two reported (live, saved) node pairs were (157,696, 124,928)
and (458,752, 397,312). After forced interruption, the independent
audit found four valid snapshots totaling 671,744 nodes and correctly
reported the 487-job frontier still incomplete.
